"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { ArrowRight, ChevronDown, ChevronUp, Loader2, MessageCircleQuestion, Send, ShieldCheck, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import {
  asistanaSor, gitIstegiBirak,
  type AsistanBaglam, type AsistanCevap, type AsistanYonlendirme, type GecmisMesaj,
} from "@/lib/asistan-api";

// ---------- Bağlam: sayfalar ekrandaki sonucu asistana bildirir ----------

const Ctx = createContext<{ baglam: AsistanBaglam; setBaglam: (b: AsistanBaglam) => void }>({
  baglam: { tur: "yok" }, setBaglam: () => {},
});

export function AsistanProvider({ children }: { children: React.ReactNode }) {
  const [baglam, setBaglam] = useState<AsistanBaglam>({ tur: "yok" });
  const value = useMemo(() => ({ baglam, setBaglam }), [baglam]);
  return (
    <Ctx.Provider value={value}>
      {children}
      <AsistanPanel />
    </Ctx.Provider>
  );
}

/** Sayfa kullanır: ekrandaki sonucu (tekli) ya da açık koleksiyonun kimliğini asistana bildirir. */
export function useAsistanBaglam(b: AsistanBaglam) {
  const { setBaglam } = useContext(Ctx);
  const { tur, sonuc, cid, sekme } = b;
  useEffect(() => {
    setBaglam({ tur, sonuc, cid, sekme });
    return () => setBaglam({ tur: "yok" });
  }, [setBaglam, tur, sonuc, cid, sekme]);
}

// ---------- Panel ----------

type Mesaj = { rol: "kullanıcı"; metin: string } | { rol: "asistan"; metin: string; cevap?: AsistanCevap; hata?: boolean };

const BASIS_CLASS: [string, string][] = [
  ["ERP", "border-emerald-300 bg-emerald-50 text-emerald-800"],
  ["LLM", "border-sky-300 bg-sky-50 text-sky-800"],
  ["kullanıcı", "border-slate-300 bg-slate-50 text-slate-700"],
  ["ajan", "border-violet-300 bg-violet-50 text-violet-800"],
  ["kural", "border-amber-300 bg-amber-50 text-amber-800"],
];

function Dayanak({ d }: { d: string }) {
  // "ajan + kural varsayımı" gibi birleşik dayanaklar ayrı çiplerle
  const parcalar = d.split(" + ");
  return (
    <span className="inline-flex flex-wrap gap-1">
      {parcalar.map((p) => (
        <span key={p} className={cn("rounded-full border px-1.5 py-px text-[10px] font-medium whitespace-nowrap",
          BASIS_CLASS.find(([k]) => p.startsWith(k))?.[1] ?? "border-slate-300 bg-slate-50 text-slate-700")}>{p}</span>
      ))}
    </span>
  );
}

const SAYFA_ADI: Record<string, string> = { "/": "Tekli ürün", "/koleksiyon": "Koleksiyon", "/toplu": "Toplu ürün", "/yeni-magaza": "Yeni mağaza" };

function AsistanPanel() {
  const { baglam } = useContext(Ctx);
  const path = usePathname();
  const router = useRouter();
  const [acik, setAcik] = useState(false);
  const [mesajlar, setMesajlar] = useState<Mesaj[]>([]);
  const [soru, setSoru] = useState("");
  const [bekliyor, setBekliyor] = useState(false);
  const sonRef = useRef<HTMLDivElement>(null);
  const listeRef = useRef<HTMLDivElement>(null);
  const girdiRef = useRef<HTMLTextAreaElement>(null);

  // yeni cevabın başına kaydır (uzun cevapta soru ve ilk satırlar görünsün)
  useEffect(() => {
    if (bekliyor) { sonRef.current?.scrollIntoView({ block: "end" }); return; }
    const el = listeRef.current?.querySelector(`[data-i="${mesajlar.length - 2}"]`) ?? sonRef.current;
    el?.scrollIntoView({ block: "start" });
  }, [mesajlar, bekliyor]);
  useEffect(() => { if (acik) girdiRef.current?.focus(); }, [acik]);

  const sor = useCallback(async (metin: string) => {
    const q = metin.trim();
    if (!q || bekliyor) return;
    const gecmis: GecmisMesaj[] = mesajlar.filter((m) => !("hata" in m && m.hata)).map((m) => ({ rol: m.rol, metin: m.metin }));
    setMesajlar((m) => [...m, { rol: "kullanıcı", metin: q }]);
    setSoru("");
    setBekliyor(true);
    try {
      const c = await asistanaSor(q, path, baglam, gecmis);
      setMesajlar((m) => [...m, { rol: "asistan", metin: c.cevap, cevap: c }]);
    } catch (e) {
      setMesajlar((m) => [...m, { rol: "asistan", metin: e instanceof Error ? e.message : String(e), hata: true }]);
    } finally {
      setBekliyor(false);
    }
  }, [bekliyor, mesajlar, path, baglam]);

  const git = useCallback((y: AsistanYonlendirme) => {
    gitIstegiBirak({ sekme: y.sekme, bolum: y.bolum, bolge: y.bolge, sku: y.sku });
    if (y.href !== path) router.push(y.href);
  }, [path, router]);

  const baslangic = baglam.tur === "yok"
    ? ["Bu ekran ne işe yarıyor?", "Sayıların dayanakları ne anlama geliyor?", "Koleksiyonu nasıl yüklerim?"]
    : baglam.tur === "tekli"
      ? ["Önerilen fiyat neye dayanıyor?", "90 günde kaç adet satar?", "İade oranı neden bu seviyede?"]
      : ["Hangi ürünleri üretmemeliyim ve neden?", "Kanibalizasyon riski var mı?", "Denetim bir uyarı buldu mu?"];
  const sonCevap = [...mesajlar].reverse().find((m): m is Extract<Mesaj, { rol: "asistan" }> => m.rol === "asistan" && !!m.cevap)?.cevap;
  const oneriler = sonCevap?.oneriler?.length ? sonCevap.oneriler : baslangic;
  const baglamYazi = baglam.tur === "tekli" ? "ekrandaki tekli ürün sonucu"
    : baglam.tur === "koleksiyon" || baglam.tur === "toplu" ? (baglam.cid ? "açık olan liste / koleksiyon" : "henüz açık sonuç yok")
      : "henüz sonuç yok";

  if (!acik) {
    return (
      <button onClick={() => setAcik(true)} aria-label="Asistanı aç"
        className="fixed right-4 bottom-4 z-40 flex items-center gap-2 rounded-full bg-primary px-4 py-3 text-sm font-medium text-primary-foreground shadow-lg transition hover:shadow-xl print:hidden">
        <MessageCircleQuestion className="size-5" /> Asistana sor
      </button>
    );
  }

  return (
    <aside className="fixed inset-x-2 bottom-2 z-40 flex max-h-[85vh] flex-col overflow-hidden rounded-xl border bg-background shadow-2xl sm:inset-x-auto sm:right-4 sm:bottom-4 sm:w-[420px] print:hidden"
      role="dialog" aria-label="Asistan">
      <header className="flex items-start justify-between gap-2 border-b px-4 py-3">
        <div className="grid gap-0.5">
          <div className="text-sm font-semibold">Asistan</div>
          <div className="text-xs text-muted-foreground">{SAYFA_ADI[path] ?? "Bu sayfa"} · {baglamYazi}</div>
        </div>
        <Button variant="ghost" size="icon" onClick={() => setAcik(false)} aria-label="Kapat"><X /></Button>
      </header>

      <div ref={listeRef} className="grid min-h-0 flex-1 content-start gap-3 overflow-y-auto px-4 py-3 text-sm">
        {mesajlar.length === 0 && (
          <div className="grid gap-2 rounded-lg bg-muted/50 p-3 text-xs text-muted-foreground">
            <p>Ekrandaki sonuçla ilgili sorularınızı cevaplarım ve sizi ilgili ekrana götürürüm.</p>
            <p className="flex items-start gap-1.5"><ShieldCheck className="mt-px size-3.5 shrink-0" />
              Yalnızca ekrandaki veriyi okurum, hiçbir şeyi değiştirmem. Her sayının yanında dayanağı yazar; ekranda olmayan bir sayıyı uydurmam.</p>
          </div>
        )}
        {mesajlar.map((m, i) => m.rol === "kullanıcı"
          ? <div key={i} data-i={i} className="ml-8 scroll-mt-3 justify-self-end rounded-lg bg-primary px-3 py-2 text-primary-foreground">{m.metin}</div>
          : <div key={i} data-i={i}><AsistanMesaji m={m} git={git} /></div>)}
        {bekliyor && <div className="flex items-center gap-2 text-xs text-muted-foreground"><Loader2 className="size-3.5 animate-spin" /> Düşünüyor…</div>}
        <div ref={sonRef} />
      </div>

      <div className="flex flex-wrap gap-1.5 border-t px-4 pt-2">
        {oneriler.slice(0, 3).map((o) => (
          <button key={o} onClick={() => sor(o)} disabled={bekliyor}
            className="rounded-full border px-2.5 py-1 text-xs text-muted-foreground transition hover:bg-muted hover:text-foreground disabled:opacity-50">{o}</button>
        ))}
      </div>
      <form className="flex items-end gap-2 px-4 py-3" onSubmit={(e) => { e.preventDefault(); sor(soru); }}>
        <textarea ref={girdiRef} value={soru} onChange={(e) => setSoru(e.target.value)} rows={1} maxLength={500}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sor(soru); } }}
          placeholder="Sorunuzu yazın…"
          className="max-h-28 min-h-9 flex-1 resize-none rounded-md border bg-transparent px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring/50" />
        <Button type="submit" size="icon" disabled={bekliyor || !soru.trim()} aria-label="Gönder"><Send /></Button>
      </form>
    </aside>
  );
}

function AsistanMesaji({ m, git }: { m: Extract<Mesaj, { rol: "asistan" }>; git: (y: AsistanYonlendirme) => void }) {
  const [kaynakAcik, setKaynakAcik] = useState(false);
  const c = m.cevap;
  if (m.hata || !c) return <div className="mr-8 rounded-lg border border-destructive/40 bg-destructive/5 px-3 py-2 text-destructive">{m.metin}</div>;
  // kural modunda cevap olguları madde olarak içerir: dayanak etiketlerini çipe çevir
  const satirlar = c.cevap.split("\n");
  return (
    <div className="mr-4 grid gap-2 rounded-lg border bg-card px-3 py-2">
      <div className="grid gap-1 leading-relaxed">
        {satirlar.map((s, i) => {
          const mm = s.match(/^• (.*) \[([^\]]+)\]$/);
          if (mm) return <div key={i} className="flex flex-col gap-0.5 border-l-2 pl-2"><span>{mm[1]}</span><Dayanak d={mm[2]} /></div>;
          return s ? <p key={i}>{s}</p> : <div key={i} className="h-1" />;
        })}
      </div>
      {c.yonlendirmeler.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {c.yonlendirmeler.map((y) => (
            <Button key={y.id} size="sm" variant="outline" className="h-7 text-xs" title={y.neden} onClick={() => git(y)}>
              {y.etiket}{y.bolge ? ` · ${y.bolge}` : ""} <ArrowRight className="size-3" />
            </Button>
          ))}
        </div>
      )}
      {c.mod === "llm" && c.kaynaklar.length > 0 && (
        <div>
          <button onClick={() => setKaynakAcik(!kaynakAcik)} className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
            {kaynakAcik ? <ChevronUp className="size-3" /> : <ChevronDown className="size-3" />} Dayanaklar ({c.kaynaklar.length})
          </button>
          {kaynakAcik && (
            <ul className="mt-1 grid gap-1.5 text-xs">
              {c.kaynaklar.map((k) => (
                <li key={k.id} className="grid gap-0.5 border-l-2 pl-2"><span>{k.metin}</span>
                  <span className="flex flex-wrap items-center gap-1"><Dayanak d={k.dayanak} /><span className="text-muted-foreground">{k.yer}</span></span></li>
              ))}
            </ul>
          )}
        </div>
      )}
      {c.uyarilar.map((u) => <p key={u} className="text-xs text-amber-700">{u}</p>)}
      <div className="text-[10px] text-muted-foreground"
        title={c.llm.durum === "açık" ? `Model: ${c.llm.model ?? "?"}` : c.llm.neden}>
        {c.mod === "llm" ? `Yerel dil modeliyle yazıldı${c.llm.yerel ? "" : " (bulut)"}, sayılar ekrandaki verilerle doğrulandı`
          : "Kural tabanlı cevap (dil modeli kullanılmadı)"}
      </div>
    </div>
  );
}
