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
  anahtar: "talep" | "kar" | "ivme" | "giris" | "zaman";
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
  net_kar?: NetKar | null;
}

export type SatisModeli = "pazaryeri" | "kendi_site" | "toptan";

export interface FirmaProfili {
  satis_modeli: SatisModeli;
  pazarlama_butcesi_usd: number;
  test_payi_pct: number;
  aylik_kapasite?: number | null;
  baslangic?: string | null;
}

export interface Kalem { ad: string; alt: number; ust: number; dayanak: Dayanak[]; not_: string; }

export interface NetKar {
  fiyat_usd: number;
  kalemler: Kalem[];
  kar_alt: number;
  kar_ust: number;
  marj_alt_pct: number;
  marj_ust_pct: number;
  model: string;
  uyarilar: string[];
}

export interface DalgaUlke { ulke: string; ad: string; giris_tarihi: string; neden: string[]; }
export interface Dalga { no: number; baslangic: string; ulkeler: DalgaUlke[]; kosul: string; }

export interface KanalSatiri {
  kanal: string;
  ad: string;
  butce_usd: number;
  erisim_milyon?: number | null;
  erisim_kaynak?: { ad: string; url: string; yayin: string; veri: string; not: string } | null;
  siparis_p10?: number | null;
  siparis_p50?: number | null;
  siparis_p90?: number | null;
  siparis_basi_maliyet_p50?: number | null;
  dayanak: Dayanak[];
  not_: string;
  uyari: string;
}

export interface KanalPlani {
  ulke: string;
  ad: string;
  test_butcesi_usd: number;
  satirlar: KanalSatiri[];
  toplam_siparis_p10: number;
  toplam_siparis_p90: number;
  varsayimlar: string[];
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
  firma?: FirmaProfili | null;
  dalgalar: Dalga[];
  dalga_notlari: string[];
  kanal_planlari: KanalPlani[];
}

export interface BolgeSonucu {
  bolge: string;
  talep_skoru: number;
  fiyat_usd?: number | null;
  marj_pct?: number | null;
  iade_alt_pct?: number | null;
  iade_ust_pct?: number | null;
}

/** Tekli ürün ekranındaki son analizin özeti (pazara giriş ekranı bunu kullanır). */
export interface SonAnaliz {
  urun_adi: string;
  zaman: string;
  bolgeler: BolgeSonucu[];
  birim_maliyet_usd?: number | null;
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
  birim_maliyet_usd?: number | null; firma?: FirmaProfili | null;
}) => fetch(`${API_URL}/api/strateji/siralama`, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
}).then((r) => j<SiralamaSonucu>(r));

const SON_KEY = "mw-son-analiz";
const STRATEJI_KEY = "mw-strateji";

export function sonAnaliziKaydet(res: PredictionResponse, urunAdi: string, birimMaliyet?: string | number) {
  const a: SonAnaliz = {
    urun_adi: urunAdi || String(res.product_card?.product_name ?? "Ürün"),
    zaman: new Date().toISOString(),
    birim_maliyet_usd: Number(birimMaliyet) > 0 ? Number(birimMaliyet) : null,
    bolgeler: res.regional_breakdown.map((r) => ({
      bolge: r.region, talep_skoru: r.demand_score_100,
      fiyat_usd: Number(r.optimal_sale_price) || null, marj_pct: r.estimated_margin_percentage,
      iade_alt_pct: r.returns?.low_pct ?? null, iade_ust_pct: r.returns?.high_pct ?? null,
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

const FIRMA_KEY = "mw-firma";
export const VARSAYILAN_FIRMA: FirmaProfili = { satis_modeli: "pazaryeri", pazarlama_butcesi_usd: 15000, test_payi_pct: 30, aylik_kapasite: null, baslangic: null };

/** Firma profili: satış modeli, bütçe, kapasite. Tarayıcıda saklanır; her ürün analizinde yeniden sorulmaz. */
export function firmaProfili(): FirmaProfili | null {
  try { const s = localStorage.getItem(FIRMA_KEY); return s ? { ...VARSAYILAN_FIRMA, ...JSON.parse(s) } : null; } catch { return null; }
}
export function firmaKaydet(f: FirmaProfili) {
  try { localStorage.setItem(FIRMA_KEY, JSON.stringify(f)); } catch { /* yok say */ }
}
