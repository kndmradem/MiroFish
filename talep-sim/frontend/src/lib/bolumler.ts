/** Bölüm kimliği -> içinde bulunduğu sekme. "Şu bölüme git" (adres çubuğundaki #fiyat, asistan vb.) önce sekmeyi açar. */
export const BOLUM_SEKME: Record<string, string | null> = {
  ozet: "ozet", denetim: null, fiyat: "fiyat", "fiyat-plani": "fiyat", satis: "satis", dagitim: "satis",
  kampanya: "kampanya", guven: "risk", iade: "risk",
};

