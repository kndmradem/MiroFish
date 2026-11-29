"use client";

import { ArrowRight } from "lucide-react";

import { REGIONS, try_, usd, type PredictionResponse, type RegionCode } from "@/lib/api";
import { cn } from "@/lib/utils";

const n = (v: number) => v.toLocaleString("tr-TR");

function tone(score: number) {
  if (score >= 70) return { text: "text-emerald-600", bar: "bg-emerald-500", label: "Güçlü talep" };
  if (score >= 40) return { text: "text-amber-600", bar: "bg-amber-500", label: "Orta talep" };
  return { text: "text-rose-600", bar: "bg-rose-500", label: "Zayıf talep" };
}

const CONF_CLS: Record<string, string> = {
  yüksek: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  orta: "bg-amber-50 text-amber-700 ring-amber-200",
  düşük: "bg-slate-100 text-slate-600 ring-slate-200",
};

/** Kart içindeki tek ölçü satırı: etiket solda, değer sağda; tüm kartlarda aynı satır yüksekliği, değerler hep aynı hizada. */
function Metric({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="flex h-10 items-center justify-between gap-3 px-3">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="flex items-baseline gap-1.5 whitespace-nowrap tabular-nums">
        <span className="text-sm font-semibold">{value}</span>
        {sub && <span className="text-muted-foreground">{sub}</span>}
      </dd>
    </div>
  );
}

/** Sonucun ilk bakışı: her bölge için tek kart (talep, fiyat, adet, 120 gün satış). Karta tıklamak aşağıdaki ayrıntıları o bölgeye çevirir. */
export function RegionOverview({ result, active, onSelect }: {
  result: PredictionResponse; active: RegionCode | null; onSelect: (r: RegionCode) => void;
}) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {result.regional_breakdown.map((r) => {
        const t = tone(r.demand_score_100);
        const f = r.forecast?.milestones[3];
        const sel = r.region === active;
        return (
          <button key={r.region} type="button" onClick={() => onSelect(r.region)}
            className={cn("group grid gap-4 rounded-xl border bg-card p-4 text-left shadow-xs transition-all hover:border-primary/40 hover:shadow-md",
              sel && "border-primary ring-2 ring-primary/15")}>
            <div className="flex items-center justify-between gap-2">
              <span className="truncate text-sm font-medium">{REGIONS.find((x) => x.code === r.region)?.label ?? r.region}</span>
              {r.confidence && (
                <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset", CONF_CLS[r.confidence.level])}>
                  güven: {r.confidence.level}
                </span>
              )}
            </div>
            <div className="grid gap-2">
              <div className="flex items-baseline gap-2">
                <span className={cn("text-4xl font-semibold tracking-tight tabular-nums", t.text)}>{r.demand_score_100}</span>
                <span className="text-sm whitespace-nowrap text-muted-foreground">/ 100 · {t.label}</span>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-secondary">
                <div className={cn("h-full rounded-full transition-all duration-700", t.bar)} style={{ width: `${r.demand_score_100}%` }} />
              </div>
            </div>
            <dl className="grid divide-y rounded-lg border bg-surface/60 text-xs">
              <Metric label="Fiyat" value={usd(r.optimal_sale_price)} sub={r.local_price ? try_(r.local_price) : undefined} />
              <Metric label="Üretim" value={n(r.recommended_production_qty)} sub="adet" />
              <Metric label="120 gün satış" value={f ? n(f.units) : "–"} sub={f ? `(${n(f.units_low)}–${n(f.units_high)})` : undefined} />
            </dl>
            <span className={cn("inline-flex items-center gap-1 text-xs font-medium text-primary opacity-0 transition-opacity group-hover:opacity-100", sel && "opacity-100")}>
              {sel ? "Ayrıntılar bu bölge için gösteriliyor" : "Ayrıntıları bu bölge için göster"} <ArrowRight className="size-3" />
            </span>
          </button>
        );
      })}
    </div>
  );
}
