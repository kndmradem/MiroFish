"use client";

import dynamic from "next/dynamic";
import type { EChartsReactProps } from "echarts-for-react";

/**
 * Tüm grafiklerin ortak görünümü (Mirror Worlds teması): aynı yazı tipi, yumuşak ızgara,
 * sade eksenler, kart görünümlü ipucu kutusu. Grafikler `<Chart option={...} />` ile çizilir.
 */
export const MW_THEME = {
  color: ["#4f46e5", "#0ea5a4", "#f59e0b", "#e11d48", "#64748b", "#8b5cf6", "#22c55e"],
  backgroundColor: "transparent",
  textStyle: { fontFamily: "var(--font-geist-sans), ui-sans-serif, system-ui, sans-serif", color: "#334155" },
  title: { textStyle: { color: "#0f172a", fontWeight: 600, fontSize: 14 } },
  legend: { icon: "roundRect", itemWidth: 12, itemHeight: 4, itemGap: 16, textStyle: { color: "#475569", fontSize: 12 } },
  tooltip: {
    backgroundColor: "rgba(255,255,255,0.98)",
    borderColor: "#e2e8f0",
    borderWidth: 1,
    padding: [8, 12],
    textStyle: { color: "#0f172a", fontSize: 12 },
    extraCssText: "border-radius:10px;box-shadow:0 8px 24px rgba(15,23,42,.08);",
    axisPointer: { lineStyle: { color: "#94a3b8", type: "dashed" }, crossStyle: { color: "#94a3b8" } },
  },
  categoryAxis: {
    axisLine: { show: true, lineStyle: { color: "#e2e8f0" } },
    axisTick: { show: false },
    axisLabel: { color: "#64748b", fontSize: 11 },
    splitLine: { show: false },
    nameTextStyle: { color: "#64748b", fontSize: 11 },
  },
  valueAxis: {
    axisLine: { show: false },
    axisTick: { show: false },
    axisLabel: { color: "#64748b", fontSize: 11 },
    splitLine: { show: true, lineStyle: { color: "#eef2f6" } },
    nameTextStyle: { color: "#64748b", fontSize: 11 },
  },
  line: { symbolSize: 6, lineStyle: { width: 2.5 } },
  bar: { itemStyle: { borderRadius: [4, 4, 0, 0] } },
};

const ReactECharts = dynamic(
  async () => {
    const [{ default: Comp }, echarts] = await Promise.all([import("echarts-for-react"), import("echarts")]);
    echarts.registerTheme("mw", MW_THEME);
    return Comp;
  },
  { ssr: false, loading: () => <div className="h-full min-h-40 animate-pulse rounded-lg bg-muted" /> },
);

export function Chart(props: EChartsReactProps) {
  return <ReactECharts theme="mw" {...props} />;
}
