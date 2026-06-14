import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { toast } from "sonner";
import { api, setCustomer } from "@/lib/api";
import { CUSTOMER } from "@/constants/testIds";
import { Building2, Phone, User, ArrowRight, Wrench, ShieldCheck, Zap } from "lucide-react";

export default function CustomerEntry() {
  const nav = useNavigate();
  const [form, setForm] = useState({ name: "", company: "", phone: "" });
  const [loading, setLoading] = useState(false);

  const onChange = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    if (!form.name.trim() || !form.company.trim() || !form.phone.trim()) {
      toast.error("Tüm alanların doldurulması gerekir.");
      return;
    }
    setLoading(true);
    try {
      const res = await api.post("/customers", form);
      setCustomer(res.data);
      toast.success(`Hoş geldiniz, ${form.name.split(" ")[0]}.`);
      nav("/workspace");
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Bir hata oluştu.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col lg:flex-row">
      {/* Left: hero / brand panel */}
      <div className="lg:w-1/2 relative overflow-hidden bg-[#1E3A5F] text-white flex flex-col justify-between">
        <div
          className="absolute inset-0 opacity-25"
          style={{
            backgroundImage:
              "url('https://images.unsplash.com/photo-1771530789155-b1f03fbf82b5?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NjA1OTV8MHwxfHNlYXJjaHwxfHxpbmR1c3RyaWFsJTIwd2FyZWhvdXNlJTIwaW50ZXJpb3J8ZW58MHx8fHwxNzgxNDUyOTMzfDA&ixlib=rb-4.1.0&q=85')",
            backgroundSize: "cover",
            backgroundPosition: "center",
          }}
        />
        <div className="absolute inset-0 bg-gradient-to-br from-[#1E3A5F]/95 via-[#1E3A5F]/85 to-[#172B4D]/95" />

        <div className="relative px-8 lg:px-16 pt-10">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 bg-[#F97316] flex items-center justify-center font-bold text-white text-lg rounded-sm">
              P
            </div>
            <div>
              <div className="font-bold text-lg leading-tight tracking-tight">PRAMID</div>
              <div className="text-[10px] uppercase tracking-[0.2em] text-white/70">İnşaat & Tesisat</div>
            </div>
          </div>
        </div>

        <div className="relative px-8 lg:px-16 py-12 lg:py-20">
          <div className="text-[11px] uppercase tracking-[0.2em] text-[#F97316] font-medium mb-4">
            B2B Toplu Fiyatlandırma Portalı
          </div>
          <h1 className="text-4xl lg:text-5xl font-bold tracking-tight leading-[1.05] mb-6">
            30-50 kalem ürünü <br />
            <span className="text-[#F97316]">birkaç dakikada</span> <br />
            fiyatlandırın.
          </h1>
          <p className="text-white/75 text-base lg:text-lg max-w-md leading-relaxed mb-10">
            Satış temsilcisini aramadan, WhatsApp&apos;a yazmadan. Ürün listenizi yapıştırın ya da
            Excel yükleyin — sistem ECA, Kalde, Pipelife ve Beyco başta tüm markalarda fiyatlandırsın.
          </p>

          <div className="grid grid-cols-3 gap-6 max-w-md">
            <Feature icon={<Wrench className="w-5 h-5" />} label="Akıllı eşleşme" />
            <Feature icon={<Zap className="w-5 h-5" />} label="Anlık hesap" />
            <Feature icon={<ShieldCheck className="w-5 h-5" />} label="PDF / Excel" />
          </div>
        </div>

        <div className="relative px-8 lg:px-16 pb-8 text-[11px] uppercase tracking-[0.18em] text-white/40 flex items-center justify-between">
          <span>PRAMID © 2026</span>
          <button
            data-testid={CUSTOMER.adminLink}
            onClick={() => nav("/admin/login")}
            className="hover:text-white transition-colors"
          >
            Yönetici Girişi →
          </button>
        </div>
      </div>

      {/* Right: form */}
      <div className="lg:w-1/2 flex items-center justify-center px-6 py-12 lg:px-16 bg-[#F8FAFC] pramid-grid-bg">
        <div className="w-full max-w-md">
          <div className="text-[11px] uppercase tracking-[0.2em] font-medium text-[#4B5563] mb-3">
            Müşteri Girişi
          </div>
          <h2 className="text-3xl lg:text-4xl font-bold tracking-tight text-[#1E3A5F] mb-2">
            Fiyat sorgulamaya başlayın
          </h2>
          <p className="text-[#4B5563] text-sm mb-8 leading-relaxed">
            Üye olmanıza gerek yok. Aşağıdaki bilgileri girip teklif hazırlama ekranına geçebilirsiniz.
          </p>

          <form onSubmit={submit} className="space-y-5">
            <div className="space-y-2">
              <Label className="text-[11px] uppercase tracking-[0.1em] font-medium text-[#4B5563]">
                <User className="inline w-3.5 h-3.5 mr-1 -mt-0.5" /> Ad Soyad
              </Label>
              <Input
                data-testid={CUSTOMER.nameInput}
                value={form.name}
                onChange={onChange("name")}
                placeholder="Mehmet Yılmaz"
                className="h-11 border-[#E2E8F0] focus-visible:ring-[#F97316] focus-visible:ring-offset-0"
              />
            </div>
            <div className="space-y-2">
              <Label className="text-[11px] uppercase tracking-[0.1em] font-medium text-[#4B5563]">
                <Building2 className="inline w-3.5 h-3.5 mr-1 -mt-0.5" /> Firma Adı
              </Label>
              <Input
                data-testid={CUSTOMER.companyInput}
                value={form.company}
                onChange={onChange("company")}
                placeholder="Yılmaz Mühendislik Ltd."
                className="h-11 border-[#E2E8F0] focus-visible:ring-[#F97316] focus-visible:ring-offset-0"
              />
            </div>
            <div className="space-y-2">
              <Label className="text-[11px] uppercase tracking-[0.1em] font-medium text-[#4B5563]">
                <Phone className="inline w-3.5 h-3.5 mr-1 -mt-0.5" /> Telefon Numarası
              </Label>
              <Input
                data-testid={CUSTOMER.phoneInput}
                value={form.phone}
                onChange={onChange("phone")}
                placeholder="0 (5__) ___ __ __"
                className="h-11 border-[#E2E8F0] focus-visible:ring-[#F97316] focus-visible:ring-offset-0"
              />
            </div>

            <Button
              data-testid={CUSTOMER.submitBtn}
              type="submit"
              disabled={loading}
              className="w-full h-12 bg-[#F97316] hover:bg-[#EA580C] text-white font-medium rounded-md shadow-sm transition-colors text-sm tracking-wide uppercase"
            >
              {loading ? "Bekleyin…" : (
                <>
                  Fiyatlandırma Sistemine Giriş <ArrowRight className="ml-2 w-4 h-4" />
                </>
              )}
            </Button>

            <p className="text-xs text-[#9CA3AF] leading-relaxed pt-2">
              Bilgileriniz yalnızca teklif takibi için kullanılır. Sipariş veya ödeme alınmaz.
            </p>
          </form>
        </div>
      </div>
    </div>
  );
}

function Feature({ icon, label }) {
  return (
    <div>
      <div className="w-10 h-10 rounded-md bg-white/10 border border-white/20 flex items-center justify-center mb-2 text-[#F97316]">
        {icon}
      </div>
      <div className="text-xs text-white/80 leading-tight">{label}</div>
    </div>
  );
}
