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

  // Fiyat cetveli: uçlardaki "çok ucuz / çok pahalı" sabit kısa, ortadaki üç bölge kendi genişliğiyle (en az %14)
  const byKey = Object.fromEntries(zones.map((z) => [z.key, z]));
  const mid = ["cheap", "ideal", "expensive"].map((k) => byKey[k]).filter(Boolean);
  const midSpan = mid.reduce((a, z) => a + (Number(z.high ?? z.low) - Number(z.low)), 0) || 1;
  let raw = mid.map((z) => Math.max(14, ((Number(z.high ?? z.low) - Number(z.low)) / midSpan) * 70));
  const scale = 70 / raw.reduce((a, b) => a + b, 0);
  raw = raw.map((w) => w * scale);
  const segs = zones.map((z) => ({ ...z, w: z.key === "too_cheap" || z.key === "too_expensive" ? 15 : raw[mid.indexOf(z)] ?? 0 }));
  let acc = 0;
  let recPos = 50;
  for (const z of segs) {
    const lo = Number(z.low), hi = z.high == null ? lo * 1.3 : Number(z.high);
    if (rec >= lo && (z.high == null || rec <= hi)) {
      const f = hi > lo ? Math.min(1, Math.max(0, (rec - lo) / (hi - lo))) : 0.5;
      recPos = acc + f * z.w;
      break;
    }
    acc += z.w;
  }
  const recZone = zones.find((z) => rec >= Number(z.low) && (z.high == null || rec <= Number(z.high)));
  const cheapEdge = byKey["too_cheap"]?.high;
  const dearEdge = byKey["too_expensive"]?.low;

  return (
    <div className="grid gap-5">
      <div className="grid gap-3 sm:grid-cols-3">
        <Stat label="Önerilen fiyat" value={fmt(rec)} sub={rate ? try_(rec * rate) : recZone ? recZone.label : undefined} />
        <Stat label="Kabul edilen aralık" value={`${fmt(vw.acceptable_range_low)} – ${fmt(vw.acceptable_range_high)}`} sub="Bu aralığın dışında alıcı hızla azalır" />
        <Stat label="İdeal bölge" value={ideal ? `${fmt(ideal.low)} – ${ideal.high == null ? "+" : fmt(ideal.high)}` : "–"} sub="En az direnç gören fiyatlar" />
      </div>

      {segs.length > 0 && (
        <div className="grid gap-2 rounded-xl border bg-surface/40 p-4">
          <p className="text-sm font-medium">Fiyat cetveli</p>
          <div className="relative pt-9">
            <div className="absolute top-0 flex -translate-x-1/2 flex-col items-center" style={{ left: `${recPos}%` }}>
              <span className="rounded-md bg-emerald-600 px-2 py-0.5 text-xs font-semibold whitespace-nowrap text-white shadow-sm">Önerilen {fmt(rec)}</span>
              <span className="h-3 w-0.5 bg-emerald-600" />
            </div>
            <div className="flex h-12 overflow-hidden rounded-lg border">
              {segs.map((z) => (
                <div key={z.key} className="grid place-items-center border-r px-1 text-center last:border-r-0"
                  style={{ width: `${z.w}%`, background: `color-mix(in oklch, ${ZONE_SOLID[z.key]} ${z.key === "ideal" ? 30 : 14}%, transparent)` }}>
                  <span className="text-xs leading-tight font-semibold whitespace-nowrap tabular-nums">
                    {z.key === "too_cheap" ? `< ${fmt(z.high ?? z.low)}` : z.high == null ? `> ${fmt(z.low)}` : `${fmt(z.low)}–${fmt(z.high)}`}
                  </span>
                </div>
              ))}
            </div>
            <div className="mt-1.5 flex">
              {segs.map((z) => (
                <span key={z.key} className={`px-1 text-center text-[11px] leading-tight ${z.key === "ideal" ? "font-semibold text-emerald-700" : "text-muted-foreground"}`}
                  style={{ width: `${z.w}%` }} title={z.description}>{z.label}</span>
              ))}
            </div>
          </div>
        </div>
      )}

      <ul className="grid gap-2 text-sm">
        {ideal && (
          <li className="flex gap-2"><span className="mt-1.5 size-2 shrink-0 rounded-full bg-emerald-500" />
            <span><b>{fmt(ideal.low)}–{ideal.high == null ? "+" : fmt(ideal.high)}</b> arası en az dirençle karşılaşır: müşteri ne ucuz ne pahalı bulur.</span></li>
        )}
        {cheapEdge != null && (
          <li className="flex gap-2"><span className="mt-1.5 size-2 shrink-0 rounded-full bg-slate-400" />
            <span><b>{fmt(cheapEdge)}</b> altında ürün fazla ucuz bulunur; müşteri kaliteden şüphelenir.</span></li>
        )}
        {dearEdge != null && (
          <li className="flex gap-2"><span className="mt-1.5 size-2 shrink-0 rounded-full bg-rose-500" />
            <span><b>{fmt(dearEdge)}</b> üstünde müşterilerin çoğu almaz.</span></li>
        )}
        <li className="flex gap-2"><span className="mt-1.5 size-2 shrink-0 rounded-full bg-indigo-500" />
          <span>Önerilen fiyat <b>{fmt(rec)}</b>{recZone ? <>, “{recZone.label.toLowerCase()}” bölgesinde: {recZone.description.charAt(0).toLowerCase() + recZone.description.slice(1)}</> : "."}{" "}
            Sistem kabul edilen aralık içinde en kârlı fiyatı seçer; bu fiyatı makul bulan ajan payı %{accAtRec}.</span></li>
      </ul>

      {vw.quality && vw.quality !== "high" && (
        <p className="text-xs text-muted-foreground">
          {vw.quality === "low" ? "Düşük örneklem: " : "Orta örneklem: "}{vw.quality_note} Sınırları yaklaşık aralık olarak okuyun.
        </p>
      )}
      <p className="text-xs text-muted-foreground">Kaynak: ajan cevapları (Van Westendorp fiyat soruları).</p>

      <details className="group rounded-lg border">
        <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3 text-sm font-medium">
          Ayrıntılı analiz: fiyat eğrileri ve ajanların basamak kararları
          <ChevronDown className="size-4 text-muted-foreground transition-transform group-open:rotate-180" />
        </summary>
        <div className="grid gap-4 border-t p-4">
          <div className="grid gap-1">
            <p className="text-sm font-medium">Fiyata göre “makul” bulan ajan payı</p>
            <Chart option={option} style={{ height: 280 }} notMerge />
          </div>
          <VanWestendorpChart result={row} />
          <PriceZones row={row} showZones={false} />
        </div>
      </details>
    </div>
  );
}
