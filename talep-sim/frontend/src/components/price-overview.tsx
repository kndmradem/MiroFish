"use client";

import type { EChartsOption } from "echarts";
import { ChevronDown } from "lucide-react";

import { VanWestendorpChart, ZONE_SOLID } from "@/components/price-chart";
import { PriceZones } from "@/components/price-zones";
import { Chart } from "@/components/ui/chart";
import { try_, type RegionPredictionResult } from "@/lib/api";

const fmt = (v: string | number) => `$${Math.round(Number(v)).toLocaleString("tr-TR")}`;

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="grid grid-rows-[1rem_2rem_1rem] gap-1 rounded-lg border bg-card px-4 py-3">
      <span className="truncate text-xs text-muted-foreground">{label}</span>
      <span className="text-2xl leading-8 font-semibold tracking-tight whitespace-nowrap tabular-nums">{value}</span>
      <span className="truncate text-xs text-muted-foreground">{sub ?? " "}</span>
    </div>
  );
}

/**
 * Fiyat sekmesinin sade görünümü: 3 ana rakam, tek eğri (fiyatı "makul" bulan ajan payı),
 * fiyat cetveli. Van Westendorp'un 4 eğrisi ve ajan kararları "Ayrıntılı analiz" altında.
 * Makul bulan payı = 100 - "çok ucuz" - "çok pahalı" (ajan cevaplarından).
 */
export function PriceOverview({ row }: { row: RegionPredictionResult }) {
  const vw = row.van_westendorp;
  const rec = Number(row.optimal_sale_price);
  const zones = vw.zones ?? [];
  const ideal = zones.find((z) => z.key === "ideal");
  const rate = row.local_currency === "TRY" ? row.fx_rate : null;

  const pts = vw.curve.map((p) => [Number(p.price), Math.max(0, Math.round((1 - p.too_cheap - p.too_expensive) * 100))] as [number, number]);
  // Grafiği anlamlı bölgeye kırp: makul bulanın olduğu aralık + biraz pay
  const live = pts.filter(([, v]) => v > 0);
  const lo = live.length ? live[0][0] : pts[0][0];
  const hi = live.length ? live[live.length - 1][0] : pts[pts.length - 1][0];
  const pad = (hi - lo) * 0.15;
  const xMin = Math.max(0, Math.floor((lo - pad) / 5) * 5);
  const xMax = Math.ceil((hi + pad) / 5) * 5;
  const accAtRec = pts.reduce((best, p) => (Math.abs(p[0] - rec) < Math.abs(best[0] - rec) ? p : best), pts[0])[1];

  const option: EChartsOption = {
    grid: { left: 44, right: 20, top: 36, bottom: 36 },
    tooltip: {
      trigger: "axis",
      formatter: (ps) => {
        const p = (Array.isArray(ps) ? ps[0] : ps) as unknown as { value: [number, number] };
        return `<b>${fmt(p.value[0])}</b><br/>Makul bulan: %${p.value[1]}`;
      },
    },
    xAxis: { type: "value", min: xMin, max: xMax, axisLabel: { formatter: (v: number) => `$${v}`, hideOverlap: true } },
    yAxis: { type: "value", min: 0, max: 100, interval: 25, axisLabel: { formatter: "%{value}" } },
    series: [{
      type: "line",
      smooth: 0.35,
      showSymbol: false,
      data: pts.filter(([x]) => x >= xMin && x <= xMax),
      lineStyle: { width: 3, color: "#6366f1" },
      itemStyle: { color: "#6366f1" },
      areaStyle: {
        color: { type: "linear", x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: "rgba(99,102,241,0.30)" }, { offset: 1, color: "rgba(99,102,241,0.02)" }] },
      },
      markArea: ideal ? {
        silent: true,
        itemStyle: { color: "rgba(34,197,94,0.12)" },
        label: { show: true, position: "insideBottom", color: "#16a34a", fontSize: 11, fontWeight: 600, distance: 8 },
        data: [[{ name: "İdeal bölge", xAxis: Number(ideal.low) }, { xAxis: ideal.high == null ? xMax : Number(ideal.high) }]],
      } : undefined,
      markLine: {
        symbol: "none",
        silent: true,
        lineStyle: { color: "#10b981", width: 2, type: "solid" },
        label: {
          formatter: `Önerilen ${fmt(rec)}`, position: "end", color: "#fff", backgroundColor: "#10b981",
          padding: [3, 8], borderRadius: 6, fontSize: 11, fontWeight: 600,
        },
        data: [{ xAxis: rec }],
      },
    }],
  };

  // Fiyat cetveli: bölgeler grafikteki aralıkta orantılı genişlikte
  const span = xMax - xMin || 1;
  const segs = zones.map((z) => {
    const a = Math.max(xMin, Number(z.low));
    const b = z.high == null ? xMax : Math.min(xMax, Number(z.high));
    return { ...z, w: Math.max(0, ((b - a) / span) * 100) };
  }).filter((z) => z.w > 0);
  const recPos = Math.min(100, Math.max(0, ((rec - xMin) / span) * 100));

  return (
    <div className="grid gap-5">
      <div className="grid gap-3 sm:grid-cols-3">
        <Stat label="Önerilen fiyat" value={fmt(rec)} sub={rate ? try_(rec * rate) : `Makul bulan ajan payı %${accAtRec}`} />
        <Stat label="Kabul edilen aralık" value={`${fmt(vw.acceptable_range_low)} – ${fmt(vw.acceptable_range_high)}`} sub="Bu aralığın dışında alıcı hızla azalır" />
        <Stat label="İdeal bölge" value={ideal ? `${fmt(ideal.low)} – ${ideal.high == null ? "+" : fmt(ideal.high)}` : "–"} sub="En az direnç gören fiyatlar" />
      </div>

      <div className="grid gap-1">
        <p className="text-sm font-medium">Fiyata göre “makul” bulan ajan payı</p>
        <Chart option={option} style={{ height: 300 }} notMerge />
      </div>

      {segs.length > 0 && (
        <div className="grid gap-2">
          <div className="relative pt-6">
            <div className="absolute top-0 -translate-x-1/2 text-[11px] font-semibold whitespace-nowrap text-emerald-600" style={{ left: `${recPos}%` }}>
              ▼ {fmt(rec)}
            </div>
            <div className="flex h-3 overflow-hidden rounded-full">
              {segs.map((z) => <div key={z.key} style={{ width: `${z.w}%`, background: ZONE_SOLID[z.key], opacity: z.key === "ideal" ? 1 : 0.55 }} />)}
            </div>
          </div>
          <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted-foreground">
            {zones.map((z) => (
              <span key={z.key} className="inline-flex items-center gap-1.5">
                <span className="size-2 rounded-full" style={{ background: ZONE_SOLID[z.key] }} />
                <span className={z.key === "ideal" ? "font-medium text-foreground" : ""}>{z.label}</span>
                <span className="tabular-nums">{z.high == null ? `${fmt(z.low)}+` : `${fmt(z.low)}–${fmt(z.high)}`}</span>
              </span>
            ))}
          </div>
        </div>
      )}

      {vw.quality && vw.quality !== "high" && (
        <p className="text-xs text-muted-foreground">
          {vw.quality === "low" ? "Düşük örneklem: " : "Orta örneklem: "}{vw.quality_note} Sınırları yaklaşık aralık olarak okuyun.
        </p>
      )}
      <p className="text-xs text-muted-foreground">Kaynak: ajan cevapları (Van Westendorp fiyat soruları).</p>

      <details className="group rounded-lg border">
        <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3 text-sm font-medium">
          Ayrıntılı analiz: 4 fiyat eğrisi ve ajanların basamak kararları
          <ChevronDown className="size-4 text-muted-foreground transition-transform group-open:rotate-180" />
        </summary>
        <div className="grid gap-4 border-t p-4">
          <VanWestendorpChart result={row} />
          <PriceZones row={row} showZones={false} />
        </div>
      </details>
    </div>
  );
}
