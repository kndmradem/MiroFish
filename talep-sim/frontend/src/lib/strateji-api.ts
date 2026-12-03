import type { PredictionResponse } from "@/lib/api";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** Dayanak: A resmi veri API'si, W web kaynağı, S simülasyon, K kural varsayımı, L LLM tahmini */
export type Dayanak = "A" | "W" | "S" | "K" | "L";

export interface Ulke {
  ulke: string;
  ad: string;
  bolge: string;
  para_birimi: string;
  giris_kolayligi: number;
  giris_gerekce: string;
  giris_dogrulandi: boolean;
}

export interface Gosterge {
  ulke: string;
  gosterge: "kur_try" | "enflasyon" | "enflasyon_giyim" | "tuketici_guveni" | string;
  ad: string;
  birim: string;
  deger: number;
  donem: string;
  dayanak: Dayanak;
  kaynak_adi: string;
  kaynak_url: string;
  yayin_tarihi?: string | null;
  tahmini: boolean;
  gecmis: [string, number][];
  not_: string;
  alt: string;
  onceki_goruntuden: boolean;
  durum: "taze" | "bayat";
  yas_gun?: number | null;
}

export interface Nabiz {
  id: string;
  olusturma: string;
  kur_tarihi?: string | null;
  kurlar: Record<string, number>;
  gostergeler: Gosterge[];
  hatalar: string[];
}

export interface Bilesen {
  anahtar: "talep" | "kar" | "ivme" | "giris";
  ad: string;
  puan: number | null;
  dayanak: Dayanak[];
  aciklama: string;
  veri_yok: boolean;
  bayat: boolean;
}

export interface UlkePuani {
  ulke: string;
  ad: string;
  bolge: string;
  puan: number;
  sira: number;
  bilesenler: Bilesen[];
  ilk_sira_orani: number;
  sira_araligi: [number, number];
  uyarilar: string[];
}

export interface Degisiklik {
  ulke: string;
  gosterge: string;
  eski: number | null;
  yeni: number | null;
  tetik: boolean;
  cumle: string;
}

export interface SiralamaSonucu {
  urun_adi: string;
  nabiz_id: string | null;
  nabiz_tarihi: string | null;
  agirliklar: Record<string, number>;
  ulkeler: UlkePuani[];
  saglamlik: string;
  saglamlik_durumu: "saglam" | "kirilgan" | "belirsiz" | "yok";
  deneme: number;
  yontem: string[];
  degisiklikler: Degisiklik[];
  guncellenmeli: boolean;
}

export interface BolgeSonucu {
  bolge: string;
  talep_skoru: number;
  fiyat_usd?: number | null;
  marj_pct?: number | null;
}

/** Tekli ürün ekranındaki son analizin özeti (pazara giriş ekranı bunu kullanır). */
export interface SonAnaliz {
  urun_adi: string;
  zaman: string;
  bolgeler: BolgeSonucu[];
}

async function j<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let d = `${res.status}`;
    try { d = (await res.json()).detail ?? d; } catch { /* yok say */ }
    throw new Error(typeof d === "string" ? d : JSON.stringify(d));
  }
  return res.json();
}

export const fetchNabiz = () => fetch(`${API_URL}/api/strateji/nabiz`).then((r) => j<Nabiz>(r));
export const tazeleNabiz = () => fetch(`${API_URL}/api/strateji/nabiz/tazele`, { method: "POST" }).then((r) => j<Nabiz>(r));
export const fetchUlkeler = () => fetch(`${API_URL}/api/strateji/ulkeler`).then((r) => j<Ulke[]>(r));
export const siralama = (body: {
  bolgeler: BolgeSonucu[]; ulkeler?: string[]; agirliklar?: Record<string, number>;
  urun_adi?: string; nabiz_id?: string | null;
}) => fetch(`${API_URL}/api/strateji/siralama`, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
}).then((r) => j<SiralamaSonucu>(r));

const SON_KEY = "mw-son-analiz";
const STRATEJI_KEY = "mw-strateji";

export function sonAnaliziKaydet(res: PredictionResponse, urunAdi: string) {
  const a: SonAnaliz = {
    urun_adi: urunAdi || String(res.product_card?.product_name ?? "Ürün"),
    zaman: new Date().toISOString(),
    bolgeler: res.regional_breakdown.map((r) => ({
      bolge: r.region, talep_skoru: r.demand_score_100,
      fiyat_usd: Number(r.optimal_sale_price) || null, marj_pct: r.estimated_margin_percentage,
    })),
  };
  try { localStorage.setItem(SON_KEY, JSON.stringify(a)); } catch { /* yok say */ }
}

export function sonAnaliz(): SonAnaliz | null {
  try { const s = localStorage.getItem(SON_KEY); return s ? JSON.parse(s) : null; } catch { return null; }
}

/** Kaydedilmiş strateji: hangi ürün için, hangi piyasa nabzıyla, hangi ülkeler ve ağırlıklarla üretildi. */
export interface KayitliStrateji { urun_adi: string; nabiz_id: string; ulkeler: string[]; agirliklar: Record<string, number>; }

export function kayitliStrateji(): KayitliStrateji | null {
  try { const s = localStorage.getItem(STRATEJI_KEY); return s ? JSON.parse(s) : null; } catch { return null; }
}
export function stratejiKaydet(k: KayitliStrateji) {
  try { localStorage.setItem(STRATEJI_KEY, JSON.stringify(k)); } catch { /* yok say */ }
}
