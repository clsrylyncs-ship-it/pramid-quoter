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
  api, API, getCustomer, clearCustomer, fmtTRY,
} from "@/lib/api";
import { WORKSPACE } from "@/constants/testIds";
import {
  Calculator, FileSpreadsheet, FileText, Download, RotateCcw, LogOut,
  PackageSearch, CircleCheck, CircleAlert, Sparkles, Upload,
} from "lucide-react";

const SAMPLE = `10 Adet ECA Proteus Premix 24
50 Metre Kalde PPRC Boru 25 mm
20 Adet Küresel Vana 3/4
15 Adet Panel Radyatör 60x100`;

export default function Workspace() {
  const nav = useNavigate();
  const customer = getCustomer();
  const [tab, setTab] = useState("text");
  const [text, setText] = useState("");
  const [file, setFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [quote, setQuote] = useState(null);
  const [brands, setBrands] = useState([]);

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
        {/* Brand strip */}
        <div className="mb-8 flex flex-wrap items-center gap-2">
          <span className="text-[11px] uppercase tracking-[0.15em] text-[#4B5563] mr-3">
            Aktif Markalar:
          </span>
          {brands.map((b) => (
            <Badge
              key={b.id}
              variant="outline"
              className="bg-white border-[#E2E8F0] text-[#1F2937] font-normal py-1 px-3 rounded-md"
            >
              {b.name}
              <span className="ml-2 text-[#4B5563] text-[10px]">
                Nakit %{b.cash_discount} · Kart %{b.card_discount}
              </span>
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
                <div className="text-[11px] uppercase tracking-[0.15em] text-[#4B5563] mb-4">
                  Genel Toplam
                </div>
                <div className="space-y-3" data-testid={WORKSPACE.totalsList}>
                  <TotalRow label="Liste Fiyatı" value={quote.totals.list} />
                  <TotalRow
                    label="Nakit Toplam"
                    value={quote.totals.cash}
                    accent
                    testId={WORKSPACE.totalsCash}
                  />
                  <TotalRow label="Kart Toplam" value={quote.totals.card} testId={WORKSPACE.totalsCard} />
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
          <div className="lg:col-span-3">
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
                  <Badge className="bg-[#1E3A5F] text-white hover:bg-[#1E3A5F] rounded-sm">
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
                    className="w-full text-sm tabular-nums"
                  >
                    <thead>
                      <tr className="bg-[#F8FAFC] text-[#4B5563]">
                        <Th className="w-10">#</Th>
                        <Th>Aranan</Th>
                        <Th>Eşleşen / Marka</Th>
                        <Th className="text-right">Mik.</Th>
                        <Th className="text-right">Liste</Th>
                        <Th className="text-right">İsk.</Th>
                        <Th className="text-right">Nakit</Th>
                        <Th className="text-right">Kart</Th>
                      </tr>
                    </thead>
                    <tbody>
                      {quote.items.map((it, i) => (
                        <tr
                          key={i}
                          className="border-b border-[#F1F5F9] hover:bg-[#F8FAFC] transition-colors"
                        >
                          <td className="px-3 py-3 text-[#9CA3AF] text-xs font-mono">
                            {String(i + 1).padStart(2, "0")}
                          </td>
                          <td className="px-3 py-3 text-[#1F2937] max-w-[180px]">
                            <div className="truncate" title={it.searched}>
                              {it.searched}
                            </div>
                          </td>
                          <td className="px-3 py-3">
                            {it.matched ? (
                              <div>
                                <div className="font-medium text-[#1F2937] leading-tight">
                                  {it.product_name}
                                </div>
                                <div className="text-[11px] text-[#4B5563] mt-0.5 flex items-center gap-1.5">
                                  <span className="inline-block w-1.5 h-1.5 bg-[#F97316] rounded-full"></span>
                                  {it.brand_name}
                                  {it.match_via === "llm" && (
                                    <span className="ml-1 text-[10px] uppercase tracking-wide text-[#1E3A5F] font-medium">
                                      AI
                                    </span>
                                  )}
                                </div>
                              </div>
                            ) : (
                              <div className="flex items-center gap-1.5 text-[#EF4444]">
                                <CircleAlert className="w-3.5 h-3.5" />
                                <span className="text-sm">Eşleşme yok</span>
                              </div>
                            )}
                          </td>
                          <td className="px-3 py-3 text-right text-[#1F2937]">
                            {it.qty}
                          </td>
                          <td className="px-3 py-3 text-right text-[#4B5563]">
                            {fmtTRY(it.line_list)}
                          </td>
                          <td className="px-3 py-3 text-right text-[#4B5563] text-xs">
                            {it.matched ? `%${it.cash_discount.toFixed(0)}/${it.card_discount.toFixed(0)}` : "—"}
                          </td>
                          <td className="px-3 py-3 text-right font-medium text-[#F97316]">
                            {fmtTRY(it.line_cash)}
                          </td>
                          <td className="px-3 py-3 text-right text-[#1F2937]">
                            {fmtTRY(it.line_card)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            {quote && (
              <div className="mt-3 text-xs text-[#4B5563] flex items-center gap-2">
                <CircleCheck className="w-3.5 h-3.5 text-[#10B981]" />
                Fiyatlar KDV hariçtir. Stok durumuna göre değişiklik gösterebilir.
              </div>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}

const Th = ({ children, className = "" }) => (
  <th className={`px-3 py-3 text-[10px] uppercase tracking-[0.1em] font-semibold border-b border-[#E2E8F0] text-left ${className}`}>
    {children}
  </th>
);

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
