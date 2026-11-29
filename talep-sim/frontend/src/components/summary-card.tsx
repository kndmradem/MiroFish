"use client";

import { Info, Printer } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { PredictionResponse } from "@/lib/api";
import { usd } from "@/lib/api";

const n = (v: number) => v.toLocaleString("tr-TR");
const ENGINE_LABEL: Record<string, string> = {
  mock: "mock (örnek)",
  panel: "persona paneli (yerel model)",
  mirofish: "MiroFish ajan simülasyonu",
};

/** Panel motorunda verinin tarihi ve eskime uyarıları: sonuç, ancak bu verinin güncelliği kadar doğrudur. */
function DataBasisNote({ result }: { result: PredictionResponse }) {
  const rows = result.regional_breakdown.filter((r) => r.data_basis);
  if (rows.length === 0) return null;
  const warnings = Array.from(new Set(rows.flatMap((r) => r.data_basis!.freshness_warnings)));
  return (
    <div className="rounded-lg border p-3 text-xs">
      <b>Veri dayanağı:</b>{" "}
      {rows.map((r) => {
        const b = r.data_basis!;
        const cal = b.calibration.n_obs ? `kalibre (${b.calibration.n_obs} gözlem)` : "kalibre edilmedi";
        return (
          <span key={r.region} className="mr-3 inline-block">
            <span className="font-mono">{r.region}</span>: persona {b.persona_version} ({b.persona_as_of}), bağlam{" "}
            {b.context_as_of ? `${b.context_as_of} itibarıyla` : "yok"}, {cal}
          </span>
        );
      })}
      {warnings.length > 0 && (
        <ul className="mt-1 list-disc pl-4 text-amber-700">
          {warnings.map((w) => <li key={w}>{w}</li>)}
        </ul>
      )}
    </div>
  );
}

/** Müşteriye sunulabilir tek sayfalık özet; "Yazdır / PDF" ile kaydedilir. */
export function SummaryCard({ result, productName }: { result: PredictionResponse; productName: string }) {
  return (
    <section className="print-summary grid gap-4 rounded-xl border bg-card p-5 text-sm shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold">Yönetici özeti: {productName}</h2>
          <p className="text-xs text-muted-foreground">
            {result.brand_profile ? `Marka: ${result.brand_profile.name}. ` : ""}Motor: {ENGINE_LABEL[result.engine] ?? result.engine} ·
            toplam üretim {n(result.total_produced_qty)} adet
          </p>
        </div>
        <Button type="button" variant="outline" size="sm" className="no-print" onClick={() => window.print()}><Printer />Yazdır / PDF</Button>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-[13px]">
          <thead>
            <tr className="border-b text-left text-xs text-muted-foreground [&>th]:pb-2 [&>th]:pr-3 [&>th]:font-medium [&>th]:whitespace-nowrap">
              <th className="py-1">Bölge</th><th>Talep</th><th>Önerilen fiyat</th><th>Kabul aralığı</th><th>Üretim</th>
              <th>120g satış (aralık)</th><th>İade</th><th>Net marj</th><th>Önerilen kampanya</th><th>Güven</th>
            </tr>
          </thead>
          <tbody>
            {result.regional_breakdown.map((r) => {
              const f = r.forecast?.milestones[3];
              const camp = r.campaigns?.find((c) => c.recommended);
              return (
                <tr key={r.region} className="border-b align-top last:border-0 [&>td]:py-2 [&>td]:pr-3 [&>td]:whitespace-nowrap [&>td:nth-last-child(-n+2)]:whitespace-normal">
                  <td className="font-semibold">{r.region}</td>
                  <td>{r.demand_score_100}/100</td>
                  <td className="font-medium">{usd(r.optimal_sale_price)}</td>
                  <td>{usd(r.van_westendorp.acceptable_range_low)}-{usd(r.van_westendorp.acceptable_range_high)}</td>
                  <td>{n(r.recommended_production_qty)}</td>
                  <td>{f ? `${n(f.units)} (${n(f.units_low)}-${n(f.units_high)})` : "-"}</td>
                  <td>{r.returns ? `%${r.returns.rate_pct} (${r.returns.low_pct}-${r.returns.high_pct})` : "-"}</td>
                  <td>{r.returns ? `%${r.returns.net_margin_pct}` : `%${r.estimated_margin_percentage}`}</td>
                  <td>{camp ? camp.goal_label : "-"}</td>
                  <td>{r.confidence?.level ?? "-"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <DataBasisNote result={result} />
      {result.failed_regions.length > 0 && (
        <p className="text-xs text-amber-700">Hesaplanamayan bölgeler: {result.failed_regions.map((f) => f.region).join(", ")}.</p>
      )}
      <p className="flex gap-2 rounded-lg bg-secondary p-3 text-xs leading-relaxed text-muted-foreground">
        <Info className="mt-0.5 size-4 shrink-0" />
        <span><b className="text-foreground">Not:</b> {result.disclaimer ?? "Bu çıktılar model tabanlı tahmindir, ölçülmüş satış verisi değildir."} Talep skoru ve fiyat
        kabulü ajan cevaplarından; kitle büyüklüğü, dönüşüm, iade katsayıları, kampanya etkileri ve mevsim uyumu kural varsayımlarından gelir.</span>
      </p>
    </section>
  );
}
