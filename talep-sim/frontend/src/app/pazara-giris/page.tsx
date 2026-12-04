"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { AlertTriangle, ExternalLink, Loader2, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";
import {
  type Dalga, type Dayanak, type FiyatOnerisi, type FirmaProfili, type Gosterge, type KanalPlani, type KayitliStrateji, type Nabiz, type NetKar,
  type SatisModeli, type SiralamaSonucu, type SonAnaliz, type Ulke, type UlkePuani,
  VARSAYILAN_FIRMA, fetchNabiz, fetchUlkeler, firmaKaydet, firmaProfili, kayitliStrateji, siralama, sonAnaliz, sonAnalizSunucudan, stratejiKaydet, tazeleNabiz,
} from "@/lib/strateji-api";
import { IsBirlikleri } from "./is-birlikleri";
import { MesajReklam } from "./mesaj-reklam";
import { BAYRAK, DAYANAK, Etiket, sayi, tarihTR } from "./ui";

const AGIRLIK_AD: Record<string, string> = { talep: "Talep uyumu", kar: "Birim kâr", ivme: "Pazar ivmesi", giris: "Giriş kolaylığı", zaman: "Zamanlama" };
const VARSAYILAN_ULKELER = ["DE", "NL", "FR", "AE", "SA", "KZ", "AZ", "US", "TR"];
const VARSAYILAN_AGIRLIK: Record<string, number> = { talep: 30, kar: 30, ivme: 15, giris: 15, zaman: 10 };
const MODEL_AD: Record<SatisModeli, string> = { pazaryeri: "Pazaryerinde (Amazon, Trendyol vb.)", kendi_site: "Kendi sitemden", toptan: "Toptan (butik, distribütör)" };
const usd = (v: number, b = 0) => `$${v.toLocaleString("tr-TR", { minimumFractionDigits: b, maximumFractionDigits: b })}`;
const aralikUsd = (a: number, b: number, d = 1) => {
  const [x, y] = a <= b ? [a, b] : [b, a];
  return Math.abs(x - y) < 0.05 ? usd(x, d) : `${usd(x, d)}–${usd(y, d)}`;
};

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
        {u.veri_notu ? (
          <div className="border-t py-2.5 text-xs text-muted-foreground">{u.veri_notu}</div>
        ) : !sirali.some((g) => g.gosterge !== "kur_try") && (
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
      <button type="button" onClick={onClick} className="grid w-full grid-cols-[24px_minmax(170px,auto)_1fr_52px] items-center gap-3 py-3 text-left">
        <span className="font-semibold text-muted-foreground">{p.sira}</span>
        <span className="font-semibold">{BAYRAK[p.ulke]} {p.ad}
          {(() => { const k = enIyiKarar(p.fiyat_onerileri); return k && k !== "mantikli" ? <span className={cn("ml-1.5 rounded px-1 py-px text-[10px] font-semibold", KARAR[k].cls)}>{KARAR[k].ad}</span> : null; })()}</span>
        <span className="h-3 overflow-hidden rounded-full bg-secondary"><span className="block h-full rounded-full bg-primary" style={{ width: `${p.puan}%` }} /></span>
        <span className="text-right font-semibold tabular-nums">{sayi(p.puan, 0)}</span>
      </button>
      {acik && (
        <div className="pb-4">
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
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
          {p.fiyat_onerileri && p.fiyat_onerileri.length > 0 && <FiyatOnerileri o={p.fiyat_onerileri} ad={p.ad} />}
          {p.net_kar && <NetKarKutusu nk={p.net_kar} ad={p.ad} />}
        </div>
      )}
    </div>
  );
}

const KARAR: Record<FiyatOnerisi["karar"], { ad: string; cls: string }> = {
  mantikli: { ad: "Girmek mantıklı", cls: "bg-[#ecfdf5] text-[#065f46] dark:bg-[#064e3b] dark:text-[#d1fae5]" },
  riskli: { ad: "Riskli", cls: "bg-[#fffbeb] text-[#92400e] dark:bg-[#451a03] dark:text-[#fef3c7]" },
  mantikli_degil: { ad: "Girmek mantıklı değil", cls: "bg-[#fff1f2] text-[#9f1239] dark:bg-[#881337] dark:text-[#ffe4e6]" },
};

/** Ülkenin en iyi kanalındaki karar (sıra satırında rozet olarak). */
function enIyiKarar(o?: FiyatOnerisi[]) {
  if (!o?.length) return null;
  const sira = ["mantikli", "riskli", "mantikli_degil"] as const;
  return sira.find((k) => o.some((x) => x.karar === k)) ?? null;
}

function FiyatOnerileri({ o, ad }: { o: FiyatOnerisi[]; ad: string }) {
  return (
    <div className="mt-3 rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-1 text-sm font-semibold">{ad}&apos;da hangi fiyattan satmalı?
        <span className="font-normal text-muted-foreground">Fiyat = birim maliyet × {o[0].carpan} (KDV dahil)</span><Etiket d="K" /></div>
      <div className="mt-2 grid gap-2">
        {o.map((x) => (
          <div key={x.kanal} className="grid gap-1 border-b border-dashed pb-2 text-xs last:border-0 last:pb-0">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <b className="text-sm">{x.kanal_ad}</b>
              <span>Fiyat <b className="tabular-nums">{usd(x.fiyat_usd, 2)}</b></span>
              <span>Ürün başına kalan <b className="tabular-nums">{aralikUsd(x.net_kar.kar_alt, x.net_kar.kar_ust)}</b></span>
              {x.basabas_alt != null && x.basabas_ust != null && <span>Başabaş <b className="tabular-nums">{aralikUsd(x.basabas_alt, x.basabas_ust, 0)}</b></span>}
              <span className={cn("ml-auto rounded px-1.5 py-px text-[11px] font-semibold", KARAR[x.karar].cls)}>{KARAR[x.karar].ad}</span>
            </div>
            <p className="leading-relaxed text-muted-foreground">{x.gerekce}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

function NetKarKutusu({ nk, ad }: { nk: NetKar; ad: string }) {
  const zarar = nk.kar_alt < 0;
  return (
    <div className="mt-3 rounded-lg border p-3">
      <div className="text-sm font-semibold">{ad}&apos;da ürün başına ne kalıyor? <span className="font-normal text-muted-foreground">({nk.model}, satış fiyatı {usd(nk.fiyat_usd, 2)})</span></div>
      <div className="mt-2 grid gap-1 text-xs">
        {nk.kalemler.map((k) => (
          <div key={k.ad} className="grid grid-cols-[1fr_auto] gap-3 border-b border-dashed pb-1 last:border-0">
            <span className="flex flex-wrap items-center gap-1">{k.ad}{k.dayanak.map((d) => <Etiket key={d} d={d} />)}
              {k.not_ && <span className="text-muted-foreground">· {k.not_}</span>}</span>
            <span className="tabular-nums text-muted-foreground">−{aralikUsd(k.alt, k.ust)}</span>
          </div>
        ))}
      </div>
      <div className={cn("mt-2 rounded-md p-2 text-sm font-semibold", zarar ? "bg-[#fff1f2] text-[#9f1239] dark:bg-[#881337] dark:text-[#ffe4e6]" : "bg-[#ecfdf5] text-[#065f46] dark:bg-[#064e3b] dark:text-[#d1fae5]")}>
        Kalan: {aralikUsd(nk.kar_alt, nk.kar_ust)} (net marj %{sayi(nk.marj_alt_pct, 0)} ile %{sayi(nk.marj_ust_pct, 0)} arası)
        {nk.uyarilar.length > 0 && <div className="text-xs font-normal">{nk.uyarilar.join(" · ")}</div>}
      </div>
    </div>
  );
}

function FirmaFormu({ f, set }: { f: FirmaProfili; set: (f: FirmaProfili) => void }) {
  const sayiAl = (v: string) => (v === "" ? null : Math.max(0, Number(v)));
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
      <label className="grid gap-1 text-xs">Nasıl satacaksınız?
        <select value={f.satis_modeli} onChange={(e) => set({ ...f, satis_modeli: e.target.value as SatisModeli })}
          className="h-9 w-full min-w-0 rounded-md border bg-background px-2 text-sm">
          {(Object.keys(MODEL_AD) as SatisModeli[]).map((m) => <option key={m} value={m}>{MODEL_AD[m]}</option>)}
        </select>
      </label>
      <label className="grid gap-1 text-xs">İlk 3 ay pazarlama bütçesi (USD)
        <Input type="number" min={0} step={500} value={f.pazarlama_butcesi_usd} onChange={(e) => set({ ...f, pazarlama_butcesi_usd: sayiAl(e.target.value) ?? 0 })} />
      </label>
      <label className="grid gap-1 text-xs">İlk 4 hafta teste ayrılan pay (%)
        <Input type="number" min={5} max={100} step={5} value={f.test_payi_pct} onChange={(e) => set({ ...f, test_payi_pct: Math.min(100, Math.max(5, Number(e.target.value) || 5)) })} />
      </label>
      <label className="grid gap-1 text-xs">Aylık üretim / sevk kapasitesi (adet, boş bırakılabilir)
        <Input type="number" min={1} value={f.aylik_kapasite ?? ""} onChange={(e) => set({ ...f, aylik_kapasite: sayiAl(e.target.value) || null })} />
      </label>
      <label className="grid gap-1 text-xs">Fiyat çarpanı (satış fiyatı = maliyet × çarpan)
        <Input type="number" min={1} max={10} step={0.1} value={f.fiyat_carpani ?? 3} onChange={(e) => set({ ...f, fiyat_carpani: Math.min(10, Math.max(1, Number(e.target.value) || 3)) })} />
      </label>
      <label className="grid gap-1 text-xs">En erken başlangıç (boşsa bugün)
        <Input type="date" value={f.baslangic ?? ""} onChange={(e) => set({ ...f, baslangic: e.target.value || null })} />
      </label>
    </div>
  );
}

function DalgaGorunumu({ dalgalar, notlar }: { dalgalar: Dalga[]; notlar: string[] }) {
  return (
    <div className="grid gap-3">
      <div className="grid gap-3 md:grid-cols-3">
        {dalgalar.map((d) => (
          <div key={d.no} className={cn("rounded-lg border p-3", d.no === 1 && "border-primary")}>
            <div className="text-xs text-muted-foreground">{d.no}. dalga · {tarihTR(d.baslangic)}</div>
            {d.ulkeler.map((u) => (
              <div key={u.ulke} className="mt-2">
                <div className="font-semibold">{BAYRAK[u.ulke]} {u.ad} <span className="text-xs font-normal text-muted-foreground">giriş {tarihTR(u.giris_tarihi)}</span></div>
                <ul className="list-disc pl-4 text-xs text-muted-foreground">{u.neden.map((n) => <li key={n}>{n}</li>)}</ul>
              </div>
            ))}
            <p className="mt-2 border-t pt-2 text-xs"><b>Karar kuralı:</b> {d.kosul}</p>
          </div>
        ))}
      </div>
      {notlar.length > 0 && <ul className="list-disc pl-5 text-xs text-muted-foreground">{notlar.map((n) => <li key={n}>{n}</li>)}</ul>}
      <p className="flex items-center gap-1 text-[11px] text-muted-foreground"><Etiket d="K" />Tarihler perakende takviminden (kural varsayımı, tarihler doğrulanmadı); dalga aralığı 8 hafta.</p>
    </div>
  );
}

function KanalKarti({ k }: { k: KanalPlani }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{BAYRAK[k.ulke]} {k.ad} · ilk 4 hafta test bütçesi {usd(k.test_butcesi_usd)}</CardTitle>
        <CardDescription>
          Bu bütçeyle beklenen sipariş: <b className="text-foreground">{sayi(k.toplam_siparis_p10, 0)}–{sayi(k.toplam_siparis_p90, 0)} adet</b> (10 denemeden 8&apos;inin düştüğü aralık).
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-xs">
            <thead className="text-left text-muted-foreground">
              <tr><th className="py-1.5 pr-2 font-medium">Kanal</th><th className="pr-2 font-medium">Bütçe</th><th className="pr-2 font-medium">Erişilebilir kitle</th>
                <th className="pr-2 font-medium">Sipariş (kötümser–iyimser)</th><th className="font-medium">Sipariş başı reklam</th></tr>
            </thead>
            <tbody>
              {k.satirlar.map((s) => (
                <tr key={s.kanal} className="border-t align-top">
                  <td className="py-2 pr-2"><div className="flex items-center gap-1 font-medium">{s.ad}{s.dayanak.map((d) => <Etiket key={d} d={d} />)}</div>
                    {s.not_ && <div className="text-muted-foreground">{s.not_}</div>}
                    {s.uyari && <div className="text-[#b45309] dark:text-[#fcd34d]">{s.uyari}</div>}</td>
                  <td className="pr-2 tabular-nums">{usd(s.butce_usd)}</td>
                  <td className="pr-2">{s.erisim_milyon != null && s.erisim_kaynak ? (
                    <>{sayi(s.erisim_milyon, 1)} milyon<div className="text-[11px] text-muted-foreground">
                      <a href={s.erisim_kaynak.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-primary hover:underline">{s.erisim_kaynak.ad}<ExternalLink className="size-3" /></a>
                      {" "}· {s.erisim_kaynak.veri}</div></>
                  ) : <span className="text-muted-foreground">kaynak yok</span>}</td>
                  <td className="pr-2 tabular-nums">{s.siparis_p50 != null ? `${sayi(s.siparis_p10 ?? 0, 0)}–${sayi(s.siparis_p90 ?? 0, 0)} (orta ${sayi(s.siparis_p50, 0)})` : "ölçülerek öğrenilir"}</td>
                  <td className="tabular-nums">{s.siparis_basi_maliyet_p50 != null ? `~${usd(s.siparis_basi_maliyet_p50)}` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {k.uyarilar.length > 0 && <p className="rounded-md bg-[#fffbeb] p-2 text-xs text-[#92400e] dark:bg-[#451a03] dark:text-[#fef3c7]">{k.uyarilar.join(" · ")}</p>}
        <ul className="list-disc pl-5 text-[11px] text-muted-foreground">{k.varsayimlar.map((v) => <li key={v}>{v}</li>)}</ul>
      </CardContent>
    </Card>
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
  const [agirlik, setAgirlik] = useState<Record<string, number>>(VARSAYILAN_AGIRLIK);
  const [firma, setFirmaState] = useState<FirmaProfili>(VARSAYILAN_FIRMA);
  const setFirma = (f: FirmaProfili) => { setFirmaState(f); firmaKaydet(f); };
  const [sonuc, setSonuc] = useState<SiralamaSonucu | null>(null);
  const [acik, setAcik] = useState<string | null>(null);
  const [busy, setBusy] = useState<"" | "nabiz" | "tazele" | "sira">("nabiz");
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState("nabiz");

  useEffect(() => {
    setAnaliz(sonAnaliz());
    const fp = firmaProfili();
    if (fp) setFirmaState(fp);
    const k = kayitliStrateji();
    // Tarayıcıda kayıt yoksa (sonuç gelmeden sayfadan çıkıldıysa) sunucudaki son analiz kullanılır
    Promise.all([fetchUlkeler(), fetchNabiz(), sonAnalizSunucudan(sonAnaliz())])
      .then(([us, n, a]) => {
        setAnaliz(a);
        setUlkeler(us);
        setNabiz(n);
        const bolgeler = new Set((a?.bolgeler ?? []).map((b) => b.bolge));
        if (k && a && k.urun_adi === a.urun_adi) {
          setKayit(k);
          setSecili(k.ulkeler);
          setAgirlik({ ...VARSAYILAN_AGIRLIK, ...k.agirliklar });
        } else {
          setSecili(us.filter((u) => !bolgeler.size || bolgeler.has(u.bolge)).filter((u) => VARSAYILAN_ULKELER.includes(u.ulke)).map((u) => u.ulke));
        }
        if (a) setTab("sira");
      })
      .catch((e) => setError(`API'ye ulaşılamadı (${e instanceof Error ? e.message : e}). API penceresi açık mı? Açıksa "Şimdi tazele"ye basın.`))
      .finally(() => setBusy(""));
  }, []);

  const hesapla = useCallback(async (nabizId: string | null, kaydet: boolean) => {
    if (!analiz || !secili.length) return;
    setBusy("sira");
    setError(null);
    try {
      const s = await siralama({
        bolgeler: analiz.bolgeler, ulkeler: secili, agirliklar: agirlik, urun_adi: analiz.urun_adi, nabiz_id: nabizId,
        birim_maliyet_usd: analiz.birim_maliyet_usd ?? null, firma,
      });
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
  }, [analiz, secili, agirlik, firma]);

  // Kayıtlı strateji varsa kendi görüntüsüyle açılır (değişiklikler bant olarak gelir); yoksa güncel veriyle üretilir
  const kayitId = kayit?.nabiz_id ?? null;
  useEffect(() => {
    if (busy === "nabiz" || !analiz || !nabiz) return;
    hesapla(kayitId, true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nabiz?.id, analiz, secili.join(","), JSON.stringify(agirlik), JSON.stringify(firma)]);

  async function tazele() {
    setBusy("tazele");
    setError(null);
    try {
      // Sayfa açılırken API kapalıysa ülke listesi boş kalır: tazelerken onu da yeniden yükle
      const [n, us] = await Promise.all([tazeleNabiz(), ulkeler.length ? Promise.resolve(ulkeler) : fetchUlkeler()]);
      if (!ulkeler.length) {
        setUlkeler(us);
        const bs = new Set((analiz?.bolgeler ?? []).map((b) => b.bolge));
        if (!secili.length) setSecili(us.filter((u) => !bs.size || bs.has(u.bolge)).filter((u) => VARSAYILAN_ULKELER.includes(u.ulke)).map((u) => u.ulke));
      }
      setNabiz(n);
    } catch (e) { setError(`API'ye ulaşılamadı (${e instanceof Error ? e.message : e}). API penceresinin açık olduğunu kontrol edin.`); } finally { setBusy(""); }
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
  // Mesaj ve iş birlikleri: giriş dalgalarındaki ülkeler (sırasıyla); dalga yoksa ilk üç ülke
  const hedefUlkeler = sonuc
    ? (sonuc.dalgalar.length ? sonuc.dalgalar.flatMap((d) => d.ulkeler.map((x) => x.ulke)) : sonuc.ulkeler.slice(0, 3).map((x) => x.ulke))
    : [];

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
          <TabsTrigger value="reklam" disabled={!analiz}>3 · Mesaj ve reklam</TabsTrigger>
          <TabsTrigger value="kanal" disabled={!analiz}>4 · Kanallar ve bütçe</TabsTrigger>
          <TabsTrigger value="ortak" disabled={!analiz}>5 · İş birlikleri</TabsTrigger>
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
                  <CardTitle>Firma bilgisi</CardTitle>
                  <CardDescription>Net kâr, giriş sırası ve kanal bütçesi bu bilgilere göre hesaplanır. Bir kez girilir, tarayıcıda saklanır.
                    {!analiz.birim_maliyet_usd && " Birim maliyet bulunamadı: ülke bazında net kâr için tekli ürün analizini yeniden çalıştırın."}</CardDescription>
                </CardHeader>
                <CardContent><FirmaFormu f={firma} set={setFirma} /></CardContent>
              </Card>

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
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                    {Object.keys(AGIRLIK_AD).map((k) => (
                      <label key={k} className="grid gap-1 text-xs">
                        <span className="flex justify-between"><span>{AGIRLIK_AD[k]}</span><b className="tabular-nums">{agirlik[k]}</b></span>
                        <input type="range" min={0} max={60} step={5} value={agirlik[k] ?? 0}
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

              {sonuc && sonuc.dalgalar.length > 0 && (
                <Card>
                  <CardHeader>
                    <CardTitle>Giriş sırası</CardTitle>
                    <CardDescription>Önce 1-2 ülkede küçük bütçeyle test, sonuç iyiyse sonraki dalga. Tarihler büyük indirim haftalarından kaçınır.</CardDescription>
                  </CardHeader>
                  <CardContent><DalgaGorunumu dalgalar={sonuc.dalgalar} notlar={sonuc.dalga_notlari} /></CardContent>
                </Card>
              )}

              {sonuc && (
                <Card>
                  <CardHeader><CardTitle className="text-base">Nasıl hesaplandı</CardTitle></CardHeader>
                  <CardContent><ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">{sonuc.yontem.map((y) => <li key={y}>{y}</li>)}</ul></CardContent>
                </Card>
              )}
            </>
          )}
        </TabsContent>

        <TabsContent value="reklam" className="grid gap-4">
          {analiz && sonuc ? <MesajReklam analiz={analiz} ulkeKodlari={hedefUlkeler} ulkeler={ulkeler} nabizId={sonuc.nabiz_id} />
            : <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" />Hesaplanıyor…</p>}
        </TabsContent>

        <TabsContent value="ortak" className="grid gap-4">
          {sonuc ? <IsBirlikleri ulkeKodlari={hedefUlkeler} model={firma.satis_modeli} />
            : <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" />Hesaplanıyor…</p>}
        </TabsContent>

        <TabsContent value="kanal" className="grid gap-4">
          {!sonuc ? (
            <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" />Hesaplanıyor…</p>
          ) : sonuc.kanal_planlari.length === 0 ? (
            <Card><CardContent className="p-6 text-sm">Kanal planı için &quot;2 · Nereden başlamalı&quot; sekmesindeki firma bilgisini doldurun.
              {sonuc.dalga_notlari.map((n) => <div key={n} className="mt-1 text-muted-foreground">{n}</div>)}</CardContent></Card>
          ) : (
            <>
              <p className="text-sm text-muted-foreground">
                1. dalga ülkeleri için ilk 4 haftanın bütçesi. Satış modeli: {MODEL_AD[firma.satis_modeli]}. Kitle büyüklükleri kaynaklı ve tarihli; tıklama ve satın alma oranları kural varsayımı, sonuçlar aralık olarak verilir.
              </p>
              {sonuc.kanal_planlari.map((k) => <KanalKarti key={k.ulke} k={k} />)}
            </>
          )}
        </TabsContent>
      </Tabs>
    </main>
  );
}
