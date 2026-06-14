"""PRAMID Pricing Portal — backend regression tests."""
import io
import os
import time
import pytest
import requests
from openpyxl import Workbook

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE:
    # Fallback to reading the frontend .env file
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE = line.split("=", 1)[1].strip().rstrip("/")
                break

ADMIN_EMAIL = "admin@pramid.com"
ADMIN_PASSWORD = "Pramid2026!"


@pytest.fixture(scope="session")
def s():
    sess = requests.Session()
    sess.headers.update({"Content-Type": "application/json"})
    return sess


@pytest.fixture(scope="session")
def admin_token(s):
    r = s.post(f"{BASE}/api/admin/login",
               json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, f"admin login failed: {r.status_code} {r.text}"
    data = r.json()
    assert "token" in data
    return data["token"]


@pytest.fixture(scope="session")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture(scope="session")
def customer_id(s):
    r = s.post(f"{BASE}/api/customers", json={
        "name": "TEST_Mehmet", "company": "TEST_Co Ltd.", "phone": "0555 111 22 33"
    })
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["name"] == "TEST_Mehmet"
    return data["id"]


# ---------- Public ----------
class TestPublic:
    def test_root(self, s):
        r = s.get(f"{BASE}/api/")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

    def test_brands_list(self, s):
        r = s.get(f"{BASE}/api/brands")
        assert r.status_code == 200
        brands = r.json()
        names = {b["name"] for b in brands}
        assert {"ECA", "Kalde", "Pipelife", "Beyco"}.issubset(names)


# ---------- Customer + Quote ----------
class TestQuoteFlow:
    def test_create_quote_matches_samples(self, s, customer_id):
        lines = [
            "10 Adet ECA Proteus Premix 24",
            "50 Metre Kalde PPRC Boru 25 mm",
            "20 Adet Küresel Vana 3/4",
            "15 Adet Panel Radyatör 60x100",
        ]
        r = s.post(f"{BASE}/api/quotes", json={"customer_id": customer_id, "lines": lines})
        assert r.status_code == 200, r.text
        q = r.json()
        assert "id" in q and "items" in q and "totals" in q
        assert len(q["items"]) == 4
        # at least 3 of 4 should match (high-fuzzy)
        matched = [i for i in q["items"] if i["matched"]]
        assert len(matched) >= 3, f"only {len(matched)} matched: {q['items']}"
        # totals non-zero
        assert q["totals"]["list"] > 0
        assert q["totals"]["cash"] > 0
        # cash should be lower than list (discount applied)
        assert q["totals"]["cash"] < q["totals"]["list"]
        # share quote_id
        pytest.quote_id = q["id"]

    def test_quote_persistence(self, s):
        qid = getattr(pytest, "quote_id", None)
        assert qid, "previous test must have created quote"
        r = s.get(f"{BASE}/api/quotes/{qid}")
        assert r.status_code == 200
        assert r.json()["id"] == qid

    def test_pdf_export(self, s):
        qid = getattr(pytest, "quote_id", None)
        r = s.get(f"{BASE}/api/quotes/{qid}/pdf")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("application/pdf")
        assert r.content[:4] == b"%PDF"

    def test_excel_export(self, s):
        qid = getattr(pytest, "quote_id", None)
        r = s.get(f"{BASE}/api/quotes/{qid}/excel")
        assert r.status_code == 200
        # xlsx magic bytes (PK zip)
        assert r.content[:2] == b"PK"

    def test_quote_invalid_customer(self, s):
        r = s.post(f"{BASE}/api/quotes",
                   json={"customer_id": "nonexistent-id-xyz", "lines": ["10 Test"]})
        assert r.status_code == 404


# ---------- Admin ----------
class TestAdminAuth:
    def test_login_wrong(self, s):
        r = s.post(f"{BASE}/api/admin/login",
                   json={"email": ADMIN_EMAIL, "password": "wrong"})
        assert r.status_code == 401

    def test_admin_brands_requires_auth(self, s):
        r = requests.get(f"{BASE}/api/admin/brands")
        assert r.status_code in (401, 403)

    def test_admin_brands_with_auth(self, admin_headers):
        r = requests.get(f"{BASE}/api/admin/brands", headers=admin_headers)
        assert r.status_code == 200
        assert len(r.json()) >= 4


class TestAdminBrandCRUD:
    def test_create_update_delete_brand(self, admin_headers):
        # CREATE
        name = f"TEST_Brand_{int(time.time())}"
        r = requests.post(f"{BASE}/api/admin/brands", headers=admin_headers,
                          json={"name": name, "cash_discount": 30, "card_discount": 25})
        assert r.status_code == 200, r.text
        brand = r.json()
        bid = brand["id"]
        assert brand["name"] == name
        assert brand["cash_discount"] == 30

        # UPDATE cash_discount
        r = requests.put(f"{BASE}/api/admin/brands/{bid}", headers=admin_headers,
                         json={"cash_discount": 45})
        assert r.status_code == 200
        assert r.json()["cash_discount"] == 45

        # Verify via GET
        r = requests.get(f"{BASE}/api/admin/brands", headers=admin_headers)
        found = [b for b in r.json() if b["id"] == bid][0]
        assert found["cash_discount"] == 45

        # DELETE
        r = requests.delete(f"{BASE}/api/admin/brands/{bid}", headers=admin_headers)
        assert r.status_code == 200

    def test_edit_default_brand(self, admin_headers):
        r = requests.get(f"{BASE}/api/admin/brands", headers=admin_headers)
        eca = [b for b in r.json() if b["name"] == "ECA"][0]
        original = eca["cash_discount"]
        # update
        r = requests.put(f"{BASE}/api/admin/brands/{eca['id']}", headers=admin_headers,
                         json={"cash_discount": original + 1})
        assert r.status_code == 200
        assert r.json()["cash_discount"] == original + 1
        # restore
        requests.put(f"{BASE}/api/admin/brands/{eca['id']}", headers=admin_headers,
                     json={"cash_discount": original})


class TestAdminExcelImport:
    def _make_excel(self):
        wb = Workbook()
        ws = wb.active
        ws.append(["Ürün Kodu", "Ürün Adı", "Liste Fiyatı"])
        ws.append(["P001", "TEST_Ürün A", "1.250,50"])
        ws.append(["P002", "TEST_Ürün B", "2750,00"])
        ws.append(["P003", "TEST_Ürün C", "3.999"])
        ws.append(["", "", ""])  # empty row
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return buf

    def test_preview_and_import(self, admin_headers):
        # create a brand to import into
        name = f"TEST_ImportBrand_{int(time.time())}"
        r = requests.post(f"{BASE}/api/admin/brands", headers=admin_headers,
                          json={"name": name, "cash_discount": 20, "card_discount": 10})
        bid = r.json()["id"]

        # preview
        files = {"file": ("test.xlsx", self._make_excel(),
                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
        r = requests.post(f"{BASE}/api/admin/brands/{bid}/preview",
                          headers=admin_headers, files=files)
        assert r.status_code == 200, r.text
        prev = r.json()
        assert "upload_id" in prev
        sug = prev["suggestions"]
        # auto-detect should pick these
        assert sug["code_col"] == "Ürün Kodu"
        assert sug["name_col"] == "Ürün Adı"
        assert sug["price_col"] == "Liste Fiyatı"

        # import
        r = requests.post(f"{BASE}/api/admin/brands/{bid}/import",
                          headers=admin_headers,
                          json={
                              "upload_id": prev["upload_id"],
                              "code_col": sug["code_col"],
                              "name_col": sug["name_col"],
                              "price_col": sug["price_col"],
                          })
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["imported"] == 3

        # verify product_count updated
        r = requests.get(f"{BASE}/api/admin/brands", headers=admin_headers)
        br = [b for b in r.json() if b["id"] == bid][0]
        assert br["product_count"] == 3

        # cleanup
        requests.delete(f"{BASE}/api/admin/brands/{bid}", headers=admin_headers)


class TestAdminQuotes:
    def test_quotes_list_and_detail(self, admin_headers):
        r = requests.get(f"{BASE}/api/admin/quotes", headers=admin_headers)
        assert r.status_code == 200
        quotes = r.json()
        assert len(quotes) > 0
        first = quotes[0]
        assert "customer" in first
        assert "item_count" in first

        # detail
        r = requests.get(f"{BASE}/api/admin/quotes/{first['id']}", headers=admin_headers)
        assert r.status_code == 200
        assert "items" in r.json()
