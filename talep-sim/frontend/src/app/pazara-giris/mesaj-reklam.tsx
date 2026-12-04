"use client";

import { useEffect, useState } from "react";
import { ChevronDown, ExternalLink, FlaskConical, Loader2, Trophy } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import {
  type MesajAcisi, type MesajPlani, type ReklamTestiSonucu, type SonAnaliz, type Ulke,
  kayitliTestler, mesajAcilari, reklamTesti, testKaydet,
} from "@/lib/strateji-api";
import { BAYRAK, Etiket, sayi, tarihTR } from "./ui";

function AciSatiri({ a }: { a: MesajAcisi }) {
  return (
    <div className="border-t py-2 first:border-t-0">
      <div className="text-sm font-semibold">{a.oncelik}. {a.baslik}</div>
      <div className="text-sm">{a.vaat}</div>
      <div className="text-xs text-muted-foreground">Görsel: {a.gorsel_yon}</div>
      {a.gerekce.map((g) => (
        <div key={g.metin} className="mt-0.5 flex flex-wrap items-center gap-1 text-[11px] text-muted-foreground">
          <span>Neden şimdi: {g.metin}</span>
          {g.dayanak.map((d) => <Etiket key={d} d={d} />)}
          {g.kaynak_url ? (
            <a href={g.kaynak_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-primary hover:underline">
              {g.kaynak_adi}<ExternalLink className="size-3" />
            </a>
          ) : g.kaynak_adi && <span>· {g.kaynak_adi}</span>}
          {g.tarih && <span>· {tarihTR(g.tarih)}</span>}
        </div>
      ))}
    </div>
  );
}

function TestSonucu({ t }: { t: ReklamTestiSonucu }) {
  const [acik, setAcik] = useState(false);
  const v = Object.fromEntries(t.varyantlar.map((x) => [x.id, x]));
  const kaz = t.kazanan ? v[t.kazanan] : null;
  return (
    <div className="grid gap-3">
      {kaz && (
        <div className="rounded-lg border border-[#86efac] bg-[#f0fdf4] p-3 dark:border-[#166534] dark:bg-[#052e16]">
          <div className="flex items-center gap-1.5 text-sm font-semibold"><Trophy className="size-4 text-[#16a34a]" />En iyi reklam: {kaz.id} · {kaz.aci_baslik}</div>
          <div className="mt-1 text-base font-semibold">&ldquo;{kaz.baslik}&rdquo;</div>
          <div className="text-sm">{kaz.metin}</div>
          <div className="text-xs text-muted-foreground">Türkçesi: {kaz.ceviri}</div>
          <p className="mt-2 text-sm">{t.saglamlik_cumlesi}</p>
          {t.en_dogru_kitle && <p className="mt-1 text-sm font-medium">{t.en_dogru_kitle}</p>}
        </div>
      )}

      {t.sonuclar.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-xs">
            <thead className="text-left text-muted-foreground">
              <tr><th className="py-1.5 pr-2 font-medium">Reklam</th><th className="pr-2 font-medium">Yazarın hedeflediği kitle</th>
                <th className="pr-2 font-medium">Satın alma (0-10)</th><th className="pr-2 font-medium">Tıklama</th><th className="pr-2 font-medium">Dikkat</th><th className="font-medium">En iyi seçen</th></tr>
            </thead>
            <tbody>
              {t.sonuclar.map((s, i) => {
                const x = v[s.id];
                return (
                  <tr key={s.id} className={cn("border-t align-top", i === 0 && "font-medium")}>
                    <td className="py-2 pr-2">
                      <div className="flex items-center gap-1"><b>{s.id}</b> · {x.aci_baslik}<Etiket d="L" /></div>
                      <div>&ldquo;{x.baslik}&rdquo; {x.metin}</div>
                      <div className="text-muted-foreground">{x.ceviri}</div>
                      {s.one_cikan_nedenler[0] && <div className="mt-0.5 text-muted-foreground">Ajanlar: &ldquo;{s.one_cikan_nedenler[0]}&rdquo;{s.one_cikan_nedenler.length > 2 && <> · en düşük puan veren: &ldquo;{s.one_cikan_nedenler[s.one_cikan_nedenler.length - 1]}&rdquo;</>}</div>}
                    </td>
                    <td className="pr-2 text-muted-foreground">{x.onerilen_kitle || "—"}</td>
                    <td className="pr-2">
                      <div className="flex items-center gap-1 tabular-nums"><b>{sayi(s.satin_alma)}</b><Etiket d="S" /></div>
                      <div className="relative mt-1 h-1.5 w-28 rounded-full bg-secondary">
                        <span className="absolute h-full rounded-full bg-primary/40" style={{ left: `${s.satin_alma_p10 * 10}%`, width: `${Math.max(2, (s.satin_alma_p90 - s.satin_alma_p10) * 10)}%` }} />
                        <span className="absolute -top-0.5 h-2.5 w-0.5 bg-primary" style={{ left: `${s.satin_alma * 10}%` }} />
                      </div>
                      <div className="text-[10px] text-muted-foreground">aralık {sayi(s.satin_alma_p10)}–{sayi(s.satin_alma_p90)}</div>
                    </td>
                    <td className="pr-2 tabular-nums">{sayi(s.tiklama)}</td>
                    <td className="pr-2 tabular-nums">{sayi(s.dikkat)}</td>
                    <td className="tabular-nums">%{sayi(s.tercih_orani * 100, 0)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {t.hedef_kitle.length > 0 && t.kazanan && (
        <div>
          <div className="mb-1 text-sm font-semibold">Reklam {t.kazanan} kime daha çok işliyor? <Etiket d="S" /></div>
          <div className="grid gap-1.5 sm:grid-cols-2 lg:grid-cols-3">
            {t.hedef_kitle.slice(0, 9).map((k) => (
              <div key={k.tur + k.grup} className="rounded-md border px-2.5 py-1.5 text-xs">
                <div className="font-medium">{k.grup}</div>
                <div className="text-muted-foreground">satın alma {sayi(k.satin_alma)}/10 · n={k.n}{k.tercih_ettigi !== t.kazanan && <b className="text-foreground"> · bu grup en çok Reklam {k.tercih_ettigi}&apos;yi beğendi ({sayi(k.tercih_puani)})</b>}</div>
              </div>
            ))}
          </div>
          <p className="mt-1 text-[11px] text-muted-foreground">n küçük gruplarda sonuç kırılgandır; n=1 olan grup tek kişinin görüşüdür.</p>
        </div>
      )}

      <ul className="list-disc pl-5 text-[11px] text-muted-foreground">
        {t.panel_notu.map((x) => <li key={x}>{x}</li>)}
        <li>Reklamlar her ajana farklı sırayla gösterildi (sıra etkisi dağıtıldı). Test tarihi {tarihTR(t.tarih)}.</li>
      </ul>
      {t.uyarilar.length > 0 && <p className="rounded-md bg-[#fffbeb] p-2 text-xs text-[#92400e] dark:bg-[#451a03] dark:text-[#fef3c7]">{t.uyarilar.join(" · ")}</p>}

      {t.cevaplar.length > 0 && (
        <div>
          <button type="button" onClick={() => setAcik(!acik)} className="flex items-center gap-1 text-xs font-medium text-primary">
            <ChevronDown className={cn("size-3.5 transition", acik && "rotate-180")} />Ajan cevapları ({t.cevaplar.length})
          </button>
          {acik && (
            <div className="mt-2 grid gap-1.5">
              {t.cevaplar.map((c) => (
                <div key={c.kisi + c.sira.join("")} className="rounded-md border px-2.5 py-1.5 text-xs">
                  <div className="font-medium">{c.kisi} · en iyi: {c.en_iyi}</div>
                  <div className="text-muted-foreground">
                    {c.sira.map((id) => `${id}: ${sayi(c.puanlar[id].satin_alma, 0)}/10 (${c.nedenler[id] || "-"})`).join(" · ")}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/** S3: ülke başına mesaj açıları (canlı veriden) + reklam varyantlarının panel ajanlarında testi. */
export function MesajReklam({ analiz, ulkeKodlari, ulkeler, nabizId }: {
  analiz: SonAnaliz; ulkeKodlari: string[]; ulkeler: Ulke[]; nabizId: string | null;
}) {
  const [planlar, setPlanlar] = useState<MesajPlani[]>([]);
  const [testler, setTestler] = useState<Record<string, ReklamTestiSonucu>>({});
  const [calisan, setCalisan] = useState<string | null>(null);
  const [hata, setHata] = useState<string | null>(null);
  const anahtar = ulkeKodlari.join(",");

  useEffect(() => { setTestler(kayitliTestler(analiz.urun_adi)); }, [analiz.urun_adi]);
  useEffect(() => {
    if (!ulkeKodlari.length) return;
    mesajAcilari({ ulkeler: ulkeKodlari, urun_ozeti: analiz.urun_ozeti, nabiz_id: nabizId })
      .then(setPlanlar).catch((e) => setHata(e instanceof Error ? e.message : String(e)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [anahtar, nabizId, analiz.urun_ozeti]);

  async function testEt(kod: string) {
    const u = ulkeler.find((x) => x.ulke === kod);
    const fiyat = analiz.bolgeler.find((b) => b.bolge === u?.bolge)?.fiyat_usd ?? null;
    setCalisan(kod);
    setHata(null);
    try {
      const t = await reklamTesti({ ulke: kod, urun_adi: analiz.urun_adi, urun_ozeti: analiz.urun_ozeti, fiyat_usd: fiyat,
        hedef_kitle: analiz.hedef_kitle ?? null, nabiz_id: nabizId });
      testKaydet(analiz.urun_adi, t);
      setTestler((o) => ({ ...o, [kod]: t }));
    } catch (e) {
      setHata(`${u?.ad ?? kod}: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setCalisan(null);
    }
  }

  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted-foreground">
        Mesaj açıları bugünkü piyasa verisinden ve perakende takviminden seçilir; her birinin yanında nedeni ve kaynağı yazar.
        &quot;Test et&quot; dediğinde yapay zekâ o ülkenin dilinde 4 farklı reklam yazar <Etiket d="L" />, ürünün hedef kitlesine göre kurulan
        ajan paneli her reklamı puanlar <Etiket d="S" />. En iyi reklam ve ona en çok karşılık veren kitle seçilir. Yerel modelde ülke başına birkaç dakika sürer.
      </p>
      {hata && <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">{hata}</p>}
      {planlar.map((p) => {
        const t = testler[p.ulke];
        return (
          <Card key={p.ulke}>
            <CardHeader>
              <CardTitle className="flex flex-wrap items-center gap-2 text-base">{BAYRAK[p.ulke]} {p.ad}
                <span className="text-xs font-normal text-muted-foreground">reklam dili: {p.diller.join(", ")}</span>
                <Button size="sm" className="ml-auto" onClick={() => testEt(p.ulke)} disabled={!!calisan}>
                  {calisan === p.ulke ? <Loader2 className="animate-spin" /> : <FlaskConical />}
                  {calisan === p.ulke ? "Ajanlar reklamları değerlendiriyor…" : t ? "Yeniden test et" : "4 reklam yaz ve ajanlarda test et"}
                </Button>
              </CardTitle>
              <CardDescription>Bugünkü verilere göre mesaj açıları (öncelik sırasıyla)</CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4">
              <div>{p.acilar.map((a) => <AciSatiri key={a.anahtar} a={a} />)}
                {p.uyarilar.map((x) => <p key={x} className="text-xs text-[#b45309] dark:text-[#fcd34d]">{x}</p>)}</div>
              {t && <div className="border-t pt-3"><TestSonucu t={t} /></div>}
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}
