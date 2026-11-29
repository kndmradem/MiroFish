"""Asistan servisi: isteği alır, bağlamdan olguları çıkarır, motoru çalıştırır (kural ya da yerel LLM)."""
import logging
from dataclasses import asdict
from typing import Any, Callable, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from . import bilgi, motor, olgular as olgu_mod
from .metin import katla

log = logging.getLogger(__name__)

EKRAN_TURU = {"/": "tekli", "/koleksiyon": "koleksiyon", "/toplu": "toplu", "/yeni-magaza": "yeni-magaza"}


class GecmisMesaj(BaseModel):
    rol: Literal["kullanıcı", "asistan"]
    metin: str = Field(..., max_length=2000)


class Baglam(BaseModel):
    tur: Literal["tekli", "koleksiyon", "toplu", "yok"] = "yok"
    sonuc: Optional[Dict[str, Any]] = Field(None, description="Tekli ürün sonucu (ekrandaki PredictionResponse)")
    cid: Optional[str] = Field(None, max_length=80, description="Koleksiyon / toplu kimliği; sonuç sunucudan okunur")
    sekme: Optional[str] = Field(None, max_length=40)


class SoruIstegi(BaseModel):
    soru: str = Field(..., min_length=1, max_length=500)
    ekran: str = Field("/", max_length=80, description="Kullanıcının bulunduğu sayfa yolu")
    baglam: Baglam = Field(default_factory=Baglam)
    gecmis: List[GecmisMesaj] = Field(default_factory=list, max_length=12)


class Asistan:
    def __init__(self, cfg, koleksiyon_okuyucu: Optional[Callable[[str], Dict[str, Any]]] = None, llm_fabrika=None):
        self.cfg = cfg
        self.koleksiyon_okuyucu = koleksiyon_okuyucu
        self.llm_fabrika = llm_fabrika  # testler için: (politika) -> chat_json(system, prompt) sağlayan nesne

    def durum(self) -> Dict[str, Any]:
        p = motor.llm_politikasi(self.cfg)
        return {"llm": {k: v for k, v in p.items() if k not in ("api_key", "base_url")},
                "salt_okunur": True, "ekranlar": [asdict(e) for e in bilgi.EKRANLAR]}

    def _olgular(self, b: Baglam) -> List[olgu_mod.Olgu]:
        if b.tur == "tekli" and b.sonuc:
            return olgu_mod.hazirla(olgu_mod.tekli(b.sonuc))
        if b.tur in ("koleksiyon", "toplu") and b.cid and self.koleksiyon_okuyucu:
            try:
                return olgu_mod.hazirla(olgu_mod.koleksiyon(self.koleksiyon_okuyucu(b.cid)))
            except KeyError:
                return []
        return []

    async def sor(self, ist: SoruIstegi) -> motor.Cevap:
        b = ist.baglam
        tur = b.tur if b.tur != "yok" else EKRAN_TURU.get(ist.ekran)
        ol = self._olgular(b)
        has_ctx = bool(ol)
        soru_k = katla(ist.soru)
        n = motor.niyet(soru_k, has_ctx)
        bolge = motor.bolgeler(soru_k)
        sku = motor.urunler(soru_k, ol)
        if not bolge and not sku:  # "peki EU'da?" gibi devam sorularında önceki sorunun ürün/bölgesi
            for g in reversed(ist.gecmis):
                if g.rol == "kullanıcı":
                    gk = katla(g.metin)
                    bolge, sku = motor.bolgeler(gk), motor.urunler(gk, ol)
                    break
        mevcut = sorted({o.bolge for o in ol if o.bolge})
        eksik = [x for x in bolge if mevcut and x not in mevcut]
        bolge = [x for x in bolge if x not in eksik]
        kav = motor._kavramlar(soru_k)
        if n == "veri" and motor.konu_disi(soru_k, ol, kav):
            n = "konu_disi"
        secilen = motor.sec(soru_k, ol, bolge, sku) if n not in ("tanitim", "sinir", "konu_disi") else []
        if n == "yonlendirme":
            secilen = [] if motor._ekranlar(soru_k) else secilen[:2]
        yon = [] if n == "konu_disi" else motor.yonlendirmeler(soru_k, secilen, ist.ekran, tur, bolge, sku, kav,
                                                               yon_niyeti=n == "yonlendirme")
        ekran_adi = next((e.etiket for e in bilgi.EKRANLAR if e.href == ist.ekran and not e.sekme and not e.bolum), "Bu")
        kural = motor.kural_cevabi(n, soru_k, secilen, kav, has_ctx, ekran_adi, yon)
        if eksik:  # sorulan bölge bu sonuçta hesaplanmadı: başka bölgenin sayısını onun yerine vermeyiz
            not_ = (f"Bu sonuçta {', '.join(eksik)} bölgesi yok; hesaplanan bölgeler: {', '.join(mevcut)}. "
                    f"{', '.join(eksik)} için sonucu görmek isterseniz değerlendirmeyi bu bölgeyi seçerek yeniden çalıştırın.")
            kural = not_ if n == "veri" else not_ + "\n\n" + kural
            if n == "veri":
                secilen = []
        cevap = motor.Cevap(cevap=kural, mod="kural", niyet=n,
                            kaynaklar=[{"id": o.id, "metin": o.metin, "dayanak": o.dayanak, "yer": o.yer} for o in secilen],
                            yonlendirmeler=yon, oneriler=motor.oneriler(tur, has_ctx, n, bolge))
        pol = motor.llm_politikasi(self.cfg)
        cevap.llm = {"durum": pol["durum"], "neden": pol["neden"], "yerel": pol.get("yerel"), "model": pol.get("model")}
        if eksik and n == "veri":
            cevap.yonlendirmeler = []
            return cevap
        if pol["durum"] != "açık" or n in ("tanitim", "sinir", "konu_disi"):
            return cevap
        await self._llm_ile(ist, cevap, pol, secilen, kav, tur, bolge, sku, n)
        return cevap

    async def _llm_ile(self, ist, cevap, pol, secilen, kav, tur, bolge, sku, n) -> None:
        ekranlar = [e for e in bilgi.EKRANLAR if not (tur in ("koleksiyon", "toplu") and e.href == "/" and e.bolum)]
        ek = ""
        if n == "dayanak" and not kav:
            ek = next(k for k in bilgi.KAVRAMLAR if k.id == "dayanak").aciklama
        istem = motor.llm_istemi(ist.soru, [motor.Gecmis(g.rol, g.metin) for g in ist.gecmis], secilen, kav, ekranlar, ek)
        try:
            llm = self.llm_fabrika(pol) if self.llm_fabrika else _llm_istemcisi(pol)
            out = await llm.chat_json(motor.SISTEM, istem, retries=1)
        except Exception as e:  # model kapalı / zaman aşımı: kural cevabı kalır
            log.warning("asistan LLM hatası: %s", e)
            cevap.uyarilar.append("Yerel dil modeline ulaşılamadı; cevap kural tabanlı olarak hazırlandı.")
            return
        metin = str((out or {}).get("cevap") or "").strip() if isinstance(out, dict) else ""
        if not metin:
            cevap.uyarilar.append("Dil modeli boş cevap verdi; kural tabanlı cevap gösteriliyor.")
            return
        kaynak = [o.metin for o in secilen] + [k.aciklama for k in kav] + [ist.soru, ek]
        yabanci = motor.sayilari_dogrula(metin, kaynak)
        if yabanci or "http" in metin.lower():
            log.info("asistan LLM cevabı reddedildi, kaynakta olmayan sayılar: %s", yabanci)
            cevap.uyarilar.append("Dil modelinin cevabı ekrandaki verilerde olmayan bir sayı içerdiği için gösterilmedi; "
                                  "kural tabanlı cevap gösteriliyor.")
            return
        cevap.cevap, cevap.mod = metin, "llm"
        gecerli = {o.id: o for o in secilen}
        kullanilan = [gecerli[i] for i in (out.get("olgular") or []) if isinstance(i, str) and i in gecerli]
        if kullanilan:
            cevap.kaynaklar = [{"id": o.id, "metin": o.metin, "dayanak": o.dayanak, "yer": o.yer} for o in kullanilan]
        ek_yon = [bilgi.EKRAN[i] for i in (out.get("ekranlar") or []) if isinstance(i, str) and i in bilgi.EKRAN]
        mevcut = {y.id for y in cevap.yonlendirmeler}
        for e in ek_yon:
            if e.id not in mevcut and len(cevap.yonlendirmeler) < 3:
                cevap.yonlendirmeler.append(motor._yon(e, e.ne_yapar, bolge[0] if bolge else None, sku[0] if sku else None))


def _llm_istemcisi(pol):
    from ..services.llm import LLMClient
    return LLMClient(pol["api_key"], pol["base_url"], pol["model"], timeout=120)
