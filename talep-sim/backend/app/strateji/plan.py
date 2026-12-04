"""Pazara giriş S2: teslim maliyeti sonrası birim kâr, zamanlama, giriş dalgaları, kanal ve test bütçesi.

Tüm oranlar düzenlenebilir veri dosyalarından gelir (panel_data/strateji/*.csv) ve [K] kural varsayımı olarak
etiketlenir; kaynak linki olan kalemler (ör. AB 3 EUR gümrük vergisi, DataReportal erişim) [W] olarak.
Tek sayı yerine kötümser-iyimser aralık verilir; beklenen sipariş Monte Carlo ile P10-P90.
"""
import csv
import random
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field

from .nabiz import PAKET_DIR, Nabiz

SatisModeli = Literal["pazaryeri", "kendi_site", "toptan"]
MODEL_AD = {"pazaryeri": "pazaryerinde satış", "kendi_site": "kendi sitesinden satış", "toptan": "toptan (butik/distribütör)"}

# [K] kural varsayımları (ekranda yazılır)
EUR_USD_VARSAYILAN = 1.10
TOPTAN_FIYAT_ORANI = (0.40, 0.50)       # toptan satış fiyatı = perakende net fiyatın %40-50'si
KENDI_SITE_ODEME_PCT = (2.0, 4.0)       # ödeme altyapısı komisyonu
IADE_VARSAYILAN_PCT = (20.0, 35.0)      # analizde iade yoksa çevrimiçi giyim iade oranı
NET_MARJ_TAM_PUAN = 35.0                # net marj %35 ve üstü -> 100 puan
MIN_ULKE_TEST_BUTCESI = 1500.0          # bir ülkede anlamlı test için 4 haftalık en az reklam bütçesi (USD)
DALGA_ARALIK_HAFTA = 8                  # dalgalar arası süre (6. haftada karar)
ZAMAN_PENCERE_GUN = 84                  # lansmandan sonraki 12 hafta
INDIRIM_TURLERI = {"mega_indirim", "pazaryeri"}
MC_DENEME = 2000


class FirmaProfili(BaseModel):
    satis_modeli: SatisModeli = "pazaryeri"
    pazarlama_butcesi_usd: float = Field(15000, ge=0, description="İlk 3 ayın toplam pazarlama bütçesi")
    test_payi_pct: float = Field(30, ge=5, le=100, description="Bütçenin ilk 4 haftalık teste ayrılan payı")
    aylik_kapasite: Optional[int] = Field(None, ge=1)
    baslangic: Optional[date] = None
    fiyat_carpani: float = Field(3.0, ge=1.0, le=10.0,
                                 description="Önerilen satış fiyatı = birim maliyet × çarpan (KDV dahil) [K]")


class Kalem(BaseModel):
    ad: str
    alt: float
    ust: float
    dayanak: List[str]
    not_: str = ""


class NetKar(BaseModel):
    fiyat_usd: float
    kalemler: List[Kalem]
    kar_alt: float           # kötümser
    kar_ust: float           # iyimser
    marj_alt_pct: float
    marj_ust_pct: float
    model: str
    uyarilar: List[str] = []
    basabas_alt: Optional[float] = None   # iyimser senaryoda başabaş fiyat (yalnızca zarar varsa hesaplanır)
    basabas_ust: Optional[float] = None   # kötümser senaryoda


class FiyatOnerisi(BaseModel):
    """Bir ülke ve satış kanalı için maliyet × çarpan fiyatında birim kâr ve girişin mantıklı olup olmadığı."""
    kanal: SatisModeli
    kanal_ad: str
    carpan: float
    fiyat_usd: float                     # KDV dahil raf fiyatı = maliyet × çarpan [K]
    panel_fiyat_usd: Optional[float]     # simülasyonun önerdiği fiyat [S]
    net_kar: NetKar
    basabas_alt: Optional[float]
    basabas_ust: Optional[float]
    karar: Literal["mantikli", "riskli", "mantikli_degil"]
    gerekce: str


class Etkinlik(BaseModel):
    kod: str
    ad: str
    tur: str
    baslangic: date
    bitis: date
    on_pencere_gun: int = 0
    dogrulandi: bool = False


class DalgaUlke(BaseModel):
    ulke: str
    ad: str
    giris_tarihi: date
    neden: List[str]


class Dalga(BaseModel):
    no: int
    baslangic: date
    ulkeler: List[DalgaUlke]
    kosul: str


class KanalSatiri(BaseModel):
    kanal: str
    ad: str
    butce_usd: float
    erisim_milyon: Optional[float] = None
    erisim_kaynak: Optional[dict] = None
    siparis_p10: Optional[float] = None
    siparis_p50: Optional[float] = None
    siparis_p90: Optional[float] = None
    siparis_basi_maliyet_p50: Optional[float] = None
    dayanak: List[str]
    not_: str = ""
    uyari: str = ""


class KanalPlani(BaseModel):
    ulke: str
    ad: str
    test_butcesi_usd: float
    satirlar: List[KanalSatiri]
    toplam_siparis_p10: float = 0
    toplam_siparis_p90: float = 0
    varsayimlar: List[str]
    uyarilar: List[str] = []


# ---------------------------------------------------------------- veri dosyaları

def _csv(name: str, paket_dir: Path = PAKET_DIR) -> List[dict]:
    p = paket_dir / name
    if not p.exists():
        return []
    with p.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


@lru_cache(maxsize=4)
def teslim_tablosu(paket_dir: Path = PAKET_DIR) -> Dict[str, dict]:
    return {r["ulke"]: r for r in _csv("teslim_maliyeti.csv", paket_dir)}


@lru_cache(maxsize=4)
def kanal_tablosu(paket_dir: Path = PAKET_DIR) -> List[dict]:
    return _csv("kanal_varsayimlari.csv", paket_dir)


@lru_cache(maxsize=4)
def erisim_tablosu(paket_dir: Path = PAKET_DIR) -> Dict[Tuple[str, str], dict]:
    return {(r["ulke"], r["platform"]): r for r in _csv("erisim.csv", paket_dir)}


@lru_cache(maxsize=4)
def takvim(paket_dir: Path = PAKET_DIR) -> List[Tuple[str, Etkinlik]]:
    """(bölge ya da ülke kodu, etkinlik) listesi."""
    out = []
    for r in _csv("takvim/perakende_takvimi.csv", paket_dir):
        try:
            e = Etkinlik(kod=r["etkinlik_kodu"], ad=r["etkinlik_adi"], tur=r["tur"],
                         baslangic=date.fromisoformat(r["baslangic"]), bitis=date.fromisoformat(r["bitis"]),
                         on_pencere_gun=int(r.get("on_pencere_gun") or 0),
                         dogrulandi=(r.get("dogrulandi") or "").lower() in ("evet", "true", "1"))
        except (KeyError, ValueError):
            continue
        out.append((r["bolge"], e))
    return out


def ulke_etkinlikleri(ulke: str, bolge: str, bas: date, bit: date, paket_dir: Path = PAKET_DIR) -> List[Etkinlik]:
    return sorted([e for k, e in takvim(paket_dir) if k in (ulke, bolge) and e.bitis >= bas and e.baslangic <= bit],
                  key=lambda e: e.baslangic)


def eur_usd(nabiz: Optional[Nabiz]) -> Tuple[float, str, List[str]]:
    if nabiz and "EUR" in nabiz.kurlar and "USD" in nabiz.kurlar and nabiz.kurlar["USD"]:
        return (nabiz.kurlar["EUR"] / nabiz.kurlar["USD"],
                f"TCMB {nabiz.kur_tarihi} EUR/TRY ÷ USD/TRY", ["A"])
    return EUR_USD_VARSAYILAN, "kur verisi yok, varsayım", ["K"]


# ---------------------------------------------------------------- teslim maliyeti sonrası birim kâr

def net_kar(ulke: str, fiyat_usd: float, maliyet_usd: float, model: SatisModeli, nabiz: Optional[Nabiz],
            iade_pct: Optional[Tuple[float, float]] = None, paket_dir: Path = PAKET_DIR,
            _basabas_icinde: bool = False) -> Optional[NetKar]:
    t = teslim_tablosu(paket_dir).get(ulke)
    if t is None or fiyat_usd <= 0:
        return None
    f = lambda k: float(t.get(k) or 0)  # noqa: E731
    kdv = f("kdv_pct")
    net = fiyat_usd / (1 + kdv / 100)
    kalemler = [Kalem(ad=f"KDV / satış vergisi (%{kdv:g})", alt=fiyat_usd - net, ust=fiyat_usd - net, dayanak=["K"],
                      not_="Önerilen fiyat KDV dahil kabul edildi")]
    uyar = []
    eu, eu_txt, eu_day = eur_usd(nabiz)
    if model == "toptan":
        gelir_alt, gelir_ust = net * TOPTAN_FIYAT_ORANI[0], net * TOPTAN_FIYAT_ORANI[1]
        kalemler.append(Kalem(ad="Perakendeci payı (toptan fiyat = net fiyatın %40-50'si)", alt=net - gelir_alt,
                              ust=net - gelir_ust, dayanak=["K"]))
        nav = (f("navlun_toptan_alt_usd"), f("navlun_toptan_ust_usd"))
        kalemler.append(Kalem(ad="Navlun (toplu sevkiyat, adet başı)", alt=nav[1], ust=nav[0], dayanak=["K"]))
        g = (gelir_alt * f("gumruk_pct_ust") / 100, gelir_ust * f("gumruk_pct_alt") / 100)
        kom = (0.0, 0.0)
        iade = (0.0, 0.0)
    else:
        gelir_alt = gelir_ust = net
        if model == "pazaryeri":
            satir = next((k for k in kanal_tablosu(paket_dir) if k["kanal"] == "pazaryeri_reklam"), {})
            kp = (float(satir.get("komisyon_alt_pct") or 15), float(satir.get("komisyon_ust_pct") or 25))
            kad = f"Pazaryeri komisyonu (%{kp[0]:g}-{kp[1]:g})"
        else:
            kp = KENDI_SITE_ODEME_PCT
            kad = f"Ödeme altyapısı komisyonu (%{kp[0]:g}-{kp[1]:g})"
        kom = (net * kp[1] / 100, net * kp[0] / 100)
        kalemler.append(Kalem(ad=kad, alt=kom[0], ust=kom[1], dayanak=["K"]))
        nav = (f("navlun_b2c_alt_usd"), f("navlun_b2c_ust_usd"))
        kalemler.append(Kalem(ad="Kargo (tek paket, Türkiye'den)", alt=nav[1], ust=nav[0], dayanak=["K"]))
        g = (net * f("gumruk_pct_ust") / 100, net * f("gumruk_pct_alt") / 100)
        kv = f("b2c_kalem_vergisi_eur")
        if kv:
            kalemler.append(Kalem(ad=f"Düşük değerli gönderi vergisi (kalem başı {kv:g} EUR)", alt=kv * eu, ust=kv * eu,
                                  dayanak=["W"] + eu_day, not_=f"1 EUR = {eu:.3f} USD ({eu_txt})"))
            if fiyat_usd / eu > 150:
                uyar.append("Fiyat 150 EUR'yu aşıyor: düşük değerli gönderi kuralı yerine normal ithalat işlemi gerekir")
        ip = iade_pct or IADE_VARSAYILAN_PCT
        iade = (ip[1] / 100 * nav[1], ip[0] / 100 * nav[0])
        kalemler.append(Kalem(ad=f"İade kargosu (iade oranı %{ip[0]:.0f}-{ip[1]:.0f})", alt=iade[0], ust=iade[1],
                              dayanak=["S"] if iade_pct else ["K"],
                              not_="İade edilen ürünün yeniden satıldığı varsayıldı; yalnızca dönüş kargosu düşüldü"))
    if g[0] or g[1]:
        kalemler.append(Kalem(ad="Gümrük vergisi (%" + (f"{f('gumruk_pct_alt'):g}" if f("gumruk_pct_alt") == f("gumruk_pct_ust") else f"{f('gumruk_pct_alt'):g}-{f('gumruk_pct_ust'):g}") + ")", alt=g[0], ust=g[1],
                              dayanak=["K"], not_=t.get("gerekce", "")))
    kalemler.append(Kalem(ad="Ürün maliyeti", alt=maliyet_usd, ust=maliyet_usd, dayanak=[],
                          not_="Tekli ürün ekranında girilen birim maliyet"))
    kar_alt = gelir_alt - kom[0] - nav[1] - g[0] - iade[0] - maliyet_usd - (f("b2c_kalem_vergisi_eur") * eu if model != "toptan" else 0)
    kar_ust = gelir_ust - kom[1] - nav[0] - g[1] - iade[1] - maliyet_usd - (f("b2c_kalem_vergisi_eur") * eu if model != "toptan" else 0)
    bb: Tuple[Optional[float], Optional[float]] = (None, None)
    if kar_alt < 0 and not _basabas_icinde:
        bb = (basabas_fiyat(ulke, maliyet_usd, model, nabiz, iade_pct, paket_dir, iyimser=True),
              basabas_fiyat(ulke, maliyet_usd, model, nabiz, iade_pct, paket_dir, iyimser=False))
    if kar_ust < 0:
        uyar.append("İyimser senaryoda bile ürün başına zarar var")
    elif kar_alt < 0:
        uyar.append("Kötümser senaryoda ürün başına zarar var")
    if bb[0] and bb[1] and maliyet_usd > 0:
        uyar.append(f"Bu kanal ve maliyetle zarar etmemek için satış fiyatı (KDV dahil) en az ${bb[0]:.0f}-{bb[1]:.0f} "
                    f"olmalı; şu an ${fiyat_usd:.2f}, maliyetin {fiyat_usd / maliyet_usd:.1f} katı")
    return NetKar(fiyat_usd=round(fiyat_usd, 2), kalemler=[k.model_copy(update={"alt": round(k.alt, 2), "ust": round(k.ust, 2)})
                                                           for k in kalemler],
                  kar_alt=round(kar_alt, 2), kar_ust=round(kar_ust, 2),
                  marj_alt_pct=round(kar_alt / fiyat_usd * 100, 1), marj_ust_pct=round(kar_ust / fiyat_usd * 100, 1),
                  model=MODEL_AD[model], uyarilar=uyar, basabas_alt=bb[0], basabas_ust=bb[1])


def basabas_fiyat(ulke: str, maliyet_usd: float, model: SatisModeli, nabiz: Optional[Nabiz],
                  iade_pct: Optional[Tuple[float, float]] = None, paket_dir: Path = PAKET_DIR,
                  iyimser: bool = True) -> Optional[float]:
    """Birim kârı sıfırlayan en düşük satış fiyatı (KDV dahil, USD). İyimser: düşük kargo/komisyon senaryosu."""
    def kar(p: float) -> float:
        nk = net_kar(ulke, p, maliyet_usd, model, nabiz, iade_pct, paket_dir, _basabas_icinde=True)
        return (nk.kar_ust if iyimser else nk.kar_alt) if nk else -1.0
    lo, hi = 0.01, 2000.0
    if kar(hi) < 0:
        return None
    for _ in range(50):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if kar(m) < 0 else (lo, m)
    return round(hi, 2)


def fiyat_onerisi(ulke: str, maliyet_usd: float, kanal: SatisModeli, carpan: float, nabiz: Optional[Nabiz],
                  iade_pct: Optional[Tuple[float, float]] = None, panel_fiyat: Optional[float] = None,
                  paket_dir: Path = PAKET_DIR) -> Optional[FiyatOnerisi]:
    """Maliyet × çarpan fiyatında (KDV dahil) birim kâr. Kötümser senaryoda da kâr varsa mantıklı, yalnızca iyimserde
    varsa riskli, iyimserde bile zarar varsa bu kanal ve ülke için giriş mantıklı değil [K]."""
    if maliyet_usd <= 0:
        return None
    fiyat = round(maliyet_usd * carpan, 2)
    nk = net_kar(ulke, fiyat, maliyet_usd, kanal, nabiz, iade_pct, paket_dir)
    if nk is None:
        return None
    bb = (basabas_fiyat(ulke, maliyet_usd, kanal, nabiz, iade_pct, paket_dir, iyimser=True),
          basabas_fiyat(ulke, maliyet_usd, kanal, nabiz, iade_pct, paket_dir, iyimser=False))
    bb_txt = (f"başabaş ${bb[0]:.0f}-{bb[1]:.0f} (maliyetin {bb[0] / maliyet_usd:.1f}-{bb[1] / maliyet_usd:.1f} katı)"
              if bb[0] and bb[1] else "başabaş fiyat hesaplanamadı")
    kar = f"ürün başına ${nk.kar_alt:,.2f} ile ${nk.kar_ust:,.2f}"
    if nk.kar_alt > 0:
        karar, ger = "mantikli", f"{carpan:g} kat fiyatta (${fiyat:,.2f}) her senaryoda kâr: {kar}."
    elif nk.kar_ust > 0:
        karar, ger = "riskli", (f"{carpan:g} kat fiyatta (${fiyat:,.2f}) kâr kargo, komisyon ve iadenin düşük kalmasına "
                                f"bağlı: {kar}; {bb_txt}.")
    else:
        buyuk = max(nk.kalemler, key=lambda k: k.alt if k.ad != "Ürün maliyeti" else -1)
        kar = f"ürün başına ${-nk.kar_ust:,.2f} ile ${-nk.kar_alt:,.2f}"
        karar, ger = "mantikli_degil", (f"{carpan:g} kat fiyatta (${fiyat:,.2f}) bile {kar} zarar; {bb_txt}. En büyük "
                                        f"gider kalemi: {buyuk.ad} (${buyuk.ust:,.2f}-{buyuk.alt:,.2f}). Bu kanal ve "
                                        "maliyetle bu pazara girmek mantıklı değil.")
    if panel_fiyat and karar != "mantikli_degil" and fiyat > panel_fiyat * 1.3:
        ger += (f" Dikkat: bu fiyat panelin önerdiği ${panel_fiyat:,.2f}'in {fiyat / panel_fiyat:.1f} katı; bu fiyatta "
                "talep düşebilir, fiyat testi gerekir.")
    return FiyatOnerisi(kanal=kanal, kanal_ad=MODEL_AD[kanal], carpan=carpan, fiyat_usd=fiyat, panel_fiyat_usd=panel_fiyat,
                        net_kar=nk, basabas_alt=bb[0], basabas_ust=bb[1], karar=karar, gerekce=ger)


def kar_puani(nk: NetKar) -> float:
    orta = (nk.marj_alt_pct + nk.marj_ust_pct) / 2
    return round(max(0.0, min(1.0, orta / NET_MARJ_TAM_PUAN)) * 100, 1)


# ---------------------------------------------------------------- zamanlama ve giriş tarihi

def zamanlama(ulke: str, bolge: str, bas: date, paket_dir: Path = PAKET_DIR) -> Tuple[float, List[str], bool]:
    """[K] 50 tabanlı puan: giriş haftalarına denk gelen büyük indirim dönemi ceza, 3-12 hafta sonraki hediye/bayram
    dönemi artı. Dönüş: (puan, cümleler, takvimde doğrulanmamış satır var mı)."""
    ets = ulke_etkinlikleri(ulke, bolge, bas, bas + timedelta(days=ZAMAN_PENCERE_GUN), paket_dir)
    puan, cumle, eksi, arti = 50.0, [], 0.0, 0.0
    for e in ets:
        gun = (e.baslangic - bas).days
        if e.tur in INDIRIM_TURLERI and gun <= 28:
            eksi += 20
            cumle.append(f"{e.ad} ({e.baslangic:%d.%m}) ilk 4 haftaya denk geliyor: reklam pahalı, yeni marka indirim "
                         "gürültüsünde kaybolur")
        elif e.tur not in INDIRIM_TURLERI and 21 <= gun <= ZAMAN_PENCERE_GUN:
            arti += 10
            cumle.append(f"{e.ad} ({e.baslangic:%d.%m}) {gun // 7}. haftada: tanınırlık kurmaya zaman var")
    puan += min(arti, 25) - min(eksi, 30)
    if not ets:
        cumle.append("Önümüzdeki 12 haftada takvimde bu ülke için etkinlik yok")
    return puan, cumle, any(not e.dogrulandi for e in ets)


def giris_tarihi(ulke: str, bolge: str, bas: date, paket_dir: Path = PAKET_DIR) -> Tuple[date, Optional[str]]:
    """bas'tan sonraki ilk pazartesi; büyük indirim döneminin (ön pencere dahil) ilk 2 haftasına denk gelmeyecek şekilde."""
    d = bas + timedelta(days=(7 - bas.weekday()) % 7)
    for _ in range(10):
        cak = [e for e in ulke_etkinlikleri(ulke, bolge, d, d + timedelta(days=14), paket_dir)
               if e.tur in INDIRIM_TURLERI and e.baslangic - timedelta(days=e.on_pencere_gun) <= d + timedelta(days=14)]
        if not cak:
            return d, None
        son = max(e.bitis for e in cak)
        neden = f"{', '.join(e.ad for e in cak)} sonrasına kaydırıldı"
        d = son + timedelta(days=(7 - son.weekday()) % 7 or 7)
        if not [e for e in ulke_etkinlikleri(ulke, bolge, d, d + timedelta(days=14), paket_dir)
                if e.tur in INDIRIM_TURLERI]:
            return d, neden
    return d, None


# ---------------------------------------------------------------- dalgalar

def dalgalar(sirali: List[Tuple[str, str, str, float]], saglamlik: str, firma: FirmaProfili, bas: date,
             paket_dir: Path = PAKET_DIR) -> Tuple[List[Dalga], List[str]]:
    """sirali: [(ulke, ad, bolge, puan)] puana göre. Dalga 1'de 1-2 ülke (sıralama kırılgansa ve bütçe yetiyorsa 2)."""
    if not sirali:
        return [], []
    test = firma.pazarlama_butcesi_usd * firma.test_payi_pct / 100
    notlar = []
    n1 = 1 if (saglamlik == "saglam" and (len(sirali) < 2 or sirali[0][3] - sirali[1][3] > 3)) else 2
    sigar = max(1, int(test // MIN_ULKE_TEST_BUTCESI))
    if sigar < n1:
        notlar.append(f"Test bütçesi (${test:,.0f}) iki ülkeye yetmiyor (ülke başına en az ${MIN_ULKE_TEST_BUTCESI:,.0f} "
                      "varsayıldı [K]); 1. dalgada tek ülke.")
    n1 = min(n1, sigar, len(sirali))
    gruplar = [sirali[:n1], sirali[n1:n1 + 2], sirali[n1 + 2:n1 + 4]]
    out = []
    for i, grup in enumerate(gruplar):
        if not grup:
            continue
        # sonraki dalga, önceki dalganın gerçek başlangıcından 8 hafta sonra (önceki ülke kaydırıldıysa o da kayar)
        d0 = out[-1].baslangic + timedelta(weeks=DALGA_ARALIK_HAFTA) if out else bas
        ul = []
        for u, ad, bolge, puan in grup:
            gt, kay = giris_tarihi(u, bolge, d0, paket_dir)
            _, zc, _ = zamanlama(u, bolge, gt, paket_dir)
            neden = [f"Öncelik puanı {puan:.0f}"] + ([kay] if kay else []) + zc[:2]
            ul.append(DalgaUlke(ulke=u, ad=ad, giris_tarihi=gt, neden=neden))
        kosul = ("Başlangıç: en yüksek puanlı ülke(ler)de 4 haftalık test." if i == 0 else
                 f"{i}. dalganın 6. haftasında sipariş başı reklam maliyeti birim kârın altındaysa geç; değilse mesajı "
                 "ve kanalı değiştirip testi uzat.")
        out.append(Dalga(no=i + 1, baslangic=min(x.giris_tarihi for x in ul), ulkeler=ul, kosul=kosul))
    kalan = sirali[n1 + 4:]
    if kalan:
        notlar.append("Şimdilik beklenen ülkeler: " + ", ".join(a for _, a, _, _ in kalan))
    return out, notlar


# ---------------------------------------------------------------- kanallar

def _yuzdelik(xs: List[float], p: float) -> float:
    s = sorted(xs)
    return s[int(p * (len(s) - 1))]


def kanal_plani(ulke: str, ad: str, butce: float, model: SatisModeli, fiyat_usd: float, nk: Optional[NetKar],
                aylik_kapasite: Optional[int] = None, tohum: int = 7, paket_dir: Path = PAKET_DIR) -> KanalPlani:
    t = teslim_tablosu(paket_dir).get(ulke, {})
    kat = float(t.get("reklam_maliyet_katsayi") or 1.0)
    rng = random.Random(tohum)
    satirlar, top = [], [0.0] * MC_DENEME
    kar_orta = (nk.kar_alt + nk.kar_ust) / 2 if nk else None
    for k in kanal_tablosu(paket_dir):
        pay = float(k.get(f"pay_{model}") or 0)
        if pay <= 0:
            continue
        b = butce * pay / 100
        er = erisim_tablosu(paket_dir).get((ulke, k.get("platform") or ""))
        satir = KanalSatiri(kanal=k["kanal"], ad=k["ad"], butce_usd=round(b, 0), dayanak=["K"], not_=k.get("not", ""))
        if er:
            satir.erisim_milyon = float(er["erisim_milyon"])
            satir.erisim_kaynak = {"ad": er["kaynak_adi"], "url": er["kaynak_url"], "yayin": er["yayin_tarihi"],
                                   "veri": er["veri_tarihi"], "not": er.get("not", "")}
            satir.dayanak = ["W", "K"]
        cpm = (float(k["cpm_alt_usd"]) * kat, float(k["cpm_ust_usd"]) * kat)
        if cpm[1] > 0:
            sip = []
            for i in range(MC_DENEME):
                c = rng.uniform(*cpm)
                ctr = rng.uniform(float(k["tiklama_alt_pct"]), float(k["tiklama_ust_pct"])) / 100
                cvr = rng.uniform(float(k["donusum_alt_pct"]), float(k["donusum_ust_pct"])) / 100
                o = b / c * 1000 * ctr * cvr
                sip.append(o)
                top[i] += o
            satir.siparis_p10, satir.siparis_p50, satir.siparis_p90 = (round(_yuzdelik(sip, p), 0) for p in (0.1, 0.5, 0.9))
            if satir.siparis_p50:
                satir.siparis_basi_maliyet_p50 = round(b / satir.siparis_p50, 1)
                if kar_orta is not None and satir.siparis_basi_maliyet_p50 > kar_orta:
                    satir.uyari = (f"Sipariş başı reklam maliyeti (~${satir.siparis_basi_maliyet_p50:,.0f}) birim kârı "
                                   f"(~${kar_orta:,.0f}) aşıyor: ilk siparişte zarar, tekrar alım gerekir")
        else:
            satir.not_ = (satir.not_ + ". Sonuç reklam modeliyle tahmin edilmez, ölçülerek öğrenilir.").lstrip(". ")
        satirlar.append(satir)
    ads = [s for s in satirlar if s.siparis_p50 is not None]
    plan = KanalPlani(
        ulke=ulke, ad=ad, test_butcesi_usd=round(butce, 0), satirlar=satirlar,
        toplam_siparis_p10=round(_yuzdelik(top, 0.1), 0) if ads else 0,
        toplam_siparis_p90=round(_yuzdelik(top, 0.9), 0) if ads else 0,
        varsayimlar=[f"Reklam maliyeti bu ülkede ABD/Batı Avrupa düzeyinin {kat:g} katı varsayıldı [K]",
                     "Bin gösterim maliyeti, tıklama ve satın alma oranları kanal varsayım dosyasından (aralık) [K]; "
                     f"{MC_DENEME} denemeyle P10-P90 verildi",
                     "Tanınmayan marka için ilk 4 hafta: kreatif ve mesaj testi; sonuçlar ölçülünce bu varsayımlar "
                     "gerçek verilerle değiştirilmeli"])
    if aylik_kapasite and plan.toplam_siparis_p90 > aylik_kapasite:
        plan.uyarilar.append(f"İyimser senaryoda 4 haftalık sipariş ({plan.toplam_siparis_p90:.0f}) aylık kapasiteyi "
                             f"({aylik_kapasite}) aşabilir")
    return plan
