import { API_URL } from "./collection-api";

export type AsistanTur = "tekli" | "koleksiyon" | "toplu" | "yok";

export interface AsistanBaglam {
  tur: AsistanTur;
  sonuc?: unknown;
  cid?: string;
  sekme?: string;
}

export interface AsistanKaynak { id: string; metin: string; dayanak: string; yer: string }

export interface AsistanYonlendirme {
  id: string;
  etiket: string;
  href: string;
  neden: string;
  sekme?: string | null;
  bolum?: string | null;
  bolge?: string | null;
  sku?: string | null;
}

export interface AsistanCevap {
  cevap: string;
  mod: "kural" | "llm";
  niyet: string;
  kaynaklar: AsistanKaynak[];
  yonlendirmeler: AsistanYonlendirme[];
  oneriler: string[];
  uyarilar: string[];
  llm: { durum: string; neden: string; yerel?: boolean; model?: string | null };
}

export interface GecmisMesaj { rol: "kullanıcı" | "asistan"; metin: string }

/** Tekli sonucun asistan için gereksiz büyük alanlarını (ham ajan cevapları, eğriler) atar. */
function sade(sonuc: unknown): unknown {
  if (!sonuc || typeof sonuc !== "object") return sonuc;
  const s = sonuc as { regional_breakdown?: Record<string, unknown>[]; product_card?: Record<string, unknown> };
  return {
    ...s,
    product_card: s.product_card ? { product_name: s.product_card.product_name, name: s.product_card.name } : undefined,
    regional_breakdown: (s.regional_breakdown ?? []).map((r) => {
      const { raw_answers: _ra, price_steps: _ps, sensitivity: _se, ...rest } = r;
      void _ra; void _ps; void _se;
      const vw = r.van_westendorp as Record<string, unknown> | undefined;
      const fc = r.forecast as Record<string, unknown> | undefined;
      return {
        ...rest,
        van_westendorp: vw ? { ...vw, curve: [] } : undefined,
        forecast: fc ? { ...fc, curve: [] } : undefined,
      };
    }),
    failed_regions: ((s as { failed_regions?: Record<string, unknown>[] }).failed_regions ?? []).map((f) => ({ region: f.region, reason: f.reason })),
  };
}

export async function asistanaSor(soru: string, ekran: string, baglam: AsistanBaglam, gecmis: GecmisMesaj[]): Promise<AsistanCevap> {
  const body = { soru, ekran, gecmis: gecmis.slice(-8), baglam: baglam.tur === "tekli" ? { ...baglam, sonuc: sade(baglam.sonuc) } : baglam };
  const res = await fetch(`${API_URL}/api/asistan/sor`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`Asistan cevap vermedi (HTTP ${res.status}). API'nin çalıştığını kontrol edin.`);
  return res.json();
}

/** Asistanın "ekrana git" isteği: hedef sayfa bunu okuyup sekmeyi / bölümü / bölgeyi açar. */
export interface AsistanGit { sekme?: string | null; bolum?: string | null; bolge?: string | null; sku?: string | null }

const GIT_KEY = "asistan-git";

export function gitIstegiBirak(g: AsistanGit) {
  try { sessionStorage.setItem(GIT_KEY, JSON.stringify({ ...g, t: Date.now() })); } catch { /* yok say */ }
  window.dispatchEvent(new Event(GIT_KEY));
}

/** Sayfalar çağırır: bekleyen yönlendirme varsa (bir kez) uygular; yeni istekleri dinler. */
export function gitIstegiDinle(uygula: (g: AsistanGit) => boolean | void): () => void {
  const bak = () => {
    let raw: string | null = null;
    try { raw = sessionStorage.getItem(GIT_KEY); } catch { return; }
    if (!raw) return;
    try {
      const g = JSON.parse(raw) as AsistanGit & { t?: number };
      // 30 sn'den eski istek bayattır (ör. hedef sayfada açık sonuç yoktu): uygulanmaz
      if (!g.t || Date.now() - g.t > 30_000) { sessionStorage.removeItem(GIT_KEY); return; }
      // uygula false dönerse (ör. sonuç henüz yüklenmedi) istek bekletilir
      if (uygula(g) !== false) sessionStorage.removeItem(GIT_KEY);
    } catch { try { sessionStorage.removeItem(GIT_KEY); } catch { /* yok say */ } }
  };
  bak();
  window.addEventListener(GIT_KEY, bak);
  return () => window.removeEventListener(GIT_KEY, bak);
}
