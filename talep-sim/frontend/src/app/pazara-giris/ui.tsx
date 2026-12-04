"use client";

import { cn } from "@/lib/utils";
import type { Dayanak } from "@/lib/strateji-api";

export const DAYANAK: Record<Dayanak, { ad: string; cls: string }> = {
  A: { ad: "resmi veri API'si", cls: "bg-[#dbeafe] text-[#1e40af] dark:bg-[#1e3a8a] dark:text-[#dbeafe]" },
  W: { ad: "web kaynağı", cls: "bg-[#e0e7ff] text-[#3730a3] dark:bg-[#3730a3] dark:text-[#e0e7ff]" },
  S: { ad: "simülasyon", cls: "bg-[#dcfce7] text-[#166534] dark:bg-[#166534] dark:text-[#dcfce7]" },
  K: { ad: "kural varsayımı", cls: "bg-[#f3f4f6] text-[#374151] dark:bg-[#4b5563] dark:text-[#f3f4f6]" },
  L: { ad: "LLM tahmini", cls: "bg-[#fae8ff] text-[#86198f] dark:bg-[#86198f] dark:text-[#fae8ff]" },
};

export function Etiket({ d }: { d: Dayanak }) {
  return <span title={DAYANAK[d].ad} className={cn("rounded px-1.5 py-px text-[10px] font-bold", DAYANAK[d].cls)}>{d}</span>;
}

export const BAYRAK: Record<string, string> = {
  DE: "🇩🇪", NL: "🇳🇱", FR: "🇫🇷", IT: "🇮🇹", ES: "🇪🇸", PL: "🇵🇱", AT: "🇦🇹", BE: "🇧🇪", AE: "🇦🇪", SA: "🇸🇦", QA: "🇶🇦",
  KZ: "🇰🇿", AZ: "🇦🇿", UZ: "🇺🇿", US: "🇺🇸", TR: "🇹🇷",
};
export const tarihTR = (s?: string | null) => {
  if (!s) return "—";
  const d = new Date(s.length === 7 ? `${s}-01` : s);
  if (isNaN(d.getTime())) return s;
  return s.length === 7
    ? d.toLocaleDateString("tr-TR", { month: "long", year: "numeric" })
    : d.toLocaleDateString("tr-TR", { day: "numeric", month: "short", year: "numeric" });
};
export const sayi = (v: number, b = 1) => v.toLocaleString("tr-TR", { minimumFractionDigits: b, maximumFractionDigits: b });
