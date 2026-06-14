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
async def load_product_index() -> List[Dict[str, Any]]:
    products = await db.products.find({}, {"_id": 0}).to_list(100000)
    brands = await db.brands.find({}, {"_id": 0}).to_list(1000)
    brand_map = {b["id"]: b for b in brands}
    out = []
    for p in products:
        b = brand_map.get(p["brand_id"])
        if not b:
            continue
        search_text = f"{b['name']} {p.get('code','')} {p['name']}".strip()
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
        # Extract JSON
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


async def match_single(query: str, index: List[Dict]) -> Optional[Dict]:
    """Return matched dict {product, brand, score} or None."""
    if not index or not query.strip():
        return None
    choices = [it["search_text"] for it in index]
    # Top 10 by fuzzy
    results = process.extract(query, choices, scorer=fuzz.token_set_ratio, limit=10)
    if not results:
        return None
    best_text, best_score, best_idx = results[0]
    if best_score >= 78:
        return {**index[best_idx], "score": best_score, "via": "fuzzy"}
    # LLM fallback with top candidates
    candidates = [index[r[2]] for r in results]
    llm_idx = await llm_disambiguate(query, candidates)
    if llm_idx is not None:
        return {**candidates[llm_idx], "score": best_score, "via": "llm"}
    # Low confidence — still return best if >= 55
    if best_score >= 55:
        return {**index[best_idx], "score": best_score, "via": "fuzzy-low"}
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
    items = []
    for raw in lines:
        parsed = parse_line(raw)
        if not parsed["query"]:
            continue
        match = await match_single(parsed["query"], index)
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
    return {"items": items, "totals": totals}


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
    styles = getSampleStyleSheet()
    navy = colors.HexColor("#1E3A5F")
    orange = colors.HexColor("#F97316")
    light = colors.HexColor("#F8FAFC")
    border = colors.HexColor("#E2E8F0")
    text_dark = colors.HexColor("#1F2937")
    text_muted = colors.HexColor("#4B5563")

    h_style = ParagraphStyle('h', parent=styles['Heading1'], textColor=navy, fontSize=22,
                             spaceAfter=2, leading=26)
    sub = ParagraphStyle('s', parent=styles['Normal'], textColor=text_muted, fontSize=9)
    label = ParagraphStyle('l', parent=styles['Normal'], textColor=text_muted, fontSize=8,
                           textTransform='uppercase')
    body = ParagraphStyle('b', parent=styles['Normal'], textColor=text_dark, fontSize=10)

    story = []
    story.append(Paragraph("PRAMID İNŞAAT", h_style))
    story.append(Paragraph("Toplu Fiyatlandırma Teklifi", sub))
    story.append(Spacer(1, 8))
    # Divider
    story.append(Table([[""]], colWidths=[180*mm], rowHeights=[2],
                       style=TableStyle([("BACKGROUND", (0,0), (-1,-1), orange)])))
    story.append(Spacer(1, 10))

    # Info table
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
        ("LEFTPADDING", (0,0), (-1,-1), 4),
        ("RIGHTPADDING", (0,0), (-1,-1), 4),
        ("BOTTOMPADDING", (0,0), (-1,-1), 6),
        ("BACKGROUND", (0,0), (-1,-1), light),
        ("BOX", (0,0), (-1,-1), 0.5, border),
    ]))
    story.append(t)
    story.append(Spacer(1, 12))

    # Items table
    header_row = ["#", "Aranan", "Eşleşen Ürün", "Marka", "Mik.",
                  "Liste", "İsk.%", "Nakit", "Kart"]
    data = [header_row]
    for i, it in enumerate(q["items"], start=1):
        data.append([
            str(i),
            (it["searched"] or "")[:34],
            (it["product_name"] or "")[:36],
            it["brand_name"] or "-",
            f"{it['qty']:g}",
            _format_currency(it["list_unit"]),
            f"{it['cash_discount']:.0f}",
            _format_currency(it["line_cash"]),
            _format_currency(it["line_card"]),
        ])
    tbl = Table(data, colWidths=[8*mm, 36*mm, 38*mm, 18*mm, 12*mm, 22*mm, 12*mm, 18*mm, 18*mm],
                repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), navy),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("FONTSIZE", (0,0), (-1,0), 8),
        ("FONTSIZE", (0,1), (-1,-1), 8),
        ("ALIGN", (5,1), (-1,-1), "RIGHT"),
        ("ALIGN", (4,1), (4,-1), "RIGHT"),
        ("ALIGN", (6,1), (6,-1), "RIGHT"),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, light]),
        ("BOX", (0,0), (-1,-1), 0.5, border),
        ("LINEBELOW", (0,0), (-1,0), 1, orange),
        ("TEXTCOLOR", (0,1), (-1,-1), text_dark),
        ("BOTTOMPADDING", (0,0), (-1,-1), 6),
        ("TOPPADDING", (0,0), (-1,-1), 6),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 14))

    # Totals
    totals = q["totals"]
    tdata = [
        ["GENEL LİSTE TOPLAMI", _format_currency(totals["list"])],
        ["GENEL NAKİT TOPLAMI", _format_currency(totals["cash"])],
        ["GENEL KART TOPLAMI", _format_currency(totals["card"])],
    ]
    tt = Table(tdata, colWidths=[120*mm, 60*mm])
    tt.setStyle(TableStyle([
        ("FONTSIZE", (0,0), (-1,-1), 10),
        ("ALIGN", (1,0), (1,-1), "RIGHT"),
        ("TEXTCOLOR", (0,0), (0,-1), text_muted),
        ("TEXTCOLOR", (1,0), (1,-1), text_dark),
        ("BOTTOMPADDING", (0,0), (-1,-1), 8),
        ("TOPPADDING", (0,0), (-1,-1), 8),
        ("LINEBELOW", (0,0), (-1,-2), 0.5, border),
        ("BACKGROUND", (0,-1), (-1,-1), navy),
        ("TEXTCOLOR", (0,-1), (-1,-1), colors.white),
        ("FONTNAME", (0,-1), (-1,-1), "Helvetica-Bold"),
    ]))
    story.append(tt)
    story.append(Spacer(1, 18))

    notes = ParagraphStyle('n', parent=styles['Normal'], textColor=text_muted, fontSize=8,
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
    buf = io.BytesIO()
    rows = []
    for it in q["items"]:
        rows.append({
            "Aranan": it["searched"],
            "Eşleşen Ürün": it["product_name"],
            "Marka": it["brand_name"],
            "Ürün Kodu": it["product_code"],
            "Miktar": it["qty"],
            "Liste Birim": it["list_unit"],
            "İskonto Nakit %": it["cash_discount"],
            "İskonto Kart %": it["card_discount"],
            "Nakit Birim": it["cash_unit"],
            "Kart Birim": it["card_unit"],
            "Toplam Liste": it["line_list"],
            "Toplam Nakit": it["line_cash"],
            "Toplam Kart": it["line_card"],
        })
    df = pd.DataFrame(rows)
    totals_df = pd.DataFrame([
        {"Aranan": "GENEL TOPLAM", "Toplam Liste": q["totals"]["list"],
         "Toplam Nakit": q["totals"]["cash"], "Toplam Kart": q["totals"]["card"]}
    ])
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        df.to_excel(w, sheet_name="Teklif", index=False)
        totals_df.to_excel(w, sheet_name="Toplam", index=False)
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
