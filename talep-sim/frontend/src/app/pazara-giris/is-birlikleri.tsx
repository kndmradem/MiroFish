"use client";

import { useEffect, useState } from "react";
import { ExternalLink, Link2, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { type Ortak, type OrtakSonucu, fetchOrtaklar, ortakLinkKontrol } from "@/lib/strateji-api";
import { BAYRAK, tarihTR } from "./ui";

const DURUM: Record<Ortak["durum"], { ad: string; cls: string }> = {
  kaynakli: { ad: "Kaynaklı", cls: "bg-[#dcfce7] text-[#166534] dark:bg-[#166534] dark:text-[#dcfce7]" },
  oneri: { ad: "Öneri (kaynak yok)", cls: "bg-[#f3f4f6] text-[#374151] dark:bg-[#4b5563] dark:text-[#f3f4f6]" },
  link_bozuk: { ad: "Link bozuk", cls: "bg-[#ffe4e6] text-[#9f1239] dark:bg-[#881337] dark:text-[#ffe4e6]" },
};

function OrtakKarti({ o }: { o: Ortak }) {
  return (
    <Card className={cn("gap-0 py-3", !o.uygun && "opacity-70")}>
      <CardContent className="grid gap-1 px-4 text-sm">
        <div className="flex flex-wrap items-center gap-1.5">
          <b>{o.ad}</b>
          <span className="rounded bg-secondary px-1.5 py-px text-[10px]">{o.tur_ad}</span>
          <span className={cn("rounded px-1.5 py-px text-[10px] font-semibold", DURUM[o.durum].cls)}>{DURUM[o.durum].ad}</span>
          <span className="ml-auto text-xs text-muted-foreground">{o.ulkeler.map((u) => BAYRAK[u] ?? u).join(" ")}</span>
        </div>
        <div>{o.aciklama}</div>
        <div className="text-xs"><b>İlk adım:</b> {o.nasil_baslanir}</div>
        {!o.uygun && <div className="text-xs text-muted-foreground">Seçtiğiniz satış modeline doğrudan uymuyor ({o.modeller.join(", ")}).</div>}
        <div className="flex flex-wrap items-center gap-1 text-[11px] text-muted-foreground">
          {o.kaynak_url ? (
            <a href={o.kaynak_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-primary hover:underline">
              {o.kaynak_adi || "kaynak"}<ExternalLink className="size-3" />
            </a>
          ) : <span>Kaynak bağlantısı yok</span>}
          {o.kontrol_tarihi && <span>· kontrol {tarihTR(o.kontrol_tarihi)}</span>}
          {o.not_ && <span>· {o.not_}</span>}
        </div>
        {o.uyari && <div className="text-xs text-[#b45309] dark:text-[#fcd34d]">{o.uyari}</div>}
      </CardContent>
    </Card>
  );
}

/** S4: kaynaklı iş birliği adayları; bağlantılar istenince canlı kontrol edilir. */
export function IsBirlikleri({ ulkeKodlari, model }: { ulkeKodlari: string[]; model: string }) {
  const [s, setS] = useState<OrtakSonucu | null>(null);
  const [busy, setBusy] = useState(false);
  const [hata, setHata] = useState<string | null>(null);
  const anahtar = ulkeKodlari.join(",");

  useEffect(() => {
    if (!ulkeKodlari.length) return;
    fetchOrtaklar(ulkeKodlari, model).then(setS).catch((e) => setHata(e instanceof Error ? e.message : String(e)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [anahtar, model]);

  async function kontrol() {
    setBusy(true);
    try { setS(await ortakLinkKontrol(ulkeKodlari, model)); } catch (e) { setHata(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
        <span>Giriş sırasındaki ülkeler için pazaryeri, toptan platformu, fuar ve destek adayları. Satış modelinize uyanlar üstte.
          {s?.link_kontrol && <> Bağlantılar {tarihTR(s.link_kontrol)} tarihinde kontrol edildi.</>}</span>
        <Button variant="outline" size="sm" className="ml-auto" onClick={kontrol} disabled={busy || !s}>
          {busy ? <Loader2 className="animate-spin" /> : <Link2 />}Bağlantıları şimdi kontrol et
        </Button>
      </div>
      {hata && <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">{hata}</p>}
      {s && s.eksik_ulkeler.length > 0 && (
        <p className="rounded-lg bg-[#fffbeb] p-3 text-xs text-[#92400e] dark:bg-[#451a03] dark:text-[#fef3c7]">
          Kaynaklı aday bulunamayan ülkeler: {s.eksik_ulkeler.map((u) => `${BAYRAK[u] ?? ""} ${u}`).join(", ")}. Bu ülkeler için aday eklenmeli.
        </p>
      )}
      <div className="grid gap-3 md:grid-cols-2">{s?.ortaklar.map((o) => <OrtakKarti key={o.ad + o.tur} o={o} />)}</div>
      {s && <ul className="list-disc pl-5 text-[11px] text-muted-foreground">{s.notlar.map((n) => <li key={n}>{n}</li>)}</ul>}
    </div>
  );
}
