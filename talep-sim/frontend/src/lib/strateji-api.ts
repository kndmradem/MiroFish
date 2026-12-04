import type { AudienceInfo, PredictionResponse } from "@/lib/api";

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
  veri_notu: string;
  dil: string;
  sehirler: string;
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
  fiyat_onerileri?: FiyatOnerisi[];
}

export type SatisModeli = "pazaryeri" | "kendi_site" | "toptan";

export interface FirmaProfili {
  satis_modeli: SatisModeli;
  pazarlama_butcesi_usd: number;
  test_payi_pct: number;
  aylik_kapasite?: number | null;
  baslangic?: string | null;
  fiyat_carpani?: number;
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
  basabas_alt?: number | null;
  basabas_ust?: number | null;
}

export interface FiyatOnerisi {
  kanal: SatisModeli;
  kanal_ad: string;
  carpan: number;
  fiyat_usd: number;
  panel_fiyat_usd?: number | null;
  net_kar: NetKar;
  basabas_alt?: number | null;
  basabas_ust?: number | null;
  karar: "mantikli" | "riskli" | "mantikli_degil";
  gerekce: string;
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
  urun_ozeti?: string;
  hedef_kitle?: AudienceInfo | null;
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

/** Ürün kartından reklam/ajan istemine girecek kısa özet (kategori, kumaş, görünüm). */
function urunOzeti(card: Record<string, unknown> | undefined): string {
  if (!card) return "";
  const p = ["style_category", "composition", "fabric_texture", "visual_description"]
    .map((k) => card[k]).filter((v) => typeof v === "string" && v.trim()) as string[];
  return p.join(", ").slice(0, 300);
}

export function sonAnaliziKaydet(res: PredictionResponse, urunAdi: string, birimMaliyet?: string | number) {
  const a: SonAnaliz = {
    urun_adi: urunAdi || String(res.product_card?.product_name ?? "Ürün"),
    zaman: new Date().toISOString(),
    birim_maliyet_usd: Number(birimMaliyet) > 0 ? Number(birimMaliyet) : null,
    urun_ozeti: urunOzeti(res.product_card),
    hedef_kitle: res.target_audience ?? null,
    bolgeler: res.regional_breakdown.map((r) => ({
      bolge: r.region, talep_skoru: r.demand_score_100,
      fiyat_usd: Number(r.optimal_sale_price) || null, marj_pct: r.estimated_margin_percentage,
      iade_alt_pct: r.returns?.low_pct ?? null, iade_ust_pct: r.returns?.high_pct ?? null,
    })),
  };
  try { localStorage.setItem(SON_KEY, JSON.stringify(a)); } catch { /* yok say */ }
}

/** Sunucuda biten son tekli analiz esas alınır (ad ve maliyet o koşunun gerçek değeri); sunucuya ulaşılamazsa
 *  ya da kayıt yoksa tarayıcıdaki kayıt kullanılır. Tarayıcı kaydı yeniden bağlanmada formdaki varsayılan ad/maliyetle
 *  yazılmış olabildiği için öncelik sunucudadır. */
export async function sonAnalizSunucudan(yerel: SonAnaliz | null): Promise<SonAnaliz | null> {
  try {
    const r = await fetch(`${API_URL}/api/runs/son`);
    if (!r.ok) return yerel;
    const s = await r.json() as { bitis: string; urun_adi: string; birim_maliyet: number; sonuc: PredictionResponse };
    sonAnaliziKaydet(s.sonuc, s.urun_adi, s.birim_maliyet);
    const a = sonAnaliz();
    if (a) { a.zaman = s.bitis; try { localStorage.setItem(SON_KEY, JSON.stringify(a)); } catch { /* yok say */ } }
    return a;
  } catch { return yerel; }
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
export const VARSAYILAN_FIRMA: FirmaProfili = { satis_modeli: "pazaryeri", pazarlama_butcesi_usd: 15000, test_payi_pct: 30, aylik_kapasite: null, baslangic: null, fiyat_carpani: 3 };

/** Firma profili: satış modeli, bütçe, kapasite. Tarayıcıda saklanır; her ürün analizinde yeniden sorulmaz. */
export function firmaProfili(): FirmaProfili | null {
  try { const s = localStorage.getItem(FIRMA_KEY); return s ? { ...VARSAYILAN_FIRMA, ...JSON.parse(s) } : null; } catch { return null; }
}
export function firmaKaydet(f: FirmaProfili) {
  try { localStorage.setItem(FIRMA_KEY, JSON.stringify(f)); } catch { /* yok say */ }
}

// ---------------------------------------------------------------- S3 mesaj + reklam testi, S4 iş birlikleri

export interface Gerekce { metin: string; dayanak: Dayanak[]; kaynak_adi: string; kaynak_url: string; tarih: string; }
export interface MesajAcisi { anahtar: string; baslik: string; vaat: string; gorsel_yon: string; gerekce: Gerekce[]; oncelik: number; }
export interface MesajPlani { ulke: string; ad: string; diller: string[]; acilar: MesajAcisi[]; uyarilar: string[]; }

export interface Varyant {
  id: string; aci: string; aci_baslik: string; dil: string; baslik: string; metin: string; ceviri: string;
  onerilen_kitle: string; dayanak: Dayanak[];
}
export interface VaryantSonucu {
  id: string; n: number; dikkat: number; tiklama: number; satin_alma: number;
  satin_alma_p10: number; satin_alma_p90: number; tercih_orani: number; one_cikan_nedenler: string[];
}
export interface KitleSatiri { grup: string; tur: "segment" | "yas" | "cinsiyet"; n: number; satin_alma: number; tercih_ettigi: string; tercih_puani: number; }
export interface AjanCevabi {
  kisi: string; segment: string; yas: number; kadin: boolean;
  puanlar: Record<string, { dikkat: number; tiklama: number; satin_alma: number }>;
  nedenler: Record<string, string>; en_iyi: string; sira: string[];
}
export interface ReklamTestiSonucu {
  ulke: string; ad: string; tarih: string; nabiz_id: string | null; acilar: MesajAcisi[]; varyantlar: Varyant[];
  sonuclar: VaryantSonucu[]; kazanan: string | null; kazanan_saglamlik: number; saglamlik_cumlesi: string;
  hedef_kitle: KitleSatiri[]; en_dogru_kitle: string; panel_notu: string[]; cevaplar: AjanCevabi[]; gecersiz: number;
  uyarilar: string[];
}

export interface Ortak {
  ulkeler: string[]; tur: string; tur_ad: string; ad: string; aciklama: string; modeller: string[]; uygun: boolean;
  nasil_baslanir: string; kaynak_adi: string; kaynak_url: string; kontrol_tarihi: string | null; not_: string;
  durum: "kaynakli" | "oneri" | "link_bozuk"; uyari: string;
}
export interface OrtakSonucu { model: string; ulkeler: string[]; ortaklar: Ortak[]; eksik_ulkeler: string[]; link_kontrol: string | null; notlar: string[]; }

const post = <T,>(path: string, body: unknown) => fetch(`${API_URL}${path}`, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
}).then((r) => j<T>(r));

export const mesajAcilari = (body: { ulkeler: string[]; urun_ozeti?: string; nabiz_id?: string | null }) =>
  post<MesajPlani[]>("/api/strateji/mesaj", body);
export const reklamTesti = (body: {
  ulke: string; urun_adi: string; urun_ozeti?: string; fiyat_usd?: number | null; hedef_kitle?: AudienceInfo | null;
  nabiz_id?: string | null; varyant_sayisi?: number; panel?: number;
}) => post<ReklamTestiSonucu>("/api/strateji/reklam-testi", body);
export const fetchOrtaklar = (ulkeler: string[], model: string) =>
  fetch(`${API_URL}/api/strateji/ortaklar?ulkeler=${ulkeler.join(",")}&model=${model}`).then((r) => j<OrtakSonucu>(r));
export const ortakLinkKontrol = (ulkeler: string[], model: string) =>
  fetch(`${API_URL}/api/strateji/ortaklar/link-kontrol?ulkeler=${ulkeler.join(",")}&model=${model}`, { method: "POST" }).then((r) => j<OrtakSonucu>(r));

const TEST_KEY = "mw-reklam-testi";
/** Reklam testi sonuçları (ürün + ülke başına) tarayıcıda saklanır: uzun süren testi sayfa yenilenince kaybetmeyelim. */
export function kayitliTestler(urun: string): Record<string, ReklamTestiSonucu> {
  try { const s = localStorage.getItem(TEST_KEY); const a = s ? JSON.parse(s) : {}; return a[urun] ?? {}; } catch { return {}; }
}
export function testKaydet(urun: string, t: ReklamTestiSonucu) {
  try {
    const s = localStorage.getItem(TEST_KEY); const a = s ? JSON.parse(s) : {};
    a[urun] = { ...(a[urun] ?? {}), [t.ulke]: t };
    localStorage.setItem(TEST_KEY, JSON.stringify(a));
  } catch { /* yok say */ }
}
