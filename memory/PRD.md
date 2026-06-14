# PRAMID Toplu Fiyatlandırma Portalı — PRD

## Problem Statement (Original — TR)
PRAMID İnşaat müşterilerinin satış temsilcisini aramadan veya WhatsApp üzerinden yazmadan,
ihtiyaç duydukları ürünlerin fiyatlarını toplu olarak sorgulayabilecekleri bir B2B
fiyatlandırma portalı. Sistem teklif hazırlama amaçlıdır — sipariş/ödeme/e-ticaret yok.

## Architecture
- **Backend**: FastAPI (Python) + MongoDB (motor)
- **Matching**: Hybrid — rapidfuzz `token_set_ratio` ≥78, Claude Sonnet 4.5 LLM fallback (via emergentintegrations)
- **Exports**: ReportLab (PDF, corporate format), openpyxl (XLSX)
- **Auth**: JWT (12h) for single admin from env vars
- **Frontend**: React 19 + React Router + shadcn/ui + IBM Plex Sans
- **Theme**: Light, Corporate Navy #1E3A5F + Construction Orange #F97316

## User Personas
1. **B2B Müşteri (toptan alıcı)** — mühendis/teknik satınalmacı; gerek 30-50 kalemlik
   hızlı fiyat alıyor; üye olmaz, sadece ad/firma/telefon bırakır.
2. **PRAMID Yönetici** — satış departmanı; markaları yönetir, Excel fiyat listelerini
   yükler, gelen teklif taleplerini görür.

## Core Requirements
- Login-less customer entry: Name + Company + Phone
- Bulk product input (text lines OR Excel upload)
- Smart matching (fuzzy + AI fallback) — no alternative suggestions, single best match
- Multi-brand pricing with cash & card discount rates
- Result table: Searched | Matched | Qty | List | Disc | Cash | Card
- Grand totals
- PDF / Excel export (corporate quote format)
- Admin panel: brand CRUD, discount management, Excel upload with manual column mapping,
  quote requests viewer

## Implemented (Feb 2026)
- ✅ Customer entry flow with localStorage session
- ✅ Workspace: text + excel input, results table, totals card
- ✅ Hybrid matching (rapidfuzz + Claude Sonnet fallback)
- ✅ PDF export (corporate format with navy header, orange divider, totals box)
- ✅ Excel export (Teklif + Toplam sheets)
- ✅ Admin JWT auth with default account
- ✅ Brand CRUD with discount rate inputs
- ✅ Excel upload with auto-detection + manual column mapping (3-column mapper)
- ✅ TR-format price parsing (1.250,50 → 1250.50)
- ✅ Quote requests viewer with detail dialog
- ✅ 4 seeded default brands (ECA, Kalde, Pipelife, Beyco) + ~15 sample products
- ✅ Turkish UI throughout, IBM Plex Sans typography
- ✅ Responsive layout (mobile to large screens)
- ✅ data-testid on every interactive element

## Backlog (P1/P2)
- **P1**: Move match scores ≥78 only to UI as "high confidence", flag fuzzy-low as
  "Onayla?" badge for user review
- **P1**: Brand selection filter on Workspace (limit search to selected brands)
- **P1**: Quote PDF — add KDV options (toggle %20 inclusion)
- **P2**: Multi-admin support with role-based access
- **P2**: Rate limiting on admin login (brute-force protection)
- **P2**: TTL index on `uploads` collection to auto-clean orphan previews
- **P2**: Quote share via secret link (UUID slug) — already half-built (PDF/Excel endpoints public)
- **P2**: Discount history audit log

## Test Coverage
- Backend pytest suite: /app/backend/tests/test_pramid_api.py (14/14 passing)
- Admin credentials: `/app/memory/test_credentials.md`
