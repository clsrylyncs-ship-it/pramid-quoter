"""
PRAMID Pricing Portal — iteration 3 regression tests.

Covers:
- Admin CRUD for /api/admin/category-priorities (GET / POST / PUT / DELETE)
- Public /api/products/search (no-auth, q empty, q fuzzy, brand_id filter)
- Public /api/quotes/{id}/items/{idx}/match (manual match happy path + 400/404 errors)
- Matching uses DB-stored category priorities (mutate kombi -> Beyco then revert)
- Deleting all categories falls back to global match (no hardcoded behavior)
"""
import os
import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE:
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE = line.split("=", 1)[1].strip().rstrip("/")
                break

ADMIN_EMAIL = "admin@pramid.com"
ADMIN_PASS = "Pramid2026!"


# ---------- Fixtures ----------
@pytest.fixture(scope="module")
def s():
    sess = requests.Session()
    sess.headers.update({"Content-Type": "application/json"})
    return sess


@pytest.fixture(scope="module")
def admin_token(s):
    r = s.post(f"{BASE}/api/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASS})
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="module")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture(scope="module")
def brands(s):
    r = s.get(f"{BASE}/api/brands")
    assert r.status_code == 200
    return r.json()


@pytest.fixture(scope="module")
def brand_by_name(brands):
    return {b["name"]: b for b in brands}


@pytest.fixture(scope="module")
def eca_product(s, brand_by_name):
    """Find any ECA Confeo/Proteus product for manual-match test."""
    eca_id = brand_by_name["ECA"]["id"]
    r = s.get(f"{BASE}/api/products/search", params={"q": "premix", "brand_id": eca_id})
    assert r.status_code == 200, r.text
    results = r.json()
    assert len(results) >= 1
    return results[0]


@pytest.fixture(scope="module")
def customer_id(s):
    r = s.post(f"{BASE}/api/customers", json={
        "name": "TEST_Iter3", "company": "TEST_Iter3 Co", "phone": "0532 777 88 99"
    })
    assert r.status_code == 200, r.text
    return r.json()["id"]


# ---------- Category Priorities CRUD ----------
class TestCategoryPrioritiesCRUD:
    def test_requires_auth(self, s):
        r = s.get(f"{BASE}/api/admin/category-priorities")
        assert r.status_code in (401, 403), f"expected 401/403, got {r.status_code}"

    def test_list_returns_seeded_four(self, s, admin_headers):
        r = s.get(f"{BASE}/api/admin/category-priorities", headers=admin_headers)
        assert r.status_code == 200, r.text
        cats = r.json()
        keys = {c["key"] for c in cats}
        for required in ("kombi", "vana", "radyator", "boru"):
            assert required in keys, f"missing category {required}; got {keys}"
        kombi = next(c for c in cats if c["key"] == "kombi")
        assert "ECA" in kombi["brand_priority"]
        assert any("kombi" in k.lower() for k in kombi["keywords"])
        rad = next(c for c in cats if c["key"] == "radyator")
        assert "Beyco" in rad["brand_priority"]
        boru = next(c for c in cats if c["key"] == "boru")
        assert boru["brand_priority"][0] == "Kalde"

    def test_create_and_duplicate_key(self, s, admin_headers):
        payload = {
            "key": "TEST_dup_cat",
            "label": "Test Dup",
            "keywords": ["foo", "bar"],
            "brand_priority": ["Kalde"],
            "sort_order": 99,
        }
        # cleanup if leftover
        r0 = s.get(f"{BASE}/api/admin/category-priorities", headers=admin_headers)
        for c in r0.json():
            if c["key"] == payload["key"]:
                s.delete(f"{BASE}/api/admin/category-priorities/{c['id']}", headers=admin_headers)
        r = s.post(f"{BASE}/api/admin/category-priorities", headers=admin_headers, json=payload)
        assert r.status_code == 200, r.text
        created = r.json()
        assert created["key"] == "TEST_dup_cat"
        assert created["brand_priority"] == ["Kalde"]
        # duplicate
        r2 = s.post(f"{BASE}/api/admin/category-priorities", headers=admin_headers, json=payload)
        assert r2.status_code == 400, f"expected 400 on dup, got {r2.status_code}: {r2.text}"
        # cleanup
        d = s.delete(f"{BASE}/api/admin/category-priorities/{created['id']}", headers=admin_headers)
        assert d.status_code == 200

    def test_update_changes_matching_behavior(self, s, admin_headers, customer_id):
        """Change kombi brand_priority from [ECA] to [Beyco]; new query should NOT match ECA."""
        # 1. fetch kombi
        r = s.get(f"{BASE}/api/admin/category-priorities", headers=admin_headers)
        cats = r.json()
        kombi = next(c for c in cats if c["key"] == "kombi")
        original_priority = list(kombi["brand_priority"])
        cat_id = kombi["id"]
        # 2. update to [Beyco]
        r2 = s.put(f"{BASE}/api/admin/category-priorities/{cat_id}", headers=admin_headers,
                   json={"brand_priority": ["Beyco"]})
        assert r2.status_code == 200, r2.text
        assert r2.json()["brand_priority"] == ["Beyco"]
        try:
            # 3. create a quote with a kombi line — should NOT be matched to ECA
            r3 = s.post(f"{BASE}/api/quotes", json={
                "customer_id": customer_id,
                "lines": ["1 adet premix kombi 24"]
            })
            assert r3.status_code == 200, r3.text
            item = r3.json()["items"][0]
            # Beyco has no kombi product, so item.matched may be False OR
            # if matched, brand must NOT be ECA (since ECA is no longer in priority).
            if item["matched"]:
                assert item["brand_name"] != "ECA", (
                    f"kombi still matched to ECA despite priority change: {item}"
                )
        finally:
            # 4. restore
            r4 = s.put(f"{BASE}/api/admin/category-priorities/{cat_id}", headers=admin_headers,
                       json={"brand_priority": original_priority})
            assert r4.status_code == 200
        # 5. verify restoration with another quote
        r5 = s.post(f"{BASE}/api/quotes", json={
            "customer_id": customer_id,
            "lines": ["1 adet premix kombi 24"]
        })
        assert r5.status_code == 200
        item5 = r5.json()["items"][0]
        assert item5["matched"], "after restore kombi should match"
        assert item5["brand_name"] == "ECA", (
            f"after restore expected ECA, got {item5['brand_name']}"
        )

    def test_update_nonexistent_returns_404(self, s, admin_headers):
        r = s.put(f"{BASE}/api/admin/category-priorities/does-not-exist",
                  headers=admin_headers, json={"label": "x"})
        assert r.status_code == 404

    def test_delete_nonexistent_returns_404(self, s, admin_headers):
        r = s.delete(f"{BASE}/api/admin/category-priorities/does-not-exist",
                     headers=admin_headers)
        assert r.status_code == 404


# ---------- Products Search ----------
class TestProductsSearch:
    def test_no_auth_required(self, s):
        # No headers — should work
        r = s.get(f"{BASE}/api/products/search", params={"q": "premix"})
        assert r.status_code == 200, r.text

    def test_premix_returns_confeo_and_proteus(self, s):
        r = s.get(f"{BASE}/api/products/search", params={"q": "premix"})
        assert r.status_code == 200
        names = [p["name"] for p in r.json()]
        joined = " | ".join(names).lower()
        assert "confeo premix" in joined, f"Confeo Premix missing: {names}"
        assert "proteus premix" in joined, f"Proteus Premix missing: {names}"
        # Verify ECA brand for these
        for p in r.json():
            if "premix" in p["name"].lower():
                assert p["brand_name"] == "ECA"

    def test_empty_q_returns_up_to_limit(self, s):
        r = s.get(f"{BASE}/api/products/search", params={"q": "", "limit": 5})
        assert r.status_code == 200
        data = r.json()
        assert 1 <= len(data) <= 5
        for p in data:
            assert "id" in p and "brand_name" in p and "name" in p
            assert "list_price" in p
            assert "_id" not in p

    def test_brand_id_filter(self, s, brand_by_name):
        eca_id = brand_by_name["ECA"]["id"]
        r = s.get(f"{BASE}/api/products/search", params={"brand_id": eca_id, "limit": 50})
        assert r.status_code == 200
        results = r.json()
        assert len(results) >= 1
        for p in results:
            assert p["brand_id"] == eca_id
            assert p["brand_name"] == "ECA"


# ---------- Manual Match ----------
class TestManualMatch:
    @pytest.fixture(scope="class")
    def quote_with_unmatched(self, s, customer_id):
        r = s.post(f"{BASE}/api/quotes", json={
            "customer_id": customer_id,
            "lines": ["5 adet xxxyyyzzz olmayan ürün TEST_manualmatch"]
        })
        assert r.status_code == 200, r.text
        q = r.json()
        assert q["items"][0]["matched"] is False
        return q

    def test_happy_path(self, s, quote_with_unmatched, eca_product):
        qid = quote_with_unmatched["id"]
        r = s.post(
            f"{BASE}/api/quotes/{qid}/items/0/match",
            json={"product_id": eca_product["id"]}
        )
        assert r.status_code == 200, r.text
        q = r.json()
        item = q["items"][0]
        # matched flags
        assert item["matched"] is True
        assert item["match_via"] == "manual"
        assert item["match_score"] == 100
        assert item["brand_name"] == "ECA"
        assert item["product_name"] == eca_product["name"]
        assert item["qty"] == 5.0 or item["qty"] == 5  # qty preserved
        # totals non-zero
        assert item["line_list"] > 0
        assert item["line_cash"] > 0
        assert item["line_card"] > 0
        # summary updated
        sm = q["summary"]
        assert sm["matched_items"] == 1
        assert sm["unmatched_items"] == 0
        assert sm["total_items"] == 1
        # totals
        t = q["totals"]
        assert t["list"] > 0
        assert t["cash"] > 0
        assert abs(t["list"] - item["line_list"]) < 0.01
        # persistence — GET admin quote and assert same
        # public quote read isn't available; use admin
        ar = s.post(f"{BASE}/api/admin/login",
                    json={"email": ADMIN_EMAIL, "password": ADMIN_PASS})
        tok = ar.json()["token"]
        r2 = s.get(f"{BASE}/api/admin/quotes/{qid}",
                   headers={"Authorization": f"Bearer {tok}"})
        assert r2.status_code == 200
        persisted = r2.json()
        assert persisted["items"][0]["match_via"] == "manual"
        assert persisted["items"][0]["product_name"] == eca_product["name"]

    def test_invalid_item_idx(self, s, customer_id, eca_product):
        # create a quote with 1 item
        r = s.post(f"{BASE}/api/quotes", json={
            "customer_id": customer_id,
            "lines": ["1 adet xxx TEST_bad_idx"]
        })
        qid = r.json()["id"]
        bad = s.post(f"{BASE}/api/quotes/{qid}/items/99/match",
                     json={"product_id": eca_product["id"]})
        assert bad.status_code == 400, bad.text

    def test_invalid_product_id(self, s, customer_id):
        r = s.post(f"{BASE}/api/quotes", json={
            "customer_id": customer_id,
            "lines": ["1 adet yyy TEST_bad_product"]
        })
        qid = r.json()["id"]
        bad = s.post(f"{BASE}/api/quotes/{qid}/items/0/match",
                     json={"product_id": "does-not-exist-xxxx"})
        assert bad.status_code == 404, bad.text

    def test_missing_quote(self, s, eca_product):
        bad = s.post(f"{BASE}/api/quotes/does-not-exist-quote/items/0/match",
                     json={"product_id": eca_product["id"]})
        assert bad.status_code == 404


# ---------- DB-only matching (no hardcoded) ----------
class TestDbOnlyMatching:
    def test_delete_all_categories_falls_back_to_global(self, s, admin_headers, customer_id):
        """When category_priorities is empty, queries should still match via global LLM/fuzzy."""
        # snapshot
        r = s.get(f"{BASE}/api/admin/category-priorities", headers=admin_headers)
        original = r.json()
        # delete all
        for c in original:
            d = s.delete(f"{BASE}/api/admin/category-priorities/{c['id']}",
                         headers=admin_headers)
            assert d.status_code == 200
        try:
            # confirm empty
            r2 = s.get(f"{BASE}/api/admin/category-priorities", headers=admin_headers)
            assert r2.json() == []
            # küresel vana 3/4 query — without categories, system should still
            # match via fuzzy/global across all brands (Kalde has Küresel Vana 3/4)
            rq = s.post(f"{BASE}/api/quotes", json={
                "customer_id": customer_id,
                "lines": ["1 adet küresel vana 3/4 TEST_nocat"]
            })
            assert rq.status_code == 200, rq.text
            item = rq.json()["items"][0]
            # We don't enforce which brand wins (since there's no category priority),
            # but the line should still get matched via global fuzzy across all brands.
            assert item["matched"] is True, (
                f"global fallback failed when categories empty: {item}"
            )
            # And it should logically pick Kalde because Kalde has 'Küresel Vana 3/4'
            assert "vana" in item["product_name"].lower()
        finally:
            # restore originals
            for c in original:
                payload = {
                    "key": c["key"],
                    "label": c["label"],
                    "keywords": c.get("keywords", []),
                    "brand_priority": c.get("brand_priority", []),
                    "sort_order": c.get("sort_order", 0),
                }
                rp = s.post(f"{BASE}/api/admin/category-priorities",
                            headers=admin_headers, json=payload)
                assert rp.status_code == 200, f"restore failed: {rp.text}"
        # verify restored count
        rfin = s.get(f"{BASE}/api/admin/category-priorities", headers=admin_headers)
        keys_after = {c["key"] for c in rfin.json()}
        for k in ("kombi", "vana", "radyator", "boru"):
            assert k in keys_after, f"failed to restore {k}; have {keys_after}"
