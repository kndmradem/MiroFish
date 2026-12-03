"""Pazara giriş S3: ülke bazında mesaj açıları (canlı piyasa verisinden) ve reklam taslakları.

Mesaj açıları [K] kurallarla bugünkü piyasa nabzından ve perakende takviminden seçilir; her açının gerekçesinde
dayandığı değer, dönemi ve kaynağı yazar. Aynı ürün farklı bir ayda ya da farklı bir ekonomide farklı açı alır.
Reklam varyantları ve panel testi reklam_testi.py'de.
"""
from datetime import date, timedelta
from typing import List, Optional

from pydantic import BaseModel

from . import plan as P
from .kaynaklar import UMICH_UZUN_ORTALAMA
from .nabiz import Gosterge, Nabiz, Ulke

# [K] eşikler (ekranda gerekçe olarak yazılır)
ENFLASYON_YUKSEK = 4.0        # yıllık %; üstünde "fiyatına değer" mesajı öne çıkar
GUVEN_DUSUK_BAKIYE = -15.0    # AB/TR tüketici güveni bakiyesi
GUVEN_DUSUK_ENDEKS = 70.0     # Michigan endeksi
YON_ESIK = 1.0                # güvenin son 3 aydaki değişimi (puan)
ETKINLIK_PENCERE_GUN = 84


class Gerekce(BaseModel):
    metin: str
    dayanak: List[str]
    kaynak_adi: str = ""
    kaynak_url: str = ""
    tarih: str = ""


class MesajAcisi(BaseModel):
    anahtar: str
    baslik: str
    vaat: str               # reklamın söyleyeceği tek cümle (Türkçe)
    gorsel_yon: str
    gerekce: List[Gerekce]
    oncelik: int            # 1 en önemli


class MesajPlani(BaseModel):
    ulke: str
    ad: str
    diller: List[str]
    acilar: List[MesajAcisi]
    uyarilar: List[str] = []


def _g(n: Optional[Nabiz], ulke: str, gosterge: str) -> Optional[Gosterge]:
    for g in (n.gostergeler if n else []):
        if g.ulke == ulke and g.gosterge == gosterge:
            return g
    return None


def _ger(metin: str, g: Gosterge) -> Gerekce:
    return Gerekce(metin=metin, dayanak=[g.dayanak, "K"], kaynak_adi=g.kaynak_adi, kaynak_url=g.kaynak_url,
                   tarih=g.donem)


def acilar(u: Ulke, nabiz: Optional[Nabiz], bugun: date, urun_ozeti: str = "") -> List[MesajAcisi]:
    """Bugünkü piyasa verisine göre sıralı mesaj açıları. Veri yoksa ilgili açı önerilmez (uydurulmaz)."""
    out: List[MesajAcisi] = []
    enf, giy, guv = _g(nabiz, u.ulke, "enflasyon"), _g(nabiz, u.ulke, "enflasyon_giyim"), _g(nabiz, u.ulke, "tuketici_guveni")
    deger_ger = []
    if enf and enf.deger >= ENFLASYON_YUKSEK:
        deger_ger.append(_ger(f"Yıllık enflasyon %{enf.deger:.1f} (eşik %{ENFLASYON_YUKSEK:g}): alıcı fiyatı sorguluyor", enf))
    if giy and enf and giy.deger > enf.deger + 1:
        deger_ger.append(_ger(f"Giyim fiyatları genelden hızlı artıyor (%{giy.deger:.1f} > %{enf.deger:.1f})", giy))
    if deger_ger:
        out.append(MesajAcisi(anahtar="deger", baslik="Fiyatına değer, uzun ömür",
                              vaat="Bu parça sezonlarca giyilir: kumaş ve dikiş kalitesi fiyatını hak ediyor.",
                              gorsel_yon="Kumaş ve dikiş yakın çekim; aynı ürünle 3 farklı kombin",
                              gerekce=deger_ger, oncelik=0))
    if giy and giy.deger <= 0.5:
        out.append(MesajAcisi(anahtar="fark", baslik="Fiyat değil tasarım farkı",
                              vaat="Rafta benzeri yok: tasarım ve detay öne çıksın, indirimle yarışmayın.",
                              gorsel_yon="Ürünün ayırt edici detayı tek başına, sade arka plan",
                              gerekce=[_ger(f"Giyim fiyatları yıllık %{giy.deger:.1f}: indirim rekabeti yoğun", giy)],
                              oncelik=0))
    if guv:
        endeks = guv.alt == "umich"
        dusuk = guv.deger < (GUVEN_DUSUK_ENDEKS if endeks else GUVEN_DUSUK_BAKIYE)
        fark = guv.deger - float(guv.gecmis[0][1]) if guv.gecmis else 0.0
        if dusuk or fark < -YON_ESIK:
            neden = (f"Tüketici güveni {guv.deger:.1f}" + (" (endeks, uzun dönem ort. ~%.0f)" % UMICH_UZUN_ORTALAMA if endeks else "")
                     + (f", son aylarda {fark:+.1f}" if guv.gecmis else "") + ": alıcı temkinli")
            out.append(MesajAcisi(anahtar="guven", baslik="Risksiz deneme",
                                  vaat="Kolay iade ve net beden rehberi: ilk alışverişte risk yok.",
                                  gorsel_yon="Gerçek beden üzerinde ürün, beden tablosu ve iade koşulu görünür",
                                  gerekce=[_ger(neden, guv)], oncelik=0))
        elif fark > YON_ESIK:
            out.append(MesajAcisi(anahtar="yenilik", baslik="Yeni sezon, yeni marka",
                                  vaat="Bu sezonun yeni parçası: ilk siz keşfedin.",
                                  gorsel_yon="Yaşam tarzı çekimi, hareketli video",
                                  gerekce=[_ger(f"Tüketici güveni yükseliyor ({fark:+.1f}): yeniye açık dönem", guv)],
                                  oncelik=0))
    for e in P.ulke_etkinlikleri(u.ulke, u.bolge, bugun, bugun + timedelta(days=ETKINLIK_PENCERE_GUN)):
        if e.tur in ("hediye", "dini"):
            gun = (e.baslangic - bugun).days
            out.append(MesajAcisi(
                anahtar=f"etkinlik_{e.kod.lower()}", baslik=f"{e.ad} için",
                vaat=f"{e.ad} için özel parça" + (" (bayramlık / ziyaret)" if e.tur == "dini" else " (hediye)") + ".",
                gorsel_yon=("Bayram ziyareti / aile sahnesi; yerel giyim normlarına uygun stil (doğrulanmalı)"
                            if e.tur == "dini" else "Hediye paketi ve hediye anı; yerel kültüre uygun stil (doğrulanmalı)"),
                gerekce=[Gerekce(metin=f"{e.ad} {e.baslangic:%d.%m.%Y} ({max(gun, 0) // 7}. hafta); reklam "
                                       f"{max(e.on_pencere_gun, 14)} gün önce başlamalı"
                                       + (f" (yalnızca {max(gun, 0)} gün kaldı: zaman dar)"
                                          if gun < max(e.on_pencere_gun, 14) + 7 else ""),
                                 dayanak=["K"], kaynak_adi="Perakende takvimi" + ("" if e.dogrulandi else " (tarih doğrulanmadı)"),
                                 tarih=str(e.baslangic))],
                oncelik=1))
            if sum(1 for a in out if a.anahtar.startswith("etkinlik_")) >= 2:
                break
    ay = bugun.month
    sezon = ("kış" if ay in (12, 1, 2) else "ilkbahar" if ay in (3, 4, 5) else "yaz" if ay in (6, 7, 8) else "sonbahar")
    sicak = u.bolge == "MENA"
    out.append(MesajAcisi(anahtar="sezon", baslik=f"Sezon: {sezon}",
                          vaat=("Sıcak iklimde gün boyu rahat." if sicak and sezon in ("yaz", "ilkbahar")
                                else f"{sezon.capitalize()} gardırobunun yeni parçası."),
                          gorsel_yon="Mevsime ve iklime uygun dış mekan" + (" (Körfez'de kış ılıman)" if sicak and sezon == "kış" else ""),
                          gerekce=[Gerekce(metin=f"Bugün {bugun:%d.%m.%Y}: {sezon} dönemi" + (", bölge sıcak iklim" if sicak else ""),
                                           dayanak=["K"], tarih=str(bugun))],
                          oncelik=2))
    for i, a in enumerate(sorted(out, key=lambda a: a.oncelik)):
        a.oncelik = i + 1
    return sorted(out, key=lambda a: a.oncelik)


def mesaj_plani(u: Ulke, nabiz: Optional[Nabiz], bugun: date, urun_ozeti: str = "") -> MesajPlani:
    a = acilar(u, nabiz, bugun, urun_ozeti)
    uy = []
    if not any(x.anahtar in ("deger", "fark", "guven", "yenilik") for x in a):
        uy.append("Bu ülke için güncel enflasyon/güven verisi yok ya da eşik aşılmadı: mesaj yalnızca takvim ve sezona dayanıyor.")
    return MesajPlani(ulke=u.ulke, ad=u.ad, diller=[d.strip() for d in u.dil.split(";") if d.strip()], acilar=a,
                      uyarilar=uy)
