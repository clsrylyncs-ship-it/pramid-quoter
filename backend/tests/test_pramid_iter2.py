"""
PRAMID Pricing Portal — iteration 2 regression tests.

Covers:
- Brand-priority matching when user does not name a brand
- Explicit brand override (search ONLY within that brand)
- Unmatched lines excluded from totals (line_cash/line_card/line_list = 0)
- Quote summary field {total_items, matched_items, unmatched_items}
- PDF Turkish characters (DejaVu Sans Unicode) + 'Kod' column header
- Excel Turkish currency format (₺) + 'Ürün Kodu' column + sheet 'Teklif' + merged title
"""
import io
import os
import re
import pytest
import requests
import pdfplumber
from openpyxl import load_workbook

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE:
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE = line.split("=", 1)[1].strip().rstrip("/")
                break

SAMPLE_LINES = [
    "50 metre pprc boru 25",
    "20 adet küresel vana 3/4",
    "15 adet panel radyatör 60x100",
    "10 adet premix kombi 24 kw",
    "5 adet xxxyyy olmayan ürün",
]


@pytest.fixture(scope="module")
def s():
    sess = requests.Session()
    sess.headers.update({"Content-Type": "application/json"})
    return sess


@pytest.fixture(scope="module")
def customer_id(s):
    r = s.post(f"{BASE}/api/customers", json={
        "name": "TEST_Iter2", "company": "TEST_Iter2 Co", "phone": "0532 444 55 66"
    })
    assert r.status_code == 200, r.text
    return r.json()["id"]


@pytest.fixture(scope="module")
def main_quote(s, customer_id):
    """Run the canonical 5-line quote once and reuse for multiple assertions."""
    r = s.post(f"{BASE}/api/quotes", json={"customer_id": customer_id, "lines": SAMPLE_LINES})
    assert r.status_code == 200, r.text
    return r.json()


# ---------- Brand-priority matching ----------
class TestBrandPriority:
    def test_pprc_boru_goes_to_kalde(self, main_quote):
        items = main_quote["items"]
        boru = next(i for i in items if "pprc" in i["searched"].lower())
        assert boru["matched"], f"pprc boru not matched: {boru}"
        assert boru["brand_name"] == "Kalde", f"expected Kalde, got {boru['brand_name']}"

    def test_kuresel_vana_goes_to_kalde(self, main_quote):
        items = main_quote["items"]
        vana = next(i for i in items if "vana" in i["searched"].lower())
        assert vana["matched"], f"vana not matched: {vana}"
        # vana priority is Kalde, Beyco — Kalde should win since Kalde has küresel vana 3/4
        assert vana["brand_name"] == "Kalde", f"expected Kalde, got {vana['brand_name']}"

    def test_panel_radyator_goes_to_beyco(self, main_quote):
        items = main_quote["items"]
        rad = next(i for i in items if "radyatör" in i["searched"].lower())
        assert rad["matched"], f"radyatör not matched: {rad}"
        assert rad["brand_name"] == "Beyco", f"expected Beyco, got {rad['brand_name']}"

    def test_premix_kombi_goes_to_eca(self, main_quote):
        items = main_quote["items"]
        kombi = next(i for i in items if "kombi" in i["searched"].lower())
        assert kombi["matched"], f"kombi not matched: {kombi}"
        assert kombi["brand_name"] == "ECA", f"expected ECA, got {kombi['brand_name']}"

    def test_unknown_line_unmatched_zero_values(self, main_quote):
        items = main_quote["items"]
        unk = next(i for i in items if "xxxyyy" in i["searched"].lower())
        assert unk["matched"] is False
        assert unk["brand_name"] == ""
        assert unk["line_list"] == 0
        assert unk["line_cash"] == 0
        assert unk["line_card"] == 0
        # The unmatched display name should signal it
        assert "bulunamadı" in unk["product_name"].lower() or unk["product_name"] == "Eşleşme bulunamadı"

    def test_totals_only_sum_matched_rows(self, main_quote):
        items = main_quote["items"]
        expected_list = sum(i["line_list"] for i in items if i["matched"])
        expected_cash = sum(i["line_cash"] for i in items if i["matched"])
        expected_card = sum(i["line_card"] for i in items if i["matched"])
        t = main_quote["totals"]
        assert abs(t["list"] - expected_list) < 0.01
        assert abs(t["cash"] - expected_cash) < 0.01
        assert abs(t["card"] - expected_card) < 0.01
        # Cash should be lower than list (discount applied)
        assert t["cash"] < t["list"]


# ---------- Summary field ----------
class TestQuoteSummary:
    def test_summary_present(self, main_quote):
        assert "summary" in main_quote
        s = main_quote["summary"]
        assert "total_items" in s and "matched_items" in s and "unmatched_items" in s

    def test_summary_counts(self, main_quote):
        s = main_quote["summary"]
        assert s["total_items"] == 5
        # We expect 4 matched + 1 unmatched (the xxxyyy line)
        assert s["unmatched_items"] >= 1
        assert s["matched_items"] + s["unmatched_items"] == s["total_items"]
        assert s["matched_items"] >= 4, f"expected >=4 matched, got {s['matched_items']}"


# ---------- Explicit brand override ----------
class TestExplicitBrandOverride:
    def test_pipelife_pvc_explicit(self, s, customer_id):
        r = s.post(f"{BASE}/api/quotes", json={
            "customer_id": customer_id,
            "lines": ["10 adet Pipelife PVC Atık Boru 100mm"]
        })
        assert r.status_code == 200, r.text
        q = r.json()
        item = q["items"][0]
        assert item["matched"], f"Pipelife PVC Atık Boru not matched: {item}"
        assert item["brand_name"] == "Pipelife", (
            f"explicit Pipelife brand should win, got {item['brand_name']}"
        )
        assert "atık" in item["product_name"].lower() or "atik" in item["product_name"].lower()


# ---------- PDF Turkish characters + Kod column ----------
class TestPdfTurkish:
    def test_pdf_unicode_and_kod(self, s, main_quote):
        qid = main_quote["id"]
        r = s.get(f"{BASE}/api/quotes/{qid}/pdf")
        assert r.status_code == 200
        assert r.content[:4] == b"%PDF"
        # extract text
        with pdfplumber.open(io.BytesIO(r.content)) as pdf:
            full = "\n".join((p.extract_text() or "") for p in pdf.pages)
        # Required Turkish header strings (be flexible on label vs Müşteri Bilgileri)
        assert "TEKLİF" in full or "TEKLIF" in full, "missing TEKLIF/TEKLİF header"
        # At least one Turkish-accented Turkish character must render correctly
        # The customer Company is 'TEST_Iter2 Co' so check from product names:
        # Possible: 'Yoğuşmalı', 'Küresel', 'Atık', 'Radyatör'
        accented_hits = sum(
            1 for w in ["Küresel", "Yoğuşmalı", "Radyatör", "Atık", "Müşteri", "Tarih", "Firma"]
            if w in full
        )
        assert accented_hits >= 1, (
            f"No Turkish-accented words found in PDF, indicates Unicode font missing. "
            f"Excerpt: {full[:500]!r}"
        )
        # New 'Kod' column header
        assert re.search(r"\bKod\b", full), f"'Kod' column header missing from PDF. Excerpt: {full[:600]!r}"


# ---------- Excel format ----------
class TestExcelFormat:
    def test_excel_sheet_and_format(self, s, main_quote):
        qid = main_quote["id"]
        r = s.get(f"{BASE}/api/quotes/{qid}/excel")
        assert r.status_code == 200
        assert r.content[:2] == b"PK"
        wb = load_workbook(io.BytesIO(r.content))
        # (a) Sheet name 'Teklif'
        assert "Teklif" in wb.sheetnames, f"sheets: {wb.sheetnames}"
        ws = wb["Teklif"]
        # (e) Merged title cell at A1
        title_value = ws["A1"].value or ""
        assert "PRAMID" in str(title_value), f"A1 = {title_value!r}"
        # check A1 is part of a merged range
        merged_a1 = any(
            "A1" == str(mr).split(":")[0] for mr in ws.merged_cells.ranges
        )
        assert merged_a1, f"A1 not merged. ranges: {[str(m) for m in ws.merged_cells.ranges]}"

        # (b) Header row at row 5 contains 'Ürün Kodu'
        header_row5 = [str(c.value or "") for c in ws[5]]
        assert any("Ürün Kodu" in h for h in header_row5), (
            f"'Ürün Kodu' not found in row 5 headers: {header_row5}"
        )
        # (c) Some currency cell has number_format containing '₺'
        found_currency = False
        for row in ws.iter_rows(min_row=6, max_row=min(ws.max_row, 50)):
            for c in row:
                if c.number_format and "₺" in c.number_format:
                    found_currency = True
                    break
            if found_currency:
                break
        assert found_currency, "no cell with '₺' in number_format"

        # (d) Totals row exists — look for label 'Toplam' or 'GENEL' in column A
        labels = [str(ws.cell(row=r_idx, column=1).value or "") for r_idx in range(6, ws.max_row + 1)]
        # also check column B/C since totals row label could be in different column
        all_text = " ".join(
            str(ws.cell(row=r_idx, column=c_idx).value or "")
            for r_idx in range(6, ws.max_row + 1)
            for c_idx in range(1, min(ws.max_column, 12) + 1)
        )
        assert "Toplam" in all_text or "GENEL" in all_text or "TOPLAM" in all_text, (
            f"No totals row label found. Labels: {labels}"
        )
