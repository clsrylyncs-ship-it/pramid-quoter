import { useState, useEffect } from "react";
import { Routes, Route, useNavigate, NavLink, Navigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription,
} from "@/components/ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { toast } from "sonner";
import { adminApi, clearAdminToken, fmtTRY, fmtDate } from "@/lib/api";
import { ADMIN } from "@/constants/testIds";
import {
  Boxes, FileText, LogOut, Plus, Pencil, Trash2, Upload,
  Package, ShieldCheck, Users, BarChart3, FileSpreadsheet, Eye, Tag,
} from "lucide-react";
import CategoriesView from "@/pages/admin/CategoriesView";

export default function AdminDashboard() {
  const nav = useNavigate();
  const logout = () => {
    clearAdminToken();
    nav("/admin/login");
  };

  return (
    <div className="min-h-screen flex bg-[#F8FAFC]">
      {/* Sidebar */}
      <aside className="w-60 bg-[#1E3A5F] text-white flex flex-col">
        <div className="px-6 py-5 border-b border-white/10">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 bg-[#F97316] flex items-center justify-center font-bold text-sm rounded-sm">
              P
            </div>
            <div>
              <div className="font-bold tracking-tight">PRAMID</div>
              <div className="text-[10px] uppercase tracking-[0.18em] text-white/60">
                Admin
              </div>
            </div>
          </div>
        </div>

        <nav className="flex-1 py-4 space-y-1 px-3">
          <SideLink to="/admin" end testId={ADMIN.navBrands} icon={<Boxes className="w-4 h-4" />}>
            Markalar
          </SideLink>
          <SideLink to="/admin/products" testId={ADMIN.navProducts} icon={<Package className="w-4 h-4" />}>
            Ürünler
          </SideLink>
          <SideLink to="/admin/categories" testId={ADMIN.navCategories} icon={<Tag className="w-4 h-4" />}>
            Kategori Öncelikleri
          </SideLink>
          <SideLink to="/admin/quotes" testId={ADMIN.navQuotes} icon={<FileText className="w-4 h-4" />}>
            Teklif Talepleri
          </SideLink>
        </nav>

        <div className="p-3 border-t border-white/10">
          <Button
            data-testid={ADMIN.logoutBtn}
            onClick={logout}
            variant="ghost"
            className="w-full justify-start text-white/80 hover:bg-white/10 hover:text-white"
          >
            <LogOut className="w-4 h-4 mr-2" /> Çıkış
          </Button>
        </div>
      </aside>

      <main className="flex-1 overflow-y-auto">
        <Routes>
          <Route index element={<BrandsView />} />
          <Route path="products" element={<ProductsView />} />
          <Route path="categories" element={<CategoriesView PageHeader={PageHeader} />} />
          <Route path="quotes" element={<QuotesView />} />
          <Route path="*" element={<Navigate to="/admin" replace />} />
        </Routes>
      </main>
    </div>
  );
}

function SideLink({ to, end = false, icon, children, testId }) {
  return (
    <NavLink
      to={to}
      end={end}
      data-testid={testId}
      className={({ isActive }) =>
        `flex items-center gap-2.5 px-3 py-2 rounded-md text-sm transition-colors ${
          isActive
            ? "bg-[#F97316] text-white font-medium"
            : "text-white/75 hover:bg-white/10 hover:text-white"
        }`
      }
    >
      {icon}
      {children}
    </NavLink>
  );
}

function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="border-b border-[#E2E8F0] bg-white px-8 py-5 flex items-center justify-between">
      <div>
        <h1 className="text-xl font-bold text-[#1E3A5F] tracking-tight">{title}</h1>
        {subtitle && (
          <p className="text-xs text-[#4B5563] mt-0.5">{subtitle}</p>
        )}
      </div>
      {actions}
    </div>
  );
}

// ---------- Brands view ----------
function BrandsView() {
  const [brands, setBrands] = useState([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(null);
  const [uploadFor, setUploadFor] = useState(null);

  const load = async () => {
    setLoading(true);
    try {
      const res = await adminApi.get("/admin/brands");
      setBrands(res.data);
    } catch {
      toast.error("Markalar alınamadı.");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, []);

  const remove = async (b) => {
    if (!window.confirm(`"${b.name}" markasını ve tüm ürünlerini silmek istediğinize emin misiniz?`)) return;
    try {
      await adminApi.delete(`/admin/brands/${b.id}`);
      toast.success("Marka silindi.");
      load();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Silme hatası.");
    }
  };

  return (
    <div>
      <PageHeader
        title="Marka Yönetimi"
        subtitle="İskontoları düzenleyin, Excel fiyat listelerini yükleyin"
        actions={
          <Button
            data-testid={ADMIN.addBrandBtn}
            onClick={() => setEditing({ name: "", cash_discount: 0, card_discount: 0 })}
            className="bg-[#F97316] hover:bg-[#EA580C] text-white uppercase tracking-wide text-xs"
          >
            <Plus className="w-4 h-4 mr-1.5" /> Yeni Marka
          </Button>
        }
      />
      <div className="p-8">
        {loading ? (
          <div className="text-sm text-[#4B5563]">Yükleniyor…</div>
        ) : brands.length === 0 ? (
          <Card className="border-[#E2E8F0] p-12 text-center">
            <Boxes className="w-10 h-10 mx-auto text-[#1E3A5F] mb-3" />
            <p className="text-sm text-[#4B5563]">Henüz marka eklenmemiş.</p>
          </Card>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {brands.map((b) => (
              <Card key={b.id} className="border-[#E2E8F0] rounded-lg overflow-hidden">
                <div className="bg-[#1E3A5F] h-1" />
                <div className="p-5">
                  <div className="flex items-start justify-between mb-3">
                    <div>
                      <h3 className="text-lg font-bold text-[#1E3A5F] tracking-tight">
                        {b.name}
                      </h3>
                      <p className="text-xs text-[#4B5563] mt-0.5">
                        {b.product_count} ürün
                      </p>
                    </div>
                    <div className="flex gap-1">
                      <button
                        onClick={() => setEditing(b)}
                        className="p-1.5 hover:bg-[#F1F5F9] rounded transition-colors"
                        title="Düzenle"
                      >
                        <Pencil className="w-3.5 h-3.5 text-[#4B5563]" />
                      </button>
                      <button
                        data-testid={`${ADMIN.brandDeleteBtn}-${b.name}`}
                        onClick={() => remove(b)}
                        className="p-1.5 hover:bg-red-50 rounded transition-colors"
                        title="Sil"
                      >
                        <Trash2 className="w-3.5 h-3.5 text-[#EF4444]" />
                      </button>
                    </div>
                  </div>
                  <div className="grid grid-cols-2 gap-3 mb-4">
                    <div className="bg-[#F8FAFC] border border-[#E2E8F0] rounded-md p-2.5">
                      <div className="text-[10px] uppercase tracking-wide text-[#4B5563]">Nakit İsk.</div>
                      <div className="text-lg font-bold text-[#1F2937] tabular-nums">%{b.cash_discount}</div>
                    </div>
                    <div className="bg-[#F8FAFC] border border-[#E2E8F0] rounded-md p-2.5">
                      <div className="text-[10px] uppercase tracking-wide text-[#4B5563]">Kart İsk.</div>
                      <div className="text-lg font-bold text-[#1F2937] tabular-nums">%{b.card_discount}</div>
                    </div>
                  </div>
                  <Button
                    data-testid={`${ADMIN.brandUploadBtn}-${b.name}`}
                    onClick={() => setUploadFor(b)}
                    variant="outline"
                    className="w-full border-[#E2E8F0] text-[#1E3A5F] hover:bg-[#F1F5F9] text-xs uppercase tracking-wide"
                  >
                    <Upload className="w-3.5 h-3.5 mr-1.5" /> Excel Yükle
                  </Button>
                </div>
              </Card>
            ))}
          </div>
        )}
      </div>

      <BrandEditDialog
        key={`edit-${editing?.id || "new"}-${editing ? "open" : "closed"}`}
        brand={editing}
        onClose={() => setEditing(null)}
        onSaved={() => { setEditing(null); load(); }}
      />
      <ExcelUploadDialog
        key={`upload-${uploadFor?.id || "none"}`}
        brand={uploadFor}
        onClose={() => setUploadFor(null)}
        onDone={() => { setUploadFor(null); load(); }}
      />
    </div>
  );
}

function BrandEditDialog({ brand, onClose, onSaved }) {
  const [form, setForm] = useState({
    name: brand?.name || "",
    cash_discount: brand?.cash_discount || 0,
    card_discount: brand?.card_discount || 0,
  });
  const [saving, setSaving] = useState(false);

  if (!brand) return null;
  const isNew = !brand.id;

  const save = async () => {
    setSaving(true);
    try {
      if (isNew) {
        await adminApi.post("/admin/brands", form);
        toast.success("Marka eklendi.");
      } else {
        await adminApi.put(`/admin/brands/${brand.id}`, form);
        toast.success("Marka güncellendi.");
      }
      onSaved();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Kaydedilemedi.");
    } finally { setSaving(false); }
  };

  return (
    <Dialog open={!!brand} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="bg-white max-w-md">
        <DialogHeader>
          <DialogTitle className="text-[#1E3A5F]">
            {isNew ? "Yeni Marka" : `Marka: ${brand.name}`}
          </DialogTitle>
          <DialogDescription className="text-[#4B5563] text-xs">
            İskonto oranları yüzde olarak girilir.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4 py-2">
          <div className="space-y-2">
            <Label className="text-[11px] uppercase tracking-wide text-[#4B5563]">Marka Adı</Label>
            <Input
              data-testid={ADMIN.brandNameInput}
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="border-[#E2E8F0]"
            />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-2">
              <Label className="text-[11px] uppercase tracking-wide text-[#4B5563]">Nakit İsk. %</Label>
              <Input
                data-testid={ADMIN.brandCashInput}
                type="number"
                value={form.cash_discount}
                onChange={(e) => setForm({ ...form, cash_discount: parseFloat(e.target.value) || 0 })}
                className="border-[#E2E8F0] tabular-nums"
              />
            </div>
            <div className="space-y-2">
              <Label className="text-[11px] uppercase tracking-wide text-[#4B5563]">Kart İsk. %</Label>
              <Input
                data-testid={ADMIN.brandCardInput}
                type="number"
                value={form.card_discount}
                onChange={(e) => setForm({ ...form, card_discount: parseFloat(e.target.value) || 0 })}
                className="border-[#E2E8F0] tabular-nums"
              />
            </div>
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>İptal</Button>
          <Button
            data-testid={ADMIN.brandSaveBtn}
            onClick={save}
            disabled={saving}
            className="bg-[#F97316] hover:bg-[#EA580C] text-white"
          >
            {saving ? "Kaydediliyor…" : "Kaydet"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function ExcelUploadDialog({ brand, onClose, onDone }) {
  const [step, setStep] = useState(1);
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [sheet, setSheet] = useState("");
  const [mapping, setMapping] = useState({ code_col: "", name_col: "", price_col: "" });
  const [busy, setBusy] = useState(false);

  if (!brand) return null;

  const upload = async () => {
    if (!file) return toast.error("Dosya seçin.");
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await adminApi.post(`/admin/brands/${brand.id}/preview`, fd, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setPreview(res.data);
      const first = res.data.sheet_names[0];
      setSheet(first);
      setMapping({
        code_col: res.data.suggestions.code_col || "",
        name_col: res.data.suggestions.name_col || "",
        price_col: res.data.suggestions.price_col || "",
      });
      setStep(2);
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Önizleme başarısız.");
    } finally { setBusy(false); }
  };

  const importExcel = async () => {
    if (!mapping.name_col || !mapping.price_col) {
      return toast.error("Ürün Adı ve Liste Fiyatı sütunlarını eşleştirin.");
    }
    setBusy(true);
    try {
      const res = await adminApi.post(`/admin/brands/${brand.id}/import`, {
        upload_id: preview.upload_id,
        ...mapping,
        sheet_name: sheet,
      });
      toast.success(`${res.data.imported} ürün içe aktarıldı. ${res.data.skipped} atlandı.`);
      onDone();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "İçe aktarma başarısız.");
    } finally { setBusy(false); }
  };

  const cols = preview?.sheets[sheet]?.columns || [];
  const previewRows = preview?.sheets[sheet]?.preview || [];

  return (
    <Dialog open={!!brand} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="bg-white max-w-3xl">
        <DialogHeader>
          <DialogTitle className="text-[#1E3A5F]">
            {brand.name} — Excel Fiyat Listesi
          </DialogTitle>
          <DialogDescription className="text-[#4B5563] text-xs">
            {step === 1
              ? "Excel dosyasını yükleyin. Sistem sütun isimlerini otomatik tespit eder."
              : "Sütunları doğru alanlara eşleştirin. Mevcut ürünler değiştirilir."}
          </DialogDescription>
        </DialogHeader>

        {step === 1 && (
          <div className="py-4">
            <label className="block border-2 border-dashed border-[#E2E8F0] rounded-md p-10 text-center hover:border-[#F97316] hover:bg-[#FFF7ED]/30 transition-colors cursor-pointer">
              <input
                type="file"
                accept=".xlsx,.xls"
                onChange={(e) => setFile(e.target.files?.[0])}
                className="hidden"
              />
              <FileSpreadsheet className="w-10 h-10 mx-auto mb-3 text-[#1E3A5F]" />
              <div className="text-sm font-medium text-[#1F2937]">
                {file ? file.name : "Excel dosyası seçin"}
              </div>
              <div className="text-xs text-[#4B5563] mt-1">.xlsx veya .xls</div>
            </label>
            <DialogFooter className="mt-4">
              <Button variant="outline" onClick={onClose}>İptal</Button>
              <Button
                onClick={upload}
                disabled={busy || !file}
                className="bg-[#F97316] hover:bg-[#EA580C] text-white"
              >
                {busy ? "İşleniyor…" : "Devam Et"}
              </Button>
            </DialogFooter>
          </div>
        )}

        {step === 2 && preview && (
          <div className="py-2 space-y-4">
            {preview.sheet_names.length > 1 && (
              <div>
                <Label className="text-[11px] uppercase tracking-wide text-[#4B5563]">Sayfa</Label>
                <Select value={sheet} onValueChange={setSheet}>
                  <SelectTrigger className="border-[#E2E8F0] mt-1.5">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {preview.sheet_names.map((s) => (
                      <SelectItem key={s} value={s}>{s}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            )}

            <div className="grid grid-cols-3 gap-3">
              <MapField
                label="Ürün Kodu (Opsiyonel)"
                value={mapping.code_col}
                onChange={(v) => setMapping({ ...mapping, code_col: v })}
                cols={cols}
                testId={ADMIN.mapCodeSelect}
                allowNone
              />
              <MapField
                label="Ürün Adı *"
                value={mapping.name_col}
                onChange={(v) => setMapping({ ...mapping, name_col: v })}
                cols={cols}
                testId={ADMIN.mapNameSelect}
              />
              <MapField
                label="Liste Fiyatı *"
                value={mapping.price_col}
                onChange={(v) => setMapping({ ...mapping, price_col: v })}
                cols={cols}
                testId={ADMIN.mapPriceSelect}
              />
            </div>

            <div>
              <div className="text-[11px] uppercase tracking-wide text-[#4B5563] mb-2">
                Önizleme — {preview.sheets[sheet]?.rows} satır
              </div>
              <div className="border border-[#E2E8F0] rounded-md overflow-x-auto scroll-soft max-h-56">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="bg-[#F8FAFC]">
                      {cols.map((c) => (
                        <th key={c} className="px-3 py-2 text-left text-[10px] uppercase tracking-wide text-[#4B5563] border-b border-[#E2E8F0]">
                          {c}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {previewRows.map((r, i) => (
                      <tr key={i} className="border-b border-[#F1F5F9]">
                        {r.map((v, j) => (
                          <td key={j} className="px-3 py-2 text-[#1F2937]">{String(v).slice(0, 60)}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <DialogFooter>
              <Button variant="outline" onClick={() => setStep(1)}>Geri</Button>
              <Button
                data-testid={ADMIN.mapImportBtn}
                onClick={importExcel}
                disabled={busy}
                className="bg-[#F97316] hover:bg-[#EA580C] text-white"
              >
                {busy ? "İçe aktarılıyor…" : "İçe Aktar"}
              </Button>
            </DialogFooter>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

function MapField({ label, value, onChange, cols, testId, allowNone }) {
  return (
    <div className="space-y-1.5">
      <Label className="text-[11px] uppercase tracking-wide text-[#4B5563]">{label}</Label>
      <Select value={value || "__none__"} onValueChange={(v) => onChange(v === "__none__" ? "" : v)}>
        <SelectTrigger data-testid={testId} className="border-[#E2E8F0]">
          <SelectValue placeholder="Seçin…" />
        </SelectTrigger>
        <SelectContent>
          {allowNone && <SelectItem value="__none__">— Yok —</SelectItem>}
          {cols.map((c) => (
            <SelectItem key={c} value={c}>{c}</SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

// ---------- Products view ----------
function ProductsView() {
  const [brands, setBrands] = useState([]);
  const [products, setProducts] = useState([]);
  const [selected, setSelected] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    adminApi.get("/admin/brands").then((r) => {
      setBrands(r.data);
      if (r.data[0]) setSelected(r.data[0].id);
    });
  }, []);

  useEffect(() => {
    if (!selected) return;
    setLoading(true);
    adminApi.get("/admin/products", { params: { brand_id: selected } })
      .then((r) => setProducts(r.data))
      .finally(() => setLoading(false));
  }, [selected]);

  return (
    <div>
      <PageHeader
        title="Ürünler"
        subtitle="Yüklenen fiyat listelerinden ürünleri inceleyin"
        actions={
          <Select value={selected} onValueChange={setSelected}>
            <SelectTrigger className="w-48 border-[#E2E8F0]">
              <SelectValue placeholder="Marka seçin…" />
            </SelectTrigger>
            <SelectContent>
              {brands.map((b) => (
                <SelectItem key={b.id} value={b.id}>
                  {b.name} ({b.product_count})
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        }
      />
      <div className="p-8">
        <Card className="border-[#E2E8F0] overflow-hidden">
          <div className="overflow-x-auto scroll-soft">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-[#F8FAFC]">
                  <Th>#</Th>
                  <Th>Ürün Kodu</Th>
                  <Th>Ürün Adı</Th>
                  <Th className="text-right">Liste Fiyatı</Th>
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  <tr><td colSpan={4} className="p-6 text-center text-[#4B5563]">Yükleniyor…</td></tr>
                ) : products.length === 0 ? (
                  <tr><td colSpan={4} className="p-12 text-center text-[#4B5563]">Bu markaya ürün yüklenmemiş.</td></tr>
                ) : products.map((p, i) => (
                  <tr key={p.id} className="border-b border-[#F1F5F9] hover:bg-[#F8FAFC]">
                    <td className="px-4 py-3 text-[#9CA3AF] text-xs font-mono">{String(i + 1).padStart(3, "0")}</td>
                    <td className="px-4 py-3 text-[#4B5563] font-mono text-xs">{p.code || "—"}</td>
                    <td className="px-4 py-3 text-[#1F2937]">{p.name}</td>
                    <td className="px-4 py-3 text-right tabular-nums text-[#1F2937] font-medium">{fmtTRY(p.list_price)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </div>
  );
}

// ---------- Quotes view ----------
function QuotesView() {
  const [quotes, setQuotes] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    adminApi.get("/admin/quotes").then((r) => setQuotes(r.data)).finally(() => setLoading(false));
  }, []);

  return (
    <div>
      <PageHeader
        title="Teklif Talepleri"
        subtitle="Sistemden çıkartılmış müşteri teklifleri"
      />
      <div className="p-8">
        <Card className="border-[#E2E8F0] overflow-hidden">
          <div className="overflow-x-auto scroll-soft">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-[#F8FAFC]">
                  <Th>Tarih</Th>
                  <Th>Müşteri</Th>
                  <Th>Firma</Th>
                  <Th>Telefon</Th>
                  <Th className="text-right">Kalem</Th>
                  <Th className="text-right">Toplam (Nakit)</Th>
                  <Th></Th>
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  <tr><td colSpan={7} className="p-6 text-center text-[#4B5563]">Yükleniyor…</td></tr>
                ) : quotes.length === 0 ? (
                  <tr><td colSpan={7} className="p-12 text-center text-[#4B5563]">Henüz teklif yok.</td></tr>
                ) : quotes.map((q) => (
                  <tr key={q.id} className="border-b border-[#F1F5F9] hover:bg-[#F8FAFC]">
                    <td className="px-4 py-3 text-[#4B5563] text-xs whitespace-nowrap">{fmtDate(q.created_at)}</td>
                    <td className="px-4 py-3 text-[#1F2937]">{q.customer.name}</td>
                    <td className="px-4 py-3 text-[#1F2937]">{q.customer.company}</td>
                    <td className="px-4 py-3 text-[#4B5563] font-mono text-xs">{q.customer.phone}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{q.item_count}</td>
                    <td className="px-4 py-3 text-right tabular-nums font-medium text-[#F97316]">{fmtTRY(q.totals?.cash || 0)}</td>
                    <td className="px-4 py-3 text-right">
                      <button
                        onClick={() => setSelected(q)}
                        className="p-1.5 hover:bg-[#F1F5F9] rounded transition-colors"
                        title="Görüntüle"
                      >
                        <Eye className="w-4 h-4 text-[#1E3A5F]" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>

      <QuoteDetailDialog quote={selected} onClose={() => setSelected(null)} />
    </div>
  );
}

function QuoteDetailDialog({ quote, onClose }) {
  if (!quote) return null;
  return (
    <Dialog open={!!quote} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="bg-white max-w-4xl max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="text-[#1E3A5F]">
            Teklif {quote.id.slice(0, 8).toUpperCase()}
          </DialogTitle>
          <DialogDescription className="text-[#4B5563] text-xs">
            {fmtDate(quote.created_at)} — {quote.customer.name} / {quote.customer.company} / {quote.customer.phone}
          </DialogDescription>
        </DialogHeader>
        <div className="overflow-x-auto scroll-soft">
          <table className="w-full text-xs">
            <thead>
              <tr className="bg-[#F8FAFC]">
                <Th>Aranan</Th>
                <Th>Eşleşen</Th>
                <Th>Marka</Th>
                <Th className="text-right">Mik.</Th>
                <Th className="text-right">Liste</Th>
                <Th className="text-right">Nakit</Th>
                <Th className="text-right">Kart</Th>
              </tr>
            </thead>
            <tbody>
              {quote.items.map((it, i) => (
                <tr key={i} className="border-b border-[#F1F5F9]">
                  <td className="px-3 py-2 text-[#4B5563]">{it.searched}</td>
                  <td className="px-3 py-2 text-[#1F2937]">{it.product_name}</td>
                  <td className="px-3 py-2">{it.brand_name || "—"}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{it.qty}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{fmtTRY(it.line_list)}</td>
                  <td className="px-3 py-2 text-right tabular-nums font-medium text-[#F97316]">{fmtTRY(it.line_cash)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{fmtTRY(it.line_card)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="bg-[#1E3A5F] text-white">
                <td colSpan={4} className="px-3 py-2 text-right uppercase tracking-wide text-[10px]">Toplam</td>
                <td className="px-3 py-2 text-right tabular-nums">{fmtTRY(quote.totals.list)}</td>
                <td className="px-3 py-2 text-right tabular-nums font-bold">{fmtTRY(quote.totals.cash)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{fmtTRY(quote.totals.card)}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      </DialogContent>
    </Dialog>
  );
}

const Th = ({ children, className = "" }) => (
  <th className={`px-4 py-3 text-[10px] uppercase tracking-[0.1em] font-semibold border-b border-[#E2E8F0] text-left text-[#4B5563] ${className}`}>
    {children}
  </th>
);
