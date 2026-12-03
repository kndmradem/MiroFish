"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { AlertTriangle, ExternalLink, Loader2, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";
import {
  type Dayanak, type Gosterge, type KayitliStrateji, type Nabiz, type SiralamaSonucu, type SonAnaliz, type Ulke, type UlkePuani,
  fetchNabiz, fetchUlkeler, kayitliStrateji, siralama, sonAnaliz, stratejiKaydet, tazeleNabiz,
} from "@/lib/strateji-api";

const DAYANAK: Record<Dayanak, { ad: string; cls: string }> = {
  A: { ad: "resmi veri API'si", cls: "bg-[#dbeafe] text-[#1e40af] dark:bg-[#1e3a8a] dark:text-[#dbeafe]" },
  W: { ad: "web kaynağı", cls: "bg-[#e0e7ff] text-[#3730a3] dark:bg-[#3730a3] dark:text-[#e0e7ff]" },
  S: { ad: "simülasyon", cls: "bg-[#dcfce7] text-[#166534] dark:bg-[#166534] dark:text-[#dcfce7]" },
  K: { ad: "kural varsayımı", cls: "bg-[#f3f4f6] text-[#374151] dark:bg-[#4b5563] dark:text-[#f3f4f6]" },
  L: { ad: "LLM tahmini", cls: "bg-[#fae8ff] text-[#86198f] dark:bg-[#86198f] dark:text-[#fae8ff]" },
};

function Etiket({ d }: { d: Dayanak }) {
  return <span title={DAYANAK[d].ad} className={cn("rounded px-1.5 py-px text-[10px] font-bold", DAYANAK[d].cls)}>{d}</span>;
}

const BAYRAK: Record<string, string> = {
  DE: "🇩🇪", NL: "🇳🇱", FR: "🇫🇷", IT: "🇮🇹", ES: "🇪🇸", PL: "🇵🇱", AT: "🇦🇹", BE: "🇧🇪", AE: "🇦🇪", SA: "🇸🇦", QA: "🇶🇦",
  KZ: "🇰🇿", AZ: "🇦🇿", UZ: "🇺🇿", US: "🇺🇸", TR: "🇹🇷",
};
const AGIRLIK_AD: Record<string, string> = { talep: "Talep uyumu", kar: "Birim kâr", ivme: "Pazar ivmesi", giris: "Giriş kolaylığı" };
const tarihTR = (s?: string | null) => {
  if (!s) return "—";
  const d = new Date(s.length === 7 ? `${s}-01` : s);
  if (isNaN(d.getTime())) return s;
  return s.length === 7
    ? d.toLocaleDateString("tr-TR", { month: "long", year: "numeric" })
    : d.toLocaleDateString("tr-TR", { day: "numeric", month: "short", year: "numeric" });
};
const sayi = (v: number, b = 1) => v.toLocaleString("tr-TR", { minimumFractionDigits: b, maximumFractionDigits: b });

function degerMetni(g: Gosterge) {
  if (g.gosterge === "kur_try") return `1 ${g.alt} = ${sayi(g.deger, g.deger < 1 ? 4 : 2)} TL`;
  if (g.birim === "%") return `%${sayi(g.deger)}`;
  return sayi(g.deger);
}

function yonMetni(g: Gosterge) {
  if (g.gosterge !== "tuketici_guveni" || !g.gecmis.length) return null;
  const [p, v] = g.gecmis[0];
  const f = g.deger - v;
  const ok = f > 0.5 ? "↗ yükseliyor" : f < -0.5 ? "↘ düşüyor" : "→ yatay";
  return `${ok} (${tarihTR(p)}'den beri ${f > 0 ? "+" : ""}${sayi(f)})`;
}

function GostergeSatiri({ g }: { g: Gosterge }) {
  const yon = yonMetni(g);
  return (
    <div className={cn("border-t py-2.5", g.durum === "bayat" && "-mx-4 bg-[#fffbeb] px-4 dark:bg-[#451a03]")}>
      <div className="text-xs text-muted-foreground">{g.ad}{g.gosterge !== "kur_try" && ` · ${tarihTR(g.donem)}`}</div>
      <div className="text-lg font-semibold tabular-nums">
        {degerMetni(g)}
        {g.tahmini && <span className="ml-1.5 text-xs font-normal text-muted-foreground">öncü tahmin</span>}
      </div>
      {yon && <div className="text-xs text-muted-foreground">{yon}</div>}
      <div className="mt-0.5 flex flex-wrap items-center gap-1 text-[11px] text-muted-foreground">
        <Etiket d={g.dayanak} />
        <a href={g.kaynak_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-primary hover:underline">
          {g.kaynak_adi}<ExternalLink className="size-3" />
        </a>
        <span>· {g.yayin_tarihi ? `yayın ${tarihTR(g.yayin_tarihi)}` : ""}</span>
        {g.durum === "bayat" && <b className="text-[#b45309] dark:text-[#fcd34d]">· eski veri ({g.yas_gun} gün)</b>}
        {g.onceki_goruntuden && <span>· kaynağa ulaşılamadı, önceki görüntüden</span>}
      </div>
      {g.not_ && <div className="text-[11px] text-muted-foreground">{g.not_}</div>}
    </div>
  );
}

const SIRA: Record<string, number> = { kur_try: 0, enflasyon: 1, enflasyon_giyim: 2, tuketici_guveni: 3 };

function NabizKarti({ u, gs }: { u: Ulke; gs: Gosterge[] }) {
  const sirali = [...gs].sort((a, b) => (SIRA[a.gosterge] ?? 9) - (SIRA[b.gosterge] ?? 9));
  return (
    <Card className="gap-0 py-4">
      <CardContent className="px-4">
        <div className="mb-2 flex items-center gap-2 text-base font-semibold"><span className="text-xl">{BAYRAK[u.ulke]}</span>{u.ad}
          <span className="ml-auto text-xs font-normal text-muted-foreground">{u.bolge}</span></div>
        {sirali.map((g) => <GostergeSatiri key={g.gosterge + g.alt} g={g} />)}
        {!sirali.some((g) => g.gosterge !== "kur_try") && (
          <div className="border-t py-2.5 text-xs text-muted-foreground">
            Bu ülke için otomatik enflasyon/güven kaynağı henüz bağlı değil. Ülkenin puanında bu bileşen &quot;veri yok&quot; sayılır.
          </div>
        )}
        <div className="border-t pt-2.5">
          <div className="text-xs text-muted-foreground">Giriş kolaylığı</div>
          <div className="text-sm"><b className="tabular-nums">{u.giris_kolayligi}</b>/100 · {u.giris_gerekce}</div>
          <div className="mt-0.5 flex items-center gap-1 text-[11px] text-muted-foreground"><Etiket d="K" />{u.giris_dogrulandi ? "doğrulandı" : "doğrulanmadı, düzenlenebilir"}</div>
        </div>
      </CardContent>
    </Card>
  );
}

function SiraSatiri({ p, acik, onClick }: { p: UlkePuani; acik: boolean; onClick: () => void }) {
  return (
    <div className="border-t first:border-t-0">
      <button type="button" onClick={onClick} className="grid w-full grid-cols-[24px_170px_1fr_52px] items-center gap-3 py-3 text-left">
        <span className="font-semibold text-muted-foreground">{p.sira}</span>
        <span className="font-semibold">{BAYRAK[p.ulke]} {p.ad}</span>
        <span className="h-3 overflow-hidden rounded-full bg-secondary"><span className="block h-full rounded-full bg-primary" style={{ width: `${p.puan}%` }} /></span>
        <span className="text-right font-semibold tabular-nums">{sayi(p.puan, 0)}</span>
      </button>
      {acik && (
        <div className="pb-4">
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {p.bilesenler.map((b) => (
              <div key={b.anahtar} className={cn("rounded-lg border p-3", b.bayat && "border-[#fcd34d] bg-[#fffbeb] dark:border-[#92400e] dark:bg-[#451a03]")}>
                <div className="flex items-center gap-1 text-xs text-muted-foreground">{b.ad}{b.dayanak.map((d) => <Etiket key={d} d={d} />)}</div>
                <div className="text-xl font-semibold tabular-nums">{b.puan == null ? "veri yok" : sayi(b.puan, 0)}</div>
                <p className="mt-1 text-xs leading-relaxed text-muted-foreground">{b.aciklama}</p>
              </div>
            ))}
          </div>
          <p className="mt-2 text-xs text-muted-foreground">
            Ağırlıklar oynatıldığında ilk sırada kalma oranı %{sayi(p.ilk_sira_orani * 100, 0)} · sıra aralığı {p.sira_araligi[0] === p.sira_araligi[1] ? `${p.sira_araligi[0]}.` : `${p.sira_araligi[0]}.–${p.sira_araligi[1]}.`}
            {p.uyarilar.length > 0 && <span className="text-[#b45309] dark:text-[#fcd34d]"> · {p.uyarilar.join(" · ")}</span>}
          </p>
        </div>
      )}
    </div>
  );
}

const DURUM_CLS: Record<string, string> = {
  saglam: "bg-[#ecfdf5] text-[#065f46] dark:bg-[#064e3b] dark:text-[#d1fae5]",
  kirilgan: "bg-[#fffbeb] text-[#92400e] dark:bg-[#78350f] dark:text-[#fef3c7]",
  belirsiz: "bg-[#fff1f2] text-[#9f1239] dark:bg-[#881337] dark:text-[#ffe4e6]",
  yok: "bg-secondary text-foreground",
};

/** Pazara giriş (S1): güncel piyasa nabzı + ülke öncelik sırası. Her değer kaynağı ve tarihiyle gösterilir. */
export default function PazaraGirisPage() {
  const [nabiz, setNabiz] = useState<Nabiz | null>(null);
  const [ulkeler, setUlkeler] = useState<Ulke[]>([]);
  const [analiz, setAnaliz] = useState<SonAnaliz | null>(null);
  const [kayit, setKayit] = useState<KayitliStrateji | null>(null);
  const [secili, setSecili] = useState<string[]>([]);
  const [agirlik, setAgirlik] = useState<Record<string, number>>({ talep: 30, kar: 30, ivme: 20, giris: 20 });
  const [sonuc, setSonuc] = useState<SiralamaSonucu | null>(null);
  const [acik, setAcik] = useState<string | null>(null);
  const [busy, setBusy] = useState<"" | "nabiz" | "tazele" | "sira">("nabiz");
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState("nabiz");

  useEffect(() => {
    const a = sonAnaliz();
    setAnaliz(a);
    const k = kayitliStrateji();
    Promise.all([fetchUlkeler(), fetchNabiz()])
      .then(([us, n]) => {
        setUlkeler(us);
        setNabiz(n);
        const bolgeler = new Set((a?.bolgeler ?? []).map((b) => b.bolge));
        if (k && a && k.urun_adi === a.urun_adi) {
          setKayit(k);
          setSecili(k.ulkeler);
          setAgirlik(k.agirliklar);
        } else {
          setSecili(us.filter((u) => !bolgeler.size || bolgeler.has(u.bolge)).filter((u) => ["DE", "NL", "FR", "AE", "SA", "KZ", "AZ", "US", "TR"].includes(u.ulke)).map((u) => u.ulke));
        }
        if (a) setTab("sira");
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
      .finally(() => setBusy(""));
  }, []);

  const hesapla = useCallback(async (nabizId: string | null, kaydet: boolean) => {
    if (!analiz || !secili.length) return;
    setBusy("sira");
    setError(null);
    try {
      const s = await siralama({ bolgeler: analiz.bolgeler, ulkeler: secili, agirliklar: agirlik, urun_adi: analiz.urun_adi, nabiz_id: nabizId });
      setSonuc(s);
      setAcik((o) => o ?? s.ulkeler[0]?.ulke ?? null);
      if (kaydet && s.nabiz_id) {
        const k = { urun_adi: analiz.urun_adi, nabiz_id: s.nabiz_id, ulkeler: secili, agirliklar: agirlik };
        stratejiKaydet(k);
        setKayit(k);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy("");
    }
  }, [analiz, secili, agirlik]);

  // Kayıtlı strateji varsa kendi görüntüsüyle açılır (değişiklikler bant olarak gelir); yoksa güncel veriyle üretilir
  const kayitId = kayit?.nabiz_id ?? null;
  useEffect(() => {
    if (busy === "nabiz" || !analiz || !nabiz) return;
    hesapla(kayitId, true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nabiz?.id, analiz, secili.join(","), JSON.stringify(agirlik)]);

  async function tazele() {
    setBusy("tazele");
    setError(null);
    try { setNabiz(await tazeleNabiz()); } catch (e) { setError(e instanceof Error ? e.message : String(e)); } finally { setBusy(""); }
  }

  function yenidenUret() {
    setKayit(null);
    hesapla(null, true);
  }

  const gruplar = useMemo(() => {
    const m: Record<string, Gosterge[]> = {};
    for (const g of nabiz?.gostergeler ?? []) (m[g.ulke] ??= []).push(g);
    return m;
  }, [nabiz]);
  const gosterilen = ulkeler.filter((u) => secili.includes(u.ulke));
  const bayatSayisi = (nabiz?.gostergeler ?? []).filter((g) => g.durum === "bayat" && secili.includes(g.ulke)).length;
  const bolgeler = new Set((analiz?.bolgeler ?? []).map((b) => b.bolge));

  return (
    <main className="mx-auto grid max-w-7xl gap-5 p-4 md:p-8">
      <div className="grid gap-1">
        <p className="text-xs font-medium tracking-wide text-primary uppercase">Pazara giriş</p>
        <h1 className="text-2xl font-semibold tracking-tight">Hangi ülkeden başlamalı?</h1>
        <p className="text-sm text-muted-foreground">
          Ürün analizinin sonucu bugünkü piyasa verisiyle birleştirilir. Her değerin yanında dayanağı, kaynağı ve tarihi yazar; veri eskiyince sarı görünür.
        </p>
      </div>

      <Card className="py-3">
        <CardContent className="flex flex-wrap items-center gap-3 px-4 text-sm">
          <span>
            {analiz ? <>Ürün: <b>{analiz.urun_adi}</b> · </> : null}
            Piyasa verisi: <b>{nabiz ? new Date(nabiz.olusturma).toLocaleString("tr-TR", { dateStyle: "medium", timeStyle: "short" }) : "—"}</b>
            {nabiz?.kur_tarihi && <> · kur tarihi {tarihTR(nabiz.kur_tarihi)}</>}
            {bayatSayisi > 0 && <span className="text-[#b45309] dark:text-[#fcd34d]"> · {bayatSayisi} eski değer</span>}
          </span>
          <Button variant="outline" size="sm" className="ml-auto" onClick={tazele} disabled={!!busy}>
            {busy === "tazele" ? <Loader2 className="animate-spin" /> : <RefreshCw />}Şimdi tazele
          </Button>
        </CardContent>
      </Card>

      {sonuc && sonuc.degisiklikler.length > 0 && (
        <Card className={cn("py-3", sonuc.guncellenmeli ? "border-[#fcd34d] bg-[#fffbeb] dark:border-[#92400e] dark:bg-[#451a03]" : "")}>
          <CardContent className="flex flex-wrap items-start gap-3 px-4 text-sm">
            <AlertTriangle className="mt-0.5 size-4 text-[#d97706]" />
            <div className="grid gap-1">
              <b>{sonuc.guncellenmeli ? "Strateji güncellenmeli" : "Piyasa verisi yenilendi"}: bu sıralama {tarihTR(sonuc.nabiz_tarihi)} verisiyle üretildi, o günden bu yana:</b>
              <ul className="list-disc pl-5">
                {sonuc.degisiklikler.map((d) => <li key={d.ulke + d.gosterge + d.cumle} className={d.tetik ? "font-medium" : "text-muted-foreground"}>{d.cumle}{d.tetik && " (eşik aşıldı)"}</li>)}
              </ul>
            </div>
            <Button size="sm" className="ml-auto" onClick={yenidenUret} disabled={!!busy}>Güncel veriyle yeniden üret</Button>
          </CardContent>
        </Card>
      )}

      {error && <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">{error}</p>}
      {nabiz && nabiz.hatalar.length > 0 && (
        <p className="rounded-lg bg-[#fffbeb] p-3 text-xs text-[#92400e] dark:bg-[#451a03] dark:text-[#fef3c7]">
          Son tazelemede ulaşılamayan kaynaklar: {nabiz.hatalar.join(" · ")}. Bu kaynakların önceki değerleri etiketli olarak gösteriliyor.
        </p>
      )}

      <Tabs value={tab} onValueChange={setTab} className="gap-5">
        <TabsList>
          <TabsTrigger value="nabiz">1 · Piyasa nabzı</TabsTrigger>
          <TabsTrigger value="sira">2 · Nereden başlamalı</TabsTrigger>
          <TabsTrigger value="reklam" disabled>3 · Mesaj ve reklam (yakında)</TabsTrigger>
          <TabsTrigger value="kanal" disabled>4 · Kanallar (yakında)</TabsTrigger>
          <TabsTrigger value="ortak" disabled>5 · İş birlikleri (yakında)</TabsTrigger>
        </TabsList>

        <TabsContent value="nabiz" className="grid gap-4">
          {busy === "nabiz" && <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" />Piyasa verisi okunuyor…</p>}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {gosterilen.map((u) => <NabizKarti key={u.ulke} u={u} gs={gruplar[u.ulke] ?? []} />)}
          </div>
          <p className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">Dayanak:
            {(Object.keys(DAYANAK) as Dayanak[]).map((d) => <span key={d} className="inline-flex items-center gap-1"><Etiket d={d} />{DAYANAK[d].ad}</span>)}
          </p>
        </TabsContent>

        <TabsContent value="sira" className="grid gap-4">
          {!analiz ? (
            <Card><CardContent className="p-6 text-sm">
              Ülke sırası için önce bir ürün analizi gerekiyor. <Link href="/" className="font-medium text-primary underline">Tekli ürün</Link> ekranında
              analizi çalıştır; sonuç bu ekrana otomatik gelir.
            </CardContent></Card>
          ) : (
            <>
              <Card>
                <CardHeader>
                  <CardTitle>Aday ülkeler ve ağırlıklar</CardTitle>
                  <CardDescription>Analizdeki bölgelerin ülkeleri listelenir. Ağırlığı değiştirince sıra yeniden hesaplanır.</CardDescription>
                </CardHeader>
                <CardContent className="grid gap-4">
                  <div className="flex flex-wrap gap-1.5">
                    {ulkeler.filter((u) => bolgeler.has(u.bolge)).map((u) => {
                      const on = secili.includes(u.ulke);
                      return (
                        <button key={u.ulke} type="button" onClick={() => setSecili(on ? secili.filter((x) => x !== u.ulke) : [...secili, u.ulke])}
                          className={cn("rounded-md border px-2.5 py-1 text-xs", on ? "border-primary bg-accent font-medium text-accent-foreground" : "text-muted-foreground")}>
                          {BAYRAK[u.ulke]} {u.ad}
                        </button>
                      );
                    })}
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    {Object.keys(AGIRLIK_AD).map((k) => (
                      <label key={k} className="grid gap-1 text-xs">
                        <span className="flex justify-between"><span>{AGIRLIK_AD[k]}</span><b className="tabular-nums">{agirlik[k]}</b></span>
                        <input type="range" min={0} max={60} step={5} value={agirlik[k]}
                          onChange={(e) => setAgirlik({ ...agirlik, [k]: Number(e.target.value) })} className="accent-primary" />
                      </label>
                    ))}
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">Ülke sırası {busy === "sira" && <Loader2 className="size-4 animate-spin" />}</CardTitle>
                  <CardDescription>Bir ülkeye tıklayınca puanın nereden geldiği görünür.</CardDescription>
                </CardHeader>
                <CardContent>
                  {sonuc?.ulkeler.map((p) => <SiraSatiri key={p.ulke} p={p} acik={acik === p.ulke} onClick={() => setAcik(acik === p.ulke ? null : p.ulke)} />)}
                  {sonuc && <p className={cn("mt-3 rounded-lg p-3 text-sm font-medium", DURUM_CLS[sonuc.saglamlik_durumu])}>{sonuc.saglamlik}</p>}
                </CardContent>
              </Card>

              {sonuc && (
                <Card>
                  <CardHeader><CardTitle className="text-base">Nasıl hesaplandı</CardTitle></CardHeader>
                  <CardContent><ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">{sonuc.yontem.map((y) => <li key={y}>{y}</li>)}</ul></CardContent>
                </Card>
              )}
            </>
          )}
        </TabsContent>
      </Tabs>
    </main>
  );
}
