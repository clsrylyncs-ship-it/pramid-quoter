"""PRAMID Toplu Fiyatlandırma Portalı - Backend API"""
from fastapi import FastAPI, APIRouter, HTTPException, Depends, UploadFile, File, Form, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import re
import io
import json
import logging
import uuid
import jwt
import bcrypt
import pandas as pd
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from rapidfuzz import fuzz, process
from emergentintegrations.llm.chat import LlmChat, UserMessage

# PDF
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.enums import TA_LEFT, TA_RIGHT, TA_CENTER
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# Register Unicode-capable fonts so Turkish characters (ç,ğ,ı,İ,ö,ş,ü) render correctly.
_FONT_DIR = "/usr/share/fonts/truetype/dejavu"
try:
    pdfmetrics.registerFont(TTFont("PramidSans", f"{_FONT_DIR}/DejaVuSans.ttf"))
    pdfmetrics.registerFont(TTFont("PramidSans-Bold", f"{_FONT_DIR}/DejaVuSans-Bold.ttf"))
    PDF_FONT = "PramidSans"
    PDF_FONT_BOLD = "PramidSans-Bold"
except Exception:
    # Fallback to default (won't render Turkish properly but won't crash)
    PDF_FONT = "Helvetica"
    PDF_FONT_BOLD = "Helvetica-Bold"

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

JWT_SECRET = os.environ['JWT_SECRET']
ADMIN_EMAIL = os.environ['ADMIN_EMAIL']
ADMIN_PASSWORD = os.environ['ADMIN_PASSWORD']
EMERGENT_LLM_KEY = os.environ['EMERGENT_LLM_KEY']

app = FastAPI(title="PRAMID Pricing Portal")
api = APIRouter(prefix="/api")
security = HTTPBearer()

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


# ---------- Models ----------
def _id() -> str:
    return str(uuid.uuid4())


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Customer(BaseModel):
    id: str = Field(default_factory=_id)
    name: str
    company: str
    phone: str
    created_at: str = Field(default_factory=_now)


class CustomerCreate(BaseModel):
    name: str
    company: str
    phone: str


class Brand(BaseModel):
    id: str = Field(default_factory=_id)
    name: str
    cash_discount: float = 0.0  # percent
    card_discount: float = 0.0
    product_count: int = 0
    created_at: str = Field(default_factory=_now)


class BrandCreate(BaseModel):
    name: str
    cash_discount: float = 0.0
    card_discount: float = 0.0


class BrandUpdate(BaseModel):
    name: Optional[str] = None
    cash_discount: Optional[float] = None
    card_discount: Optional[float] = None


class Product(BaseModel):
    id: str = Field(default_factory=_id)
    brand_id: str
    code: str = ""
    name: str
    list_price: float


class AdminLogin(BaseModel):
    email: str
    password: str


class QueryLine(BaseModel):
    line: str  # raw line e.g. "10 Adet ECA Proteus Premix 24"


class QuoteRequest(BaseModel):
    customer_id: str
    lines: List[str]


class MappingRequest(BaseModel):
    upload_id: str
    code_col: Optional[str] = None
    name_col: str
    price_col: str
    sheet_name: Optional[str] = None


class CategoryPriority(BaseModel):
    id: str = Field(default_factory=_id)
    key: str  # internal slug (e.g. "kombi")
    label: str  # display name (e.g. "Kombi & Yoğuşmalı")
    keywords: List[str] = Field(default_factory=list)
    brand_priority: List[str] = Field(default_factory=list)  # ordered brand names
    sort_order: int = 0
    created_at: str = Field(default_factory=_now)


class CategoryPriorityCreate(BaseModel):
    key: str
    label: str
    keywords: List[str] = Field(default_factory=list)
    brand_priority: List[str] = Field(default_factory=list)
    sort_order: int = 0


class CategoryPriorityUpdate(BaseModel):
    key: Optional[str] = None
    label: Optional[str] = None
    keywords: Optional[List[str]] = None
    brand_priority: Optional[List[str]] = None
    sort_order: Optional[int] = None


class ManualMatchRequest(BaseModel):
    product_id: str


# ---------- Auth ----------
def create_token(payload: dict) -> str:
    payload = {**payload, "exp": datetime.now(timezone.utc) + timedelta(hours=12)}
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def verify_admin(cred: HTTPAuthorizationCredentials = Depends(security)):
    try:
        decoded = jwt.decode(cred.credentials, JWT_SECRET, algorithms=["HS256"])
        if decoded.get("role") != "admin":
            raise HTTPException(401, "Not admin")
        return decoded
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid token")


# ---------- Line Parsing ----------
UNIT_WORDS = r"(?:adet|adt|metre|mt|m|kg|gr|takım|takim|paket|pkt|kutu|çift|cift|rulo|set)"


def parse_line(raw: str) -> Dict[str, Any]:
    """Parse '10 Adet ECA Proteus Premix 24' → qty=10, query='ECA Proteus Premix 24'."""
    s = raw.strip()
    if not s:
        return {"qty": 0, "query": "", "raw": raw}
    # qty + optional unit + name
    m = re.match(
        rf"^(\d+(?:[.,]\d+)?)\s*{UNIT_WORDS}?\s+(.+)$",
        s,
        flags=re.IGNORECASE,
    )
    if m:
        qty = float(m.group(1).replace(",", "."))
        query = m.group(2).strip()
    else:
        qty = 1.0
        query = s
    return {"qty": qty, "query": query, "raw": raw}


# ---------- Matching ----------
# Fallback defaults — used only to seed the DB on first launch.
DEFAULT_CATEGORIES: List[Dict[str, Any]] = [
    {
        "key": "kombi", "label": "Kombi",
        "keywords": ["kombi", "premix", "konvansiyonel"],
        "brand_priority": ["ECA"],
        "sort_order": 1,
    },
    {
        "key": "vana", "label": "Vana",
        "keywords": ["vana", "valve"],
        "brand_priority": ["Kalde", "Beyco"],
        "sort_order": 2,
    },
    {
        "key": "radyator", "label": "Radyatör",
        "keywords": ["radyatör", "radyator", "havlupan", "panel rad"],
        "brand_priority": ["Beyco"],
        "sort_order": 3,
    },
    {
        "key": "boru", "label": "Boru / PPRC",
        "keywords": ["pprc", "boru", "dirsek", "pp-r", "ppr"],
        "brand_priority": ["Kalde", "Pipelife"],
        "sort_order": 4,
    },
]


async def _load_categories() -> List[Dict[str, Any]]:
    docs = await db.category_priorities.find({}, {"_id": 0}).sort("sort_order", 1).to_list(1000)
    return docs


def detect_category(query: str, categories: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    q = query.lower()
    for cat in categories:
        for kw in cat.get("keywords", []):
            if kw and kw.lower() in q:
                return cat
    return None


def detect_brand_in_query(query: str, brand_names: List[str]) -> Optional[str]:
    q = query.lower()
    for bn in brand_names:
        if re.search(rf"\b{re.escape(bn.lower())}\b", q):
            return bn
    return None


def strip_brand_from_query(query: str, brand: str) -> str:
    return re.sub(rf"\b{re.escape(brand)}\b", "", query, flags=re.IGNORECASE).strip()


async def load_product_index() -> List[Dict[str, Any]]:
    products = await db.products.find({}, {"_id": 0}).to_list(100000)
    brands = await db.brands.find({}, {"_id": 0}).to_list(1000)
    brand_map = {b["id"]: b for b in brands}
    out = []
    for p in products:
        b = brand_map.get(p["brand_id"])
        if not b:
            continue
        # Brand name purposely NOT included in search text — we want product-text matching
        # because brand is handled by priority filtering.
        search_text = f"{p.get('code','')} {p['name']}".strip()
        out.append({
            "product": p,
            "brand": b,
            "search_text": search_text,
        })
    return out


async def llm_disambiguate(query: str, candidates: List[Dict]) -> Optional[int]:
    """Use Claude to pick the best candidate index. Returns index or None."""
    if not candidates:
        return None
    try:
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"match-{uuid.uuid4()}",
            system_message=(
                "Sen bir endüstriyel ürün eşleştirme uzmanısın. Türkçe ürün isimlerini "
                "doğru ürünle eşleştirirsin. Sadece JSON döner: "
                '{"index": <int veya null>}. Eşleşme zayıfsa null döner.'
            ),
        ).with_model("anthropic", "claude-sonnet-4-6")
        cand_lines = "\n".join(
            f"[{i}] {c['brand']['name']} | {c['product'].get('code','')} | {c['product']['name']}"
            for i, c in enumerate(candidates)
        )
        prompt = (
            f"Müşteri sorgusu: \"{query}\"\n\n"
            f"Adaylar:\n{cand_lines}\n\n"
            "En doğru eşleşmenin indeksini JSON olarak döndür. "
            'Hiçbiri uymuyorsa {"index": null}. Sadece JSON.'
        )
        result_text = ""
        from emergentintegrations.llm.chat import TextDelta, StreamDone
        async for ev in chat.stream_message(UserMessage(text=prompt)):
            if isinstance(ev, TextDelta):
                result_text += ev.content
            elif isinstance(ev, StreamDone):
                break
        m = re.search(r'\{.*\}', result_text, re.DOTALL)
        if not m:
            return None
        data = json.loads(m.group(0))
        idx = data.get("index")
        if idx is None or not isinstance(idx, int) or idx < 0 or idx >= len(candidates):
            return None
        return idx
    except Exception as e:
        logger.warning(f"LLM disambiguate failed: {e}")
        return None


def _match_in_subset(query: str, subset: List[Dict]) -> Optional[tuple]:
    """Fuzzy-match within a subset. Returns (best_idx_in_subset, score) or None."""
    if not subset:
        return None
    choices = [it["search_text"] for it in subset]
    results = process.extract(query, choices, scorer=fuzz.token_set_ratio, limit=5)
    if not results:
        return None
    _, score, idx = results[0]
    return idx, score


async def match_single(query: str, index: List[Dict],
                       categories: List[Dict[str, Any]]) -> Optional[Dict]:
    """
    Brand-priority-aware matching.
    1. If the customer typed a brand name → search ONLY within that brand.
    2. Otherwise detect category and walk the admin-configured brand priority.
    3. As a fallback, match against the full index.
    A match is accepted only if fuzzy score >= 78. Below that we ask the LLM
    on a focused candidate list. If LLM also can't decide, returns None
    (so the UI shows "Eşleşme bulunamadı").
    """
    if not index or not query.strip():
        return None

    all_brands = sorted({it["brand"]["name"] for it in index})
    by_brand: Dict[str, List[Dict]] = {}
    for it in index:
        by_brand.setdefault(it["brand"]["name"], []).append(it)

    THRESH = 78

    explicit_brand = detect_brand_in_query(query, all_brands)
    effective_query = strip_brand_from_query(query, explicit_brand) if explicit_brand else query

    ordered_brands: List[str] = []
    if explicit_brand:
        ordered_brands = [explicit_brand]
    else:
        cat = detect_category(effective_query, categories)
        if cat:
            ordered_brands = [b for b in cat.get("brand_priority", []) if b in by_brand]

    # Try each preferred brand in order — accept first one above threshold
    best_below: Optional[Dict] = None  # remember the highest-scoring sub-threshold match
    for bn in ordered_brands:
        subset = by_brand.get(bn, [])
        r = _match_in_subset(effective_query, subset)
        if not r:
            continue
        idx, score = r
        if score >= THRESH:
            return {**subset[idx], "score": score, "via": "fuzzy"}
        if not best_below or score > best_below["score"]:
            best_below = {**subset[idx], "score": score, "via": "fuzzy-low"}

    # If user explicitly named a brand and we did not find a confident match
    # IN THAT BRAND, do NOT leak to other brands — try LLM within that brand
    # only and otherwise return None (per spec: search only in named brand).
    if explicit_brand:
        subset = by_brand.get(explicit_brand, [])
        choices = [it["search_text"] for it in subset]
        if choices:
            top = process.extract(effective_query, choices,
                                  scorer=fuzz.token_set_ratio, limit=5)
            cand = [subset[i] for _, _, i in top]
            llm_idx = await llm_disambiguate(query, cand)
            if llm_idx is not None:
                return {**cand[llm_idx],
                        "score": best_below["score"] if best_below else 0,
                        "via": "llm"}
        return None

    # If a CATEGORY matched but none of its configured priority brands had a
    # confident match, the admin explicitly said "use this brand list" —
    # try LLM scoped to those brands and otherwise return None. Do NOT leak
    # to other brands via a global fallback.
    if ordered_brands:
        candidates: List[Dict] = []
        seen_ids = set()
        for bn in ordered_brands:
            subset = by_brand.get(bn, [])
            choices = [it["search_text"] for it in subset]
            if not choices:
                continue
            top = process.extract(effective_query, choices,
                                  scorer=fuzz.token_set_ratio, limit=5)
            for _, _, i in top:
                pid = subset[i]["product"]["id"]
                if pid not in seen_ids:
                    seen_ids.add(pid)
                    candidates.append(subset[i])
        if candidates:
            llm_idx = await llm_disambiguate(query, candidates[:10])
            if llm_idx is not None:
                return {**candidates[llm_idx],
                        "score": best_below["score"] if best_below else 0,
                        "via": "llm"}
        return None

    # No explicit brand AND no category detected → global fallback
    full_r = _match_in_subset(effective_query, index)
    if full_r:
        idx, score = full_r
        if score >= THRESH:
            return {**index[idx], "score": score, "via": "fuzzy"}
        if not best_below or score > best_below["score"]:
            best_below = {**index[idx], "score": score, "via": "fuzzy-low"}

    candidates: List[Dict] = []
    seen_ids = set()

    def _add(c: Dict):
        pid = c["product"]["id"]
        if pid not in seen_ids:
            seen_ids.add(pid)
            candidates.append(c)

    choices = [it["search_text"] for it in index]
    if choices:
        top = process.extract(effective_query, choices, scorer=fuzz.token_set_ratio, limit=10)
        for _, _, i in top:
            _add(index[i])

    llm_idx = await llm_disambiguate(query, candidates[:10])
    if llm_idx is not None:
        chosen = candidates[llm_idx]
        return {**chosen, "score": best_below["score"] if best_below else 0, "via": "llm"}

    # No confident match
    return None


# ---------- Quote calculation ----------
def calc_item(product: Dict, brand: Dict, qty: float, list_price: float) -> Dict:
    cash_disc = float(brand["cash_discount"])
    card_disc = float(brand["card_discount"])
    line_list = list_price * qty
    cash_unit = list_price * (1 - cash_disc / 100.0)
    card_unit = list_price * (1 - card_disc / 100.0)
    return {
        "list_unit": list_price,
        "cash_unit": cash_unit,
        "card_unit": card_unit,
        "line_list": line_list,
        "line_cash": cash_unit * qty,
        "line_card": card_unit * qty,
        "cash_discount": cash_disc,
        "card_discount": card_disc,
    }


async def build_quote_items(lines: List[str]) -> Dict:
    index = await load_product_index()
    categories = await _load_categories()
    items = []
    for raw in lines:
        parsed = parse_line(raw)
        if not parsed["query"]:
            continue
        match = await match_single(parsed["query"], index, categories)
        if match:
            p = match["product"]
            b = match["brand"]
            calc = calc_item(p, b, parsed["qty"], float(p["list_price"]))
            items.append({
                "searched": raw,
                "qty": parsed["qty"],
                "matched": True,
                "brand_name": b["name"],
                "product_code": p.get("code", ""),
                "product_name": p["name"],
                **calc,
                "match_score": match.get("score"),
                "match_via": match.get("via"),
            })
        else:
            items.append({
                "searched": raw,
                "qty": parsed["qty"],
                "matched": False,
                "brand_name": "",
                "product_code": "",
                "product_name": "Eşleşme bulunamadı",
                "list_unit": 0, "cash_unit": 0, "card_unit": 0,
                "line_list": 0, "line_cash": 0, "line_card": 0,
                "cash_discount": 0, "card_discount": 0,
                "match_score": 0, "match_via": "none",
            })
    totals = {
        "list": sum(i["line_list"] for i in items),
        "cash": sum(i["line_cash"] for i in items),
        "card": sum(i["line_card"] for i in items),
    }
    summary = {
        "total_items": len(items),
        "matched_items": sum(1 for i in items if i.get("matched")),
        "unmatched_items": sum(1 for i in items if not i.get("matched")),
    }
    return {"items": items, "totals": totals, "summary": summary}


# ---------- Routes: Public ----------
@api.get("/")
async def root():
    return {"service": "PRAMID Pricing Portal", "status": "ok"}


@api.post("/customers", response_model=Customer)
async def create_customer(payload: CustomerCreate):
    c = Customer(**payload.model_dump())
    await db.customers.insert_one(c.model_dump())
    return c


@api.get("/brands", response_model=List[Brand])
async def list_brands():
    brands = await db.brands.find({}, {"_id": 0}).to_list(1000)
    # add product count
    for b in brands:
        b["product_count"] = await db.products.count_documents({"brand_id": b["id"]})
    return brands


@api.post("/quotes")
async def create_quote(req: QuoteRequest):
    customer = await db.customers.find_one({"id": req.customer_id}, {"_id": 0})
    if not customer:
        raise HTTPException(404, "Müşteri bulunamadı")
    result = await build_quote_items(req.lines)
    quote = {
        "id": _id(),
        "customer_id": customer["id"],
        "customer": {
            "name": customer["name"],
            "company": customer["company"],
            "phone": customer["phone"],
        },
        "lines": req.lines,
        "items": result["items"],
        "totals": result["totals"],
        "summary": result["summary"],
        "created_at": _now(),
    }
    await db.quotes.insert_one(quote)
    quote.pop("_id", None)
    return quote


@api.post("/quotes/excel")
async def quote_from_excel(customer_id: str = Form(...), file: UploadFile = File(...)):
    customer = await db.customers.find_one({"id": customer_id}, {"_id": 0})
    if not customer:
        raise HTTPException(404, "Müşteri bulunamadı")
    contents = await file.read()
    try:
        df = pd.read_excel(io.BytesIO(contents), header=None, dtype=str)
    except Exception as e:
        raise HTTPException(400, f"Excel okunamadı: {e}")
    lines: List[str] = []
    for _, row in df.iterrows():
        parts = [str(v).strip() for v in row.values if pd.notna(v) and str(v).strip()]
        if not parts:
            continue
        lines.append(" ".join(parts))
    if not lines:
        raise HTTPException(400, "Excel boş veya okunamadı")
    result = await build_quote_items(lines)
    quote = {
        "id": _id(),
        "customer_id": customer["id"],
        "customer": {
            "name": customer["name"],
            "company": customer["company"],
            "phone": customer["phone"],
        },
        "lines": lines,
        "items": result["items"],
        "totals": result["totals"],
        "summary": result["summary"],
        "created_at": _now(),
    }
    await db.quotes.insert_one(quote)
    quote.pop("_id", None)
    return quote


@api.get("/quotes/{quote_id}")
async def get_quote(quote_id: str):
    q = await db.quotes.find_one({"id": quote_id}, {"_id": 0})
    if not q:
        raise HTTPException(404, "Teklif bulunamadı")
    return q


# ---------- Export ----------
def _format_currency(v: float) -> str:
    return f"{v:,.2f} ₺".replace(",", "X").replace(".", ",").replace("X", ".")


@api.get("/quotes/{quote_id}/pdf")
async def export_pdf(quote_id: str):
    q = await db.quotes.find_one({"id": quote_id}, {"_id": 0})
    if not q:
        raise HTTPException(404, "Teklif bulunamadı")
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15*mm, rightMargin=15*mm,
                            topMargin=15*mm, bottomMargin=15*mm)
    navy = colors.HexColor("#1E3A5F")
    orange = colors.HexColor("#F97316")
    light = colors.HexColor("#F8FAFC")
    border = colors.HexColor("#E2E8F0")
    text_dark = colors.HexColor("#1F2937")
    text_muted = colors.HexColor("#4B5563")

    h_style = ParagraphStyle('h', fontName=PDF_FONT_BOLD, textColor=navy, fontSize=20,
                             spaceAfter=2, leading=24)
    sub = ParagraphStyle('s', fontName=PDF_FONT, textColor=text_muted, fontSize=9, leading=12)
    label = ParagraphStyle('l', fontName=PDF_FONT_BOLD, textColor=text_muted, fontSize=7,
                           leading=10)
    body = ParagraphStyle('b', fontName=PDF_FONT, textColor=text_dark, fontSize=9.5,
                          leading=12)
    cell = ParagraphStyle('cell', fontName=PDF_FONT, textColor=text_dark, fontSize=7.5,
                          leading=10)
    cell_right = ParagraphStyle('cell_r', fontName=PDF_FONT, textColor=text_dark,
                                fontSize=7.5, leading=10, alignment=TA_RIGHT)
    cell_head = ParagraphStyle('ch', fontName=PDF_FONT_BOLD, textColor=colors.white,
                               fontSize=7.5, leading=10)
    cell_head_right = ParagraphStyle('chr', fontName=PDF_FONT_BOLD, textColor=colors.white,
                                     fontSize=7.5, leading=10, alignment=TA_RIGHT)
    none_style = ParagraphStyle('none', fontName=PDF_FONT, textColor=colors.HexColor("#9CA3AF"),
                                fontSize=7.5, leading=10)

    story = []
    story.append(Paragraph("PRAMID İNŞAAT", h_style))
    story.append(Paragraph("Toplu Fiyatlandırma Teklifi", sub))
    story.append(Spacer(1, 8))
    story.append(Table([[""]], colWidths=[180*mm], rowHeights=[2],
                       style=TableStyle([("BACKGROUND", (0,0), (-1,-1), orange)])))
    story.append(Spacer(1, 10))

    created = q["created_at"][:10]
    info = [
        [Paragraph("MÜŞTERİ", label), Paragraph(q["customer"]["name"], body),
         Paragraph("TEKLİF NO", label), Paragraph(q["id"][:8].upper(), body)],
        [Paragraph("FİRMA", label), Paragraph(q["customer"]["company"], body),
         Paragraph("TARİH", label), Paragraph(created, body)],
        [Paragraph("TELEFON", label), Paragraph(q["customer"]["phone"], body),
         Paragraph("KALEM", label), Paragraph(str(len(q["items"])), body)],
    ]
    t = Table(info, colWidths=[22*mm, 65*mm, 22*mm, 71*mm])
    t.setStyle(TableStyle([
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("LEFTPADDING", (0,0), (-1,-1), 5),
        ("RIGHTPADDING", (0,0), (-1,-1), 5),
        ("TOPPADDING", (0,0), (-1,-1), 6),
        ("BOTTOMPADDING", (0,0), (-1,-1), 6),
        ("BACKGROUND", (0,0), (-1,-1), light),
        ("BOX", (0,0), (-1,-1), 0.5, border),
    ]))
    story.append(t)
    story.append(Spacer(1, 12))

    # Items table — uses Paragraph in cells so long names wrap properly
    header_row = [
        Paragraph("#", cell_head),
        Paragraph("Aranan Ürün", cell_head),
        Paragraph("Eşleşen Ürün", cell_head),
        Paragraph("Marka", cell_head),
        Paragraph("Kod", cell_head),
        Paragraph("Mik.", cell_head_right),
        Paragraph("Liste", cell_head_right),
        Paragraph("İsk.%", cell_head_right),
        Paragraph("Nakit", cell_head_right),
        Paragraph("Kart", cell_head_right),
    ]
    data = [header_row]
    for i, it in enumerate(q["items"], start=1):
        if it.get("matched"):
            matched_p = Paragraph(it["product_name"] or "—", cell)
        else:
            matched_p = Paragraph("Eşleşme bulunamadı", none_style)
        data.append([
            Paragraph(str(i), cell),
            Paragraph(it["searched"] or "", cell),
            matched_p,
            Paragraph(it["brand_name"] or "—", cell),
            Paragraph(it.get("product_code") or "—", cell),
            Paragraph(f"{it['qty']:g}", cell_right),
            Paragraph(_format_currency(it["list_unit"]) if it.get("matched") else "—", cell_right),
            Paragraph(f"%{it['cash_discount']:.0f}" if it.get("matched") else "—", cell_right),
            Paragraph(_format_currency(it["line_cash"]) if it.get("matched") else "—", cell_right),
            Paragraph(_format_currency(it["line_card"]) if it.get("matched") else "—", cell_right),
        ])
    tbl = Table(
        data,
        colWidths=[7*mm, 36*mm, 38*mm, 16*mm, 14*mm, 10*mm, 18*mm, 10*mm, 16*mm, 16*mm],
        repeatRows=1,
    )
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), navy),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, light]),
        ("BOX", (0,0), (-1,-1), 0.5, border),
        ("LINEBELOW", (0,0), (-1,0), 1, orange),
        ("LEFTPADDING", (0,0), (-1,-1), 4),
        ("RIGHTPADDING", (0,0), (-1,-1), 4),
        ("TOPPADDING", (0,0), (-1,-1), 5),
        ("BOTTOMPADDING", (0,0), (-1,-1), 5),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 14))

    totals = q["totals"]
    tdata = [
        [Paragraph("GENEL LİSTE TOPLAMI", label),
         Paragraph(_format_currency(totals["list"]), cell_right)],
        [Paragraph("GENEL NAKİT TOPLAMI", label),
         Paragraph(_format_currency(totals["cash"]),
                   ParagraphStyle('tot', fontName=PDF_FONT_BOLD, textColor=colors.white,
                                  fontSize=11, leading=14, alignment=TA_RIGHT))],
        [Paragraph("GENEL KART TOPLAMI", label),
         Paragraph(_format_currency(totals["card"]), cell_right)],
    ]
    # Place navy bg on the cash total row only (middle)
    tt = Table(tdata, colWidths=[120*mm, 60*mm])
    tt.setStyle(TableStyle([
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("LEFTPADDING", (0,0), (-1,-1), 8),
        ("RIGHTPADDING", (0,0), (-1,-1), 8),
        ("TOPPADDING", (0,0), (-1,-1), 8),
        ("BOTTOMPADDING", (0,0), (-1,-1), 8),
        ("LINEBELOW", (0,0), (-1,-1), 0.5, border),
        ("BACKGROUND", (0,1), (-1,1), navy),
    ]))
    story.append(tt)
    story.append(Spacer(1, 18))

    notes = ParagraphStyle('n', fontName=PDF_FONT, textColor=text_muted, fontSize=8,
                           leading=11)
    story.append(Paragraph(
        "• Fiyatlar bilgilendirme amaçlıdır, sipariş geçmez. "
        "Teklif 7 gün geçerlidir. KDV hariç fiyatlardır. "
        "Stok durumuna göre değişiklik gösterebilir.", notes))
    story.append(Spacer(1, 24))
    story.append(Paragraph("Hazırlayan: PRAMID İnşaat — Satış Departmanı", notes))

    doc.build(story)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/pdf",
                             headers={"Content-Disposition": f"attachment; filename=pramid-teklif-{q['id'][:8]}.pdf"})


@api.get("/quotes/{quote_id}/excel")
async def export_excel(quote_id: str):
    q = await db.quotes.find_one({"id": quote_id}, {"_id": 0})
    if not q:
        raise HTTPException(404, "Teklif bulunamadı")
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    buf = io.BytesIO()
    wb = Workbook()
    ws = wb.active
    ws.title = "Teklif"

    headers = [
        "#", "Aranan Ürün", "Eşleşen Ürün", "Marka", "Ürün Kodu", "Miktar",
        "Liste Birim", "İsk. Nakit %", "İsk. Kart %",
        "Nakit Birim", "Kart Birim",
        "Toplam Liste", "Toplam Nakit", "Toplam Kart",
    ]
    # Column widths (chars)
    widths = [5, 32, 36, 14, 16, 9, 14, 12, 12, 14, 14, 16, 16, 16]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    # Quote header band
    ws["A1"] = "PRAMID İnşaat — Toplu Fiyatlandırma Teklifi"
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    ws["A1"].font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    ws["A1"].fill = PatternFill("solid", fgColor="1E3A5F")
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28

    # Customer info
    ws["A2"] = f"Müşteri: {q['customer']['name']}"
    ws["E2"] = f"Firma: {q['customer']['company']}"
    ws["I2"] = f"Telefon: {q['customer']['phone']}"
    ws["A3"] = f"Teklif No: {q['id'][:8].upper()}"
    ws["E3"] = f"Tarih: {q['created_at'][:10]}"
    ws["I3"] = f"Kalem: {len(q['items'])}"
    for r in (2, 3):
        for c in (1, 5, 9):
            cc = ws.cell(row=r, column=c)
            cc.font = Font(name="Calibri", size=10, color="1F2937")
            cc.alignment = Alignment(horizontal="left", vertical="center")

    # Table headers (row 5)
    header_row_idx = 5
    for c, h in enumerate(headers, start=1):
        cell = ws.cell(row=header_row_idx, column=c, value=h)
        cell.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1E3A5F")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[header_row_idx].height = 28

    # Number formats — Turkish-locale currency / percent
    TRY_FMT = '#,##0.00\\ "₺";-#,##0.00\\ "₺"'
    PCT_FMT = '0"%"'

    thin = Side(border_style="thin", color="E2E8F0")
    bd = Border(left=thin, right=thin, top=thin, bottom=thin)

    for i, it in enumerate(q["items"], start=1):
        r = header_row_idx + i
        matched = it.get("matched", False)
        values = [
            i,
            it.get("searched", ""),
            it.get("product_name", "") if matched else "Eşleşme bulunamadı",
            it.get("brand_name", "") or ("" if matched else "—"),
            it.get("product_code", ""),
            it.get("qty", 0),
            it.get("list_unit", 0) if matched else None,
            it.get("cash_discount", 0) if matched else None,
            it.get("card_discount", 0) if matched else None,
            it.get("cash_unit", 0) if matched else None,
            it.get("card_unit", 0) if matched else None,
            it.get("line_list", 0) if matched else None,
            it.get("line_cash", 0) if matched else None,
            it.get("line_card", 0) if matched else None,
        ]
        for c, v in enumerate(values, start=1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.font = Font(name="Calibri", size=10,
                             color=("9CA3AF" if not matched and c == 3 else "1F2937"),
                             italic=(not matched and c == 3))
            cell.border = bd
            cell.alignment = Alignment(
                horizontal=("right" if c in (6, 7, 8, 9, 10, 11, 12, 13, 14) else "left"),
                vertical="top",
                wrap_text=(c in (2, 3)),
            )
            if c in (7, 10, 11, 12, 13, 14):
                cell.number_format = TRY_FMT
            elif c in (8, 9):
                cell.number_format = PCT_FMT
            elif c == 6:
                cell.number_format = '#,##0.##'

    # Totals row (highlighted)
    totals_row = header_row_idx + len(q["items"]) + 2
    ws.cell(row=totals_row, column=11, value="GENEL TOPLAM").font = Font(
        name="Calibri", size=11, bold=True, color="1E3A5F")
    ws.cell(row=totals_row, column=11).alignment = Alignment(horizontal="right")
    for c, val in zip((12, 13, 14), (q["totals"]["list"], q["totals"]["cash"], q["totals"]["card"])):
        cell = ws.cell(row=totals_row, column=c, value=val)
        cell.font = Font(name="Calibri", size=11, bold=True,
                         color=("FFFFFF" if c == 13 else "1F2937"))
        cell.fill = PatternFill("solid", fgColor="1E3A5F" if c == 13 else "F8FAFC")
        cell.number_format = TRY_FMT
        cell.alignment = Alignment(horizontal="right")
        cell.border = bd

    ws.freeze_panes = ws.cell(row=header_row_idx + 1, column=1)
    ws.sheet_view.showGridLines = False

    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=pramid-teklif-{q['id'][:8]}.xlsx"})


# ---------- Admin Routes ----------
@api.post("/admin/login")
async def admin_login(payload: AdminLogin):
    if payload.email.lower() != ADMIN_EMAIL.lower() or payload.password != ADMIN_PASSWORD:
        raise HTTPException(401, "Geçersiz kimlik bilgileri")
    token = create_token({"role": "admin", "email": ADMIN_EMAIL})
    return {"token": token, "email": ADMIN_EMAIL}


@api.get("/admin/brands", response_model=List[Brand])
async def admin_list_brands(_=Depends(verify_admin)):
    brands = await db.brands.find({}, {"_id": 0}).to_list(1000)
    for b in brands:
        b["product_count"] = await db.products.count_documents({"brand_id": b["id"]})
    return brands


@api.post("/admin/brands", response_model=Brand)
async def admin_create_brand(payload: BrandCreate, _=Depends(verify_admin)):
    existing = await db.brands.find_one({"name": payload.name})
    if existing:
        raise HTTPException(400, "Bu marka zaten mevcut")
    b = Brand(**payload.model_dump())
    await db.brands.insert_one(b.model_dump())
    return b


@api.put("/admin/brands/{brand_id}", response_model=Brand)
async def admin_update_brand(brand_id: str, payload: BrandUpdate, _=Depends(verify_admin)):
    update = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not update:
        raise HTTPException(400, "Güncellenecek alan yok")
    await db.brands.update_one({"id": brand_id}, {"$set": update})
    b = await db.brands.find_one({"id": brand_id}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Marka bulunamadı")
    b["product_count"] = await db.products.count_documents({"brand_id": brand_id})
    return b


@api.delete("/admin/brands/{brand_id}")
async def admin_delete_brand(brand_id: str, _=Depends(verify_admin)):
    await db.products.delete_many({"brand_id": brand_id})
    res = await db.brands.delete_one({"id": brand_id})
    if res.deleted_count == 0:
        raise HTTPException(404, "Marka bulunamadı")
    return {"ok": True}


@api.post("/admin/brands/{brand_id}/preview")
async def admin_preview_excel(brand_id: str, file: UploadFile = File(...), _=Depends(verify_admin)):
    b = await db.brands.find_one({"id": brand_id}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Marka bulunamadı")
    contents = await file.read()
    try:
        xls = pd.ExcelFile(io.BytesIO(contents))
    except Exception as e:
        raise HTTPException(400, f"Excel okunamadı: {e}")
    sheets = {}
    for sn in xls.sheet_names:
        df = pd.read_excel(xls, sheet_name=sn, dtype=str).fillna("")
        sheets[sn] = {
            "columns": list(df.columns.astype(str)),
            "preview": df.head(5).astype(str).values.tolist(),
            "rows": len(df),
        }
    upload_id = _id()
    # Store file temporarily
    await db.uploads.insert_one({
        "id": upload_id,
        "brand_id": brand_id,
        "filename": file.filename,
        "content": contents,
        "created_at": _now(),
    })
    # Auto-detect column suggestions
    def detect(cols: List[str], keywords: List[str]) -> Optional[str]:
        lower = {c.lower(): c for c in cols}
        for k in keywords:
            for cl, orig in lower.items():
                if k in cl:
                    return orig
        return None
    first_sheet = list(sheets.values())[0]
    cols = first_sheet["columns"]
    suggestions = {
        "code_col": detect(cols, ["kod", "code", "stok"]),
        "name_col": detect(cols, ["ad", "isim", "name", "açıklama", "aciklama", "ürün", "urun", "description"]),
        "price_col": detect(cols, ["fiyat", "price", "list", "tutar"]),
    }
    return {
        "upload_id": upload_id,
        "sheets": sheets,
        "suggestions": suggestions,
        "sheet_names": xls.sheet_names,
    }


@api.post("/admin/brands/{brand_id}/import")
async def admin_import_excel(brand_id: str, payload: MappingRequest, _=Depends(verify_admin)):
    b = await db.brands.find_one({"id": brand_id}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Marka bulunamadı")
    upload = await db.uploads.find_one({"id": payload.upload_id})
    if not upload:
        raise HTTPException(404, "Yükleme bulunamadı")
    sheet_name = payload.sheet_name
    df = pd.read_excel(io.BytesIO(upload["content"]),
                       sheet_name=sheet_name if sheet_name else 0, dtype=str).fillna("")
    if payload.name_col not in df.columns or payload.price_col not in df.columns:
        raise HTTPException(400, "Belirtilen sütunlar bulunamadı")
    # Clear old products
    await db.products.delete_many({"brand_id": brand_id})
    products = []
    skipped = 0
    for _, row in df.iterrows():
        name = str(row[payload.name_col]).strip()
        raw_price = str(row[payload.price_col]).strip()
        if not name or not raw_price:
            skipped += 1
            continue
        # Parse price (TR format)
        cleaned = re.sub(r"[^\d,.-]", "", raw_price)
        # Replace TR comma decimal
        if "," in cleaned and "." in cleaned:
            cleaned = cleaned.replace(".", "").replace(",", ".")
        elif "," in cleaned:
            cleaned = cleaned.replace(",", ".")
        try:
            price = float(cleaned)
        except ValueError:
            skipped += 1
            continue
        if price <= 0:
            skipped += 1
            continue
        code = ""
        if payload.code_col and payload.code_col in df.columns:
            code = str(row[payload.code_col]).strip()
        products.append({
            "id": _id(),
            "brand_id": brand_id,
            "code": code,
            "name": name,
            "list_price": price,
        })
    if products:
        await db.products.insert_many(products)
    # Cleanup upload
    await db.uploads.delete_one({"id": payload.upload_id})
    return {"imported": len(products), "skipped": skipped}


@api.get("/admin/products")
async def admin_products(brand_id: Optional[str] = None, _=Depends(verify_admin)):
    q = {"brand_id": brand_id} if brand_id else {}
    items = await db.products.find(q, {"_id": 0}).limit(500).to_list(500)
    return items


@api.get("/admin/quotes")
async def admin_quotes(_=Depends(verify_admin)):
    quotes = await db.quotes.find({}, {"_id": 0}).sort("created_at", -1).limit(500).to_list(500)
    # Slim down lines for list
    for q in quotes:
        q["item_count"] = len(q.get("items", []))
    return quotes


@api.get("/admin/quotes/{quote_id}")
async def admin_quote_detail(quote_id: str, _=Depends(verify_admin)):
    q = await db.quotes.find_one({"id": quote_id}, {"_id": 0})
    if not q:
        raise HTTPException(404, "Teklif bulunamadı")
    return q


# ---------- Category Priorities (admin) ----------
@api.get("/admin/category-priorities", response_model=List[CategoryPriority])
async def admin_list_categories(_=Depends(verify_admin)):
    return await _load_categories()


@api.post("/admin/category-priorities", response_model=CategoryPriority)
async def admin_create_category(payload: CategoryPriorityCreate, _=Depends(verify_admin)):
    if await db.category_priorities.find_one({"key": payload.key}):
        raise HTTPException(400, "Bu anahtar zaten kullanılıyor")
    c = CategoryPriority(**payload.model_dump())
    await db.category_priorities.insert_one(c.model_dump())
    return c


@api.put("/admin/category-priorities/{cat_id}", response_model=CategoryPriority)
async def admin_update_category(cat_id: str, payload: CategoryPriorityUpdate,
                                _=Depends(verify_admin)):
    update = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not update:
        raise HTTPException(400, "Güncellenecek alan yok")
    res = await db.category_priorities.update_one({"id": cat_id}, {"$set": update})
    if res.matched_count == 0:
        raise HTTPException(404, "Kategori bulunamadı")
    c = await db.category_priorities.find_one({"id": cat_id}, {"_id": 0})
    return c


@api.delete("/admin/category-priorities/{cat_id}")
async def admin_delete_category(cat_id: str, _=Depends(verify_admin)):
    res = await db.category_priorities.delete_one({"id": cat_id})
    if res.deleted_count == 0:
        raise HTTPException(404, "Kategori bulunamadı")
    return {"ok": True}


# ---------- Manual match support ----------
@api.get("/products/search")
async def product_search(q: str = "", brand_id: Optional[str] = None, limit: int = 20):
    """Public product search used by the customer's 'manuel eşleştir' dialog."""
    q = (q or "").strip()
    filt: Dict[str, Any] = {}
    if brand_id:
        filt["brand_id"] = brand_id
    products = await db.products.find(filt, {"_id": 0}).to_list(5000)
    brands = await db.brands.find({}, {"_id": 0}).to_list(1000)
    brand_map = {b["id"]: b for b in brands}
    enriched = []
    for p in products:
        b = brand_map.get(p["brand_id"])
        if not b:
            continue
        enriched.append({
            "id": p["id"],
            "brand_id": b["id"],
            "brand_name": b["name"],
            "code": p.get("code", ""),
            "name": p["name"],
            "list_price": p["list_price"],
            "_text": f"{b['name']} {p.get('code','')} {p['name']}",
        })
    if not q:
        return enriched[:limit]
    # Fuzzy rank
    choices = [e["_text"] for e in enriched]
    results = process.extract(q, choices, scorer=fuzz.token_set_ratio, limit=limit)
    out = []
    for _, _, idx in results:
        e = enriched[idx]
        e.pop("_text", None)
        out.append(e)
    return out


@api.post("/quotes/{quote_id}/items/{item_idx}/match")
async def manual_match(quote_id: str, item_idx: int, payload: ManualMatchRequest):
    """Replace a quote item with a manually-chosen product and recalculate totals."""
    q = await db.quotes.find_one({"id": quote_id}, {"_id": 0})
    if not q:
        raise HTTPException(404, "Teklif bulunamadı")
    items = q.get("items", [])
    if item_idx < 0 or item_idx >= len(items):
        raise HTTPException(400, "Geçersiz satır")
    product = await db.products.find_one({"id": payload.product_id}, {"_id": 0})
    if not product:
        raise HTTPException(404, "Ürün bulunamadı")
    brand = await db.brands.find_one({"id": product["brand_id"]}, {"_id": 0})
    if not brand:
        raise HTTPException(404, "Marka bulunamadı")
    current = items[item_idx]
    qty = float(current.get("qty") or 1)
    calc = calc_item(product, brand, qty, float(product["list_price"]))
    items[item_idx] = {
        "searched": current.get("searched", ""),
        "qty": qty,
        "matched": True,
        "brand_name": brand["name"],
        "product_code": product.get("code", ""),
        "product_name": product["name"],
        **calc,
        "match_score": 100,
        "match_via": "manual",
    }
    totals = {
        "list": sum(i["line_list"] for i in items),
        "cash": sum(i["line_cash"] for i in items),
        "card": sum(i["line_card"] for i in items),
    }
    summary = {
        "total_items": len(items),
        "matched_items": sum(1 for i in items if i.get("matched")),
        "unmatched_items": sum(1 for i in items if not i.get("matched")),
    }
    await db.quotes.update_one(
        {"id": quote_id},
        {"$set": {"items": items, "totals": totals, "summary": summary}},
    )
    q["items"] = items
    q["totals"] = totals
    q["summary"] = summary
    return q


# ---------- Seed default brands ----------
@app.on_event("startup")
async def seed_defaults():
    count = await db.brands.count_documents({})
    if count == 0:
        defaults = [
            BrandCreate(name="ECA", cash_discount=42, card_discount=35),
            BrandCreate(name="Kalde", cash_discount=50, card_discount=44),
            BrandCreate(name="Pipelife", cash_discount=38, card_discount=32),
            BrandCreate(name="Beyco", cash_discount=40, card_discount=33),
        ]
        for d in defaults:
            b = Brand(**d.model_dump())
            await db.brands.insert_one(b.model_dump())
        # Sample products to enable demo
        sample = [
            ("ECA", "Proteus Premix 24 KW Yoğuşmalı Kombi", 28500),
            ("ECA", "Proteus Premix 32 KW Yoğuşmalı Kombi", 33200),
            ("ECA", "Confeo Premix 24 KW", 24800),
            ("ECA", "Calora Eco 18 KW", 18900),
            ("Kalde", "PPRC Boru 25 mm", 38.5),
            ("Kalde", "PPRC Boru 32 mm", 56.2),
            ("Kalde", "PPRC Dirsek 25 mm", 12.4),
            ("Kalde", "Küresel Vana 3/4", 145),
            ("Kalde", "Küresel Vana 1/2", 110),
            ("Pipelife", "PVC Atık Boru 100mm", 92.5),
            ("Pipelife", "PVC Dirsek 100mm 87°", 28.5),
            ("Pipelife", "PE Su Borusu 25mm", 18.7),
            ("Beyco", "Panel Radyatör 60x100", 1850),
            ("Beyco", "Panel Radyatör 60x120", 2150),
            ("Beyco", "Havlupan 500x800 Beyaz", 1290),
        ]
        brands = await db.brands.find({}, {"_id": 0}).to_list(100)
        bmap = {b["name"]: b["id"] for b in brands}
        prods = [{
            "id": _id(), "brand_id": bmap[bn], "code": "",
            "name": pn, "list_price": pp,
        } for bn, pn, pp in sample]
        await db.products.insert_many(prods)
        logger.info("Seeded default brands and sample products")

    # Seed category priorities if empty
    cat_count = await db.category_priorities.count_documents({})
    if cat_count == 0:
        for c in DEFAULT_CATEGORIES:
            doc = CategoryPriority(**c).model_dump()
            await db.category_priorities.insert_one(doc)
        logger.info("Seeded default category priorities")


app.include_router(api)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
