import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { toast } from "sonner";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription,
} from "@/components/ui/dialog";
import {
  api, API, getCustomer, clearCustomer, fmtTRY,
} from "@/lib/api";
import { WORKSPACE, MANUAL_MATCH } from "@/constants/testIds";
import {
  Calculator, FileSpreadsheet, FileText, Download, RotateCcw, LogOut,
  PackageSearch, CircleCheck, CircleAlert, Sparkles, Upload, Search, Wand2,
} from "lucide-react";

const SAMPLE = `50 metre pprc boru 25
100 metre boru 32
20 adet küresel vana 3/4
15 adet panel radyatör 60x100
10 adet premix kombi 24 kw`;

export default function Workspace() {
  const nav = useNavigate();
  const customer = getCustomer();
  const [tab, setTab] = useState("text");
  const [text, setText] = useState("");
  const [file, setFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [quote, setQuote] = useState(null);
  const [brands, setBrands] = useState([]);
  const [matchIdx, setMatchIdx] = useState(null); // index of unmatched row to fix

  useEffect(() => {
    if (!customer) return;
    api.get("/brands").then((r) => setBrands(r.data)).catch(() => {});
  }, [customer]);

  if (!customer) return null;

  const logout = () => {
    clearCustomer();
    nav("/");
  };

  const reset = () => {
    setQuote(null);
    setText("");
    setFile(null);
  };

  const calculate = async () => {
    const lines = text.split("\n").map((l) => l.trim()).filter(Boolean);
    if (lines.length === 0) {
      toast.error("Lütfen en az bir ürün satırı girin.");
      return;
    }
    setLoading(true);
    try {
      const res = await api.post("/quotes", { customer_id: customer.id, lines });
      setQuote(res.data);
      toast.success(`${res.data.items.length} kalem fiyatlandırıldı.`);
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Hesaplama hatası.");
    } finally {
      setLoading(false);
    }
  };

  const uploadExcel = async () => {
    if (!file) {
      toast.error("Lütfen bir Excel dosyası seçin.");
      return;
    }
    setLoading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("customer_id", customer.id);
      const res = await api.post("/quotes/excel", fd, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setQuote(res.data);
      toast.success(`${res.data.items.length} kalem fiyatlandırıldı.`);
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Excel okunamadı.");
    } finally {
      setLoading(false);
    }
  };

  const downloadPdf = () => {
    if (!quote) return;
    window.open(`${API}/quotes/${quote.id}/pdf`, "_blank");
  };
  const downloadExcel = () => {
    if (!quote) return;
    window.open(`${API}/quotes/${quote.id}/excel`, "_blank");
  };

  return (
    <div className="min-h-screen bg-[#F8FAFC]">
      {/* Header */}
      <header className="sticky top-0 z-30 bg-white border-b border-[#E2E8F0]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 bg-[#1E3A5F] flex items-center justify-center text-white font-bold rounded-sm">
              P
            </div>
            <div>
              <div className="font-bold text-sm text-[#1E3A5F] leading-tight tracking-tight">
                PRAMID
              </div>
              <div className="text-[10px] uppercase tracking-[0.18em] text-[#4B5563]">
                Fiyat Çalışma Alanı
              </div>
            </div>
          </div>
          <div className="flex items-center gap-5">
            <div className="hidden md:block text-right">
              <div className="text-sm font-medium text-[#1F2937] leading-tight">
                {customer.name}
              </div>
              <div className="text-xs text-[#4B5563]">{customer.company}</div>
            </div>
            <Button
              data-testid={WORKSPACE.logoutBtn}
              variant="ghost"
              size="sm"
              onClick={logout}
              className="text-[#4B5563] hover:text-[#1E3A5F] hover:bg-[#F1F5F9]"
            >
              <LogOut className="w-4 h-4 mr-1.5" /> Çıkış
            </Button>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Supported brands strip — no discount info */}
        <div className="mb-6 flex flex-wrap items-center gap-2">
          <span className="text-[11px] uppercase tracking-[0.15em] text-[#4B5563] mr-2">
            Desteklenen Markalar:
          </span>
          {brands.map((b) => (
            <Badge
              key={b.id}
              variant="outline"
              className="bg-white border-[#E2E8F0] text-[#1F2937] font-medium py-1 px-3 rounded-md"
            >
              {b.name}
            </Badge>
          ))}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
          {/* Input panel */}
          <div className="lg:col-span-2 space-y-4">
            <Card className="border-[#E2E8F0] shadow-sm rounded-lg overflow-hidden">
              <div className="px-5 pt-5 pb-3 border-b border-[#F1F5F9]">
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="text-base font-semibold text-[#1E3A5F]">
                      Ürün Listesi
                    </h3>
                    <p className="text-xs text-[#4B5563] mt-0.5">
                      Metin yapıştırın veya Excel yükleyin
                    </p>
                  </div>
                  <PackageSearch className="w-5 h-5 text-[#F97316]" />
                </div>
              </div>
              <div className="p-5">
                <Tabs value={tab} onValueChange={setTab}>
                  <TabsList className="grid grid-cols-2 bg-[#F1F5F9] mb-4">
                    <TabsTrigger
                      data-testid={WORKSPACE.textTab}
                      value="text"
                      className="data-[state=active]:bg-white data-[state=active]:text-[#1E3A5F] data-[state=active]:shadow-sm"
                    >
                      <FileText className="w-4 h-4 mr-2" /> Metin ile Giriş
                    </TabsTrigger>
                    <TabsTrigger
                      data-testid={WORKSPACE.excelTab}
                      value="excel"
                      className="data-[state=active]:bg-white data-[state=active]:text-[#1E3A5F] data-[state=active]:shadow-sm"
                    >
                      <FileSpreadsheet className="w-4 h-4 mr-2" /> Excel Yükle
                    </TabsTrigger>
                  </TabsList>
                  <TabsContent value="text" className="space-y-3 mt-0">
                    <Textarea
                      data-testid={WORKSPACE.textarea}
                      value={text}
                      onChange={(e) => setText(e.target.value)}
                      rows={14}
                      placeholder={`Her satıra bir ürün yazın, örnek:\n${SAMPLE}`}
                      className="font-mono text-sm border-[#E2E8F0] focus-visible:ring-[#F97316] focus-visible:ring-offset-0 resize-none"
                    />
                    <div className="flex items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => setText(SAMPLE)}
                        className="text-xs text-[#4B5563] hover:text-[#F97316] transition-colors flex items-center gap-1"
                      >
                        <Sparkles className="w-3 h-3" /> Örnek doldur
                      </button>
                      <span className="text-xs text-[#4B5563]">
                        {text.split("\n").filter((l) => l.trim()).length} satır
                      </span>
                    </div>
                    <Button
                      data-testid={WORKSPACE.calculateBtn}
                      onClick={calculate}
                      disabled={loading}
                      className="w-full h-11 bg-[#F97316] hover:bg-[#EA580C] text-white font-medium uppercase tracking-wide text-xs"
                    >
                      <Calculator className="w-4 h-4 mr-2" />
                      {loading ? "Hesaplanıyor…" : "Fiyatlandır"}
                    </Button>
                  </TabsContent>
                  <TabsContent value="excel" className="space-y-3 mt-0">
                    <label className="block border-2 border-dashed border-[#E2E8F0] rounded-md p-8 text-center hover:border-[#F97316] hover:bg-[#FFF7ED]/30 transition-colors cursor-pointer">
                      <input
                        data-testid={WORKSPACE.excelInput}
                        type="file"
                        accept=".xlsx,.xls"
                        onChange={(e) => setFile(e.target.files?.[0])}
                        className="hidden"
                      />
                      <Upload className="w-8 h-8 mx-auto mb-2 text-[#1E3A5F]" />
                      <div className="text-sm font-medium text-[#1F2937]">
                        {file ? file.name : "Excel dosyası seçin"}
                      </div>
                      <div className="text-xs text-[#4B5563] mt-1">
                        .xlsx veya .xls
                      </div>
                    </label>
                    <Button
                      data-testid={WORKSPACE.excelUploadBtn}
                      onClick={uploadExcel}
                      disabled={loading || !file}
                      className="w-full h-11 bg-[#F97316] hover:bg-[#EA580C] text-white font-medium uppercase tracking-wide text-xs"
                    >
                      <Calculator className="w-4 h-4 mr-2" />
                      {loading ? "Yükleniyor…" : "Fiyatlandır"}
                    </Button>
                    <p className="text-xs text-[#4B5563] leading-relaxed">
                      Excel&apos;in her satırını ürün olarak okuruz. Miktar, ürün adı ile
                      aynı satırda olabilir. Örn: 10 ECA Proteus 24.
                    </p>
                  </TabsContent>
                </Tabs>
              </div>
            </Card>

            {quote && (
              <Card className="border-[#E2E8F0] shadow-sm rounded-lg p-5 sticky top-20">
                <div className="text-[11px] uppercase tracking-[0.15em] text-[#4B5563] mb-3">
                  Dışa Aktarma
                </div>
                <div data-testid={WORKSPACE.totalsList} className="mb-4 space-y-2">
                  <div className="flex items-baseline justify-between" data-testid={WORKSPACE.totalsCash}>
                    <span className="text-xs uppercase tracking-wide text-[#4B5563]">Nakit Toplam</span>
                    <span className="text-2xl font-bold text-[#F97316] tabular-nums">
                      {fmtTRY(quote.totals.cash)}
                    </span>
                  </div>
                  <div className="flex items-baseline justify-between" data-testid={WORKSPACE.totalsCard}>
                    <span className="text-xs uppercase tracking-wide text-[#4B5563]">Kart Toplam</span>
                    <span className="text-sm font-semibold text-[#1F2937] tabular-nums">
                      {fmtTRY(quote.totals.card)}
                    </span>
                  </div>
                </div>
                <Separator className="my-4 bg-[#E2E8F0]" />
                <div className="grid grid-cols-2 gap-2">
                  <Button
                    data-testid={WORKSPACE.exportPdfBtn}
                    onClick={downloadPdf}
                    className="bg-[#1E3A5F] hover:bg-[#172B4D] text-white text-xs uppercase tracking-wide h-10"
                  >
                    <Download className="w-3.5 h-3.5 mr-1.5" /> PDF
                  </Button>
                  <Button
                    data-testid={WORKSPACE.exportExcelBtn}
                    onClick={downloadExcel}
                    variant="outline"
                    className="border-[#E2E8F0] text-[#1E3A5F] hover:bg-[#F1F5F9] text-xs uppercase tracking-wide h-10"
                  >
                    <Download className="w-3.5 h-3.5 mr-1.5" /> Excel
                  </Button>
                </div>
                <Button
                  data-testid={WORKSPACE.newQueryBtn}
                  variant="ghost"
                  onClick={reset}
                  className="w-full mt-3 text-[#4B5563] hover:text-[#1E3A5F] hover:bg-[#F1F5F9] text-xs"
                >
                  <RotateCcw className="w-3.5 h-3.5 mr-1.5" /> Yeni Sorgu
                </Button>
              </Card>
            )}
          </div>

          {/* Results */}
          <div className="lg:col-span-3 space-y-4">
            {/* Summary cards */}
            {quote && (
              <div
                data-testid="workspace-summary-cards"
                className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3"
              >
                <SummaryCard
                  label="Toplam Kalem"
                  value={quote.summary?.total_items ?? quote.items.length}
                />
                <SummaryCard
                  label="Eşleşen"
                  value={quote.summary?.matched_items ?? quote.items.filter(i => i.matched).length}
                  accent="green"
                />
                <SummaryCard
                  label="Eşleşmeyen"
                  value={quote.summary?.unmatched_items ?? quote.items.filter(i => !i.matched).length}
                  accent={(quote.summary?.unmatched_items ?? 0) > 0 ? "red" : "muted"}
                />
                <SummaryCard
                  label="Liste Toplamı"
                  value={fmtTRY(quote.totals.list)}
                  small
                />
                <SummaryCard
                  label="Nakit Toplamı"
                  value={fmtTRY(quote.totals.cash)}
                  accent="orange"
                  small
                />
                <SummaryCard
                  label="Kart Toplamı"
                  value={fmtTRY(quote.totals.card)}
                  small
                />
              </div>
            )}

            <Card className="border-[#E2E8F0] shadow-sm rounded-lg overflow-hidden">
              <div className="px-5 pt-5 pb-3 border-b border-[#F1F5F9] flex items-center justify-between">
                <div>
                  <h3 className="text-base font-semibold text-[#1E3A5F]">
                    Fiyat Sonuçları
                  </h3>
                  <p className="text-xs text-[#4B5563] mt-0.5">
                    {quote ? `${quote.items.length} kalem` : "Sonuçlar burada görünecek"}
                  </p>
                </div>
                {quote && (
                  <Badge className="bg-[#1E3A5F] text-white hover:bg-[#1E3A5F] rounded-sm font-mono">
                    {quote.id.slice(0, 8).toUpperCase()}
                  </Badge>
                )}
              </div>

              {!quote && (
                <div className="p-12 text-center">
                  <div className="w-16 h-16 mx-auto bg-[#F1F5F9] rounded-md flex items-center justify-center mb-4">
                    <Calculator className="w-7 h-7 text-[#1E3A5F]" />
                  </div>
                  <h4 className="text-base font-semibold text-[#1E3A5F] mb-1">
                    Fiyatlandırma için ürün listesi gerekli
                  </h4>
                  <p className="text-sm text-[#4B5563] max-w-sm mx-auto leading-relaxed">
                    Sol panelden ürünlerinizi yapıştırın veya Excel yükleyin.
                    Sistem otomatik olarak markaları ve fiyatları bulup hesaplayacaktır.
                  </p>
                </div>
              )}

              {quote && (
                <div className="overflow-x-auto scroll-soft">
                  <table
                    data-testid={WORKSPACE.resultsTable}
                    className="min-w-[920px] w-full text-sm tabular-nums"
                  >
                    <thead>
                      <tr className="bg-[#F8FAFC] text-[#4B5563]">
                        <Th className="w-10">#</Th>
                        <Th className="w-[24%]">Aranan Ürün</Th>
                        <Th className="w-[26%]">Eşleşen Ürün</Th>
                        <Th className="w-[10%]">Marka</Th>
                        <Th className="w-[8%]">Kod</Th>
                        <Th className="text-right w-[6%]">Mik.</Th>
                        <Th className="text-right w-[8%]">İsk.</Th>
                        <Th className="text-right w-[9%]">Nakit</Th>
                        <Th className="text-right w-[9%]">Kart</Th>
                      </tr>
                    </thead>
                    <tbody>
                      {quote.items.map((it, i) => (
                        <tr
                          key={i}
                          className={`border-b border-[#F1F5F9] hover:bg-[#F8FAFC] transition-colors align-top ${!it.matched ? "bg-red-50/30" : ""}`}
                        >
                          <td className="px-3 py-3 text-[#9CA3AF] text-xs font-mono">
                            {String(i + 1).padStart(2, "0")}
                          </td>
                          <td className="px-3 py-3 text-[#1F2937] break-words">
                            {it.searched}
                          </td>
                          <td className="px-3 py-3 break-words">
                            {it.matched ? (
                              <div className="font-medium text-[#1F2937] leading-snug">
                                {it.product_name}
                                {it.match_via === "llm" && (
                                  <span className="ml-1.5 inline-block text-[9px] uppercase tracking-wide text-[#1E3A5F] font-semibold bg-[#E0E7FF] px-1.5 py-0.5 rounded">
                                    AI
                                  </span>
                                )}
                              </div>
                            ) : (
                              <div className="flex items-center justify-between gap-2">
                                <div className="flex items-center gap-1.5 text-[#DC2626]">
                                  <CircleAlert className="w-3.5 h-3.5 shrink-0" />
                                  <span className="text-sm font-medium">Eşleşme bulunamadı</span>
                                </div>
                                <button
                                  data-testid={`${MANUAL_MATCH.openBtn}-${i}`}
                                  onClick={() => setMatchIdx(i)}
                                  className="text-[10px] uppercase tracking-wide font-semibold text-[#1E3A5F] hover:text-[#F97316] flex items-center gap-1 border border-[#E2E8F0] px-2 py-1 rounded hover:border-[#F97316] transition-colors shrink-0"
                                >
                                  <Wand2 className="w-3 h-3" /> Manuel
                                </button>
                              </div>
                            )}
                          </td>
                          <td className="px-3 py-3 text-[#4B5563]">
                            {it.matched ? (
                              <span className="inline-flex items-center gap-1.5">
                                <span className="w-1.5 h-1.5 bg-[#F97316] rounded-full shrink-0"></span>
                                {it.brand_name}
                              </span>
                            ) : (
                              <span className="text-[#9CA3AF]">—</span>
                            )}
                          </td>
                          <td className="px-3 py-3 text-[#4B5563] font-mono text-xs">
                            {it.product_code || <span className="text-[#9CA3AF]">—</span>}
                          </td>
                          <td className="px-3 py-3 text-right text-[#1F2937]">
                            {it.qty}
                          </td>
                          <td className="px-3 py-3 text-right text-[#4B5563] text-xs whitespace-nowrap">
                            {it.matched ? `%${it.cash_discount.toFixed(0)}/${it.card_discount.toFixed(0)}` : "—"}
                          </td>
                          <td className="px-3 py-3 text-right font-medium text-[#F97316] whitespace-nowrap">
                            {it.matched ? fmtTRY(it.line_cash) : <span className="text-[#9CA3AF]">—</span>}
                          </td>
                          <td className="px-3 py-3 text-right text-[#1F2937] whitespace-nowrap">
                            {it.matched ? fmtTRY(it.line_card) : <span className="text-[#9CA3AF]">—</span>}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            {quote && (
              <div className="text-xs text-[#4B5563] flex items-center gap-2">
                <CircleCheck className="w-3.5 h-3.5 text-[#10B981]" />
                Fiyatlar KDV hariçtir. Eşleşmeyen satırlar toplamlara dahil edilmez.
              </div>
            )}
          </div>
        </div>
      </main>

      <ManualMatchDialog
        key={`mm-${quote?.id}-${matchIdx}`}
        open={matchIdx !== null && !!quote}
        quote={quote}
        itemIdx={matchIdx}
        onClose={() => setMatchIdx(null)}
        onMatched={(updated) => { setQuote(updated); setMatchIdx(null); }}
      />
    </div>
  );
}

const Th = ({ children, className = "" }) => (
  <th className={`px-3 py-3 text-[10px] uppercase tracking-[0.1em] font-semibold border-b border-[#E2E8F0] text-left ${className}`}>
    {children}
  </th>
);

function SummaryCard({ label, value, accent = "default", small = false }) {
  const accentClasses = {
    default: "text-[#1F2937]",
    green: "text-[#059669]",
    red: "text-[#DC2626]",
    orange: "text-[#F97316]",
    muted: "text-[#9CA3AF]",
  };
  return (
    <div className="bg-white border border-[#E2E8F0] rounded-md px-3 py-2.5 shadow-sm">
      <div className="text-[10px] uppercase tracking-[0.1em] text-[#4B5563] font-medium mb-1 leading-tight">
        {label}
      </div>
      <div
        className={`font-bold tabular-nums leading-tight ${accentClasses[accent]} ${
          small ? "text-sm" : "text-2xl"
        }`}
      >
        {value}
      </div>
    </div>
  );
}

function TotalRow({ label, value, accent = false, testId }) {
  return (
    <div className="flex items-center justify-between" data-testid={testId}>
      <span className="text-xs uppercase tracking-wide text-[#4B5563]">{label}</span>
      <span className={`tabular-nums ${accent ? "text-xl font-bold text-[#F97316]" : "text-base font-semibold text-[#1F2937]"}`}>
        {fmtTRY(value)}
      </span>
    </div>
  );
}

function ManualMatchDialog({ open, quote, itemIdx, onClose, onMatched }) {
  const [q, setQ] = useState("");
  const [results, setResults] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);

  const item = quote && typeof itemIdx === "number" ? quote.items[itemIdx] : null;

  useEffect(() => {
    if (!open || !item) return;
    const initial = (item.searched || "").replace(/^\d+(?:[.,]\d+)?\s*(adet|metre|m|kg|takım|takim|paket|kutu)?\s*/i, "").trim();
    setQ(initial);
    setSelectedId(null);
    runSearch(initial);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const runSearch = async (query) => {
    setLoading(true);
    try {
      const res = await api.get("/products/search", { params: { q: query, limit: 25 } });
      setResults(res.data);
    } catch {
      setResults([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!open) return;
    const t = setTimeout(() => runSearch(q), 250);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q, open]);

  const confirm = async () => {
    if (!selectedId) return toast.error("Bir ürün seçin.");
    setSaving(true);
    try {
      const res = await api.post(`/quotes/${quote.id}/items/${itemIdx}/match`, {
        product_id: selectedId,
      });
      toast.success("Satır manuel olarak eşleştirildi.");
      onMatched(res.data);
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Eşleştirme başarısız.");
    } finally {
      setSaving(false);
    }
  };

  if (!open || !item) return null;

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="bg-white max-w-2xl">
        <DialogHeader>
          <DialogTitle className="text-[#1E3A5F] flex items-center gap-2">
            <Wand2 className="w-4 h-4 text-[#F97316]" />
            Manuel Ürün Eşleştirme
          </DialogTitle>
          <DialogDescription className="text-[#4B5563] text-xs">
            <span className="text-[#1F2937] font-medium">Aranan:</span> {item.searched}
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="relative">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-[#9CA3AF]" />
            <Input
              data-testid={MANUAL_MATCH.searchInput}
              autoFocus
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Ürün adı veya kod ile arayın…"
              className="pl-9 border-[#E2E8F0]"
            />
          </div>
          <div
            data-testid={MANUAL_MATCH.resultsList}
            className="border border-[#E2E8F0] rounded-md max-h-80 overflow-y-auto scroll-soft divide-y divide-[#F1F5F9]"
          >
            {loading ? (
              <div className="p-6 text-center text-sm text-[#4B5563]">Aranıyor…</div>
            ) : results.length === 0 ? (
              <div className="p-6 text-center text-sm text-[#9CA3AF]">Sonuç yok.</div>
            ) : (
              results.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  data-testid={`manual-match-result-${p.id}`}
                  onClick={() => setSelectedId(p.id)}
                  className={`w-full text-left px-3 py-2.5 flex items-center gap-3 transition-colors ${
                    selectedId === p.id
                      ? "bg-[#FFF7ED] border-l-4 border-l-[#F97316]"
                      : "hover:bg-[#F8FAFC] border-l-4 border-l-transparent"
                  }`}
                >
                  <div className="flex-1 min-w-0">
                    <div className="text-sm font-medium text-[#1F2937] truncate">
                      {p.name}
                    </div>
                    <div className="text-[11px] text-[#4B5563] flex items-center gap-2 mt-0.5">
                      <span className="inline-flex items-center gap-1">
                        <span className="w-1.5 h-1.5 bg-[#F97316] rounded-full" />
                        {p.brand_name}
                      </span>
                      {p.code && (
                        <span className="font-mono text-[10px]">· {p.code}</span>
                      )}
                    </div>
                  </div>
                  <div className="text-sm tabular-nums text-[#1F2937] font-medium whitespace-nowrap">
                    {fmtTRY(p.list_price)}
                  </div>
                </button>
              ))
            )}
          </div>
          <div className="flex items-center justify-between gap-3 pt-1">
            <p className="text-[11px] text-[#9CA3AF]">
              Mevcut miktar ({item.qty}) korunur ve seçtiğiniz ürünle yeniden hesaplanır.
            </p>
            <div className="flex gap-2">
              <Button variant="outline" onClick={onClose}>İptal</Button>
              <Button
                data-testid={MANUAL_MATCH.confirmBtn}
                onClick={confirm}
                disabled={!selectedId || saving}
                className="bg-[#F97316] hover:bg-[#EA580C] text-white"
              >
                {saving ? "Kaydediliyor…" : "Eşleştir"}
              </Button>
            </div>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

