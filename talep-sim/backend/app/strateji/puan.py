"""Ülke öncelik puanı ve sıralamanın sağlamlığı.

Puan dört bileşenden oluşur; her bileşen dayanağını taşır:
- talep   [S]  bölgenin simülasyon talep skoru (ülkeye aynen taşınır, ekranda yazılır)
- kar     [S][K] simülasyonun brüt marjı, kural eşiğiyle 0-100'e çevrilir
- ivme    [A][W][K] piyasa nabzı: tüketici güveni düzeyi ve yönü, enflasyon (reel alım gücü)
- giris   [K] gümrük, lojistik, dil; düzenlenebilir ülke dosyası (panel_data/strateji/ulkeler.csv)

Sahte kesinlik yok: ağırlıklar 500 kez rastgele oynatılır, verisi olmayan bileşen geniş aralıktan çekilir ve
her ülkenin ilk sırada kalma oranı ile sıra aralığı verilir. Fonksiyonlar saftır (test edilebilir).
"""
import random
from datetime import date
from typing import Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

from .nabiz import Gosterge, Nabiz, Ulke

VARSAYILAN_AGIRLIK = {"talep": 30.0, "kar": 30.0, "ivme": 20.0, "giris": 20.0}
BILESEN_AD = {"talep": "Talep uyumu", "kar": "Birim kâr", "ivme": "Pazar ivmesi", "giris": "Giriş kolaylığı"}
MARJ_ALT, MARJ_UST = 10.0, 60.0          # [K] marj %10 -> 0 puan, %60 -> 100 puan
VERI_YOK_NOTR = 50.0                      # [K] verisi olmayan bileşen nötr kabul edilir (eksik veri avantaj sağlamasın)
VERI_YOK_ARALIK = (35.0, 65.0)            # [K] verisi olmayan bileşen sağlamlık denemelerinde bu aralıktan çekilir
AGIRLIK_OYNAMA = (0.5, 1.5)               # [K] ağırlıklar bu katsayılarla oynatılır


class BolgeSonucu(BaseModel):
    bolge: str
    talep_skoru: float = Field(..., ge=0, le=100)
    fiyat_usd: Optional[float] = None
    marj_pct: Optional[float] = None


class SiralamaIstegi(BaseModel):
    bolgeler: List[BolgeSonucu]
    ulkeler: Optional[List[str]] = None
    agirliklar: Optional[Dict[str, float]] = None
    urun_adi: str = ""
    nabiz_id: Optional[str] = None
    deneme: int = Field(500, ge=50, le=5000)
    tohum: int = 42


class Bilesen(BaseModel):
    anahtar: str
    ad: str
    puan: Optional[float]
    dayanak: List[str]
    aciklama: str
    veri_yok: bool = False
    bayat: bool = False


class UlkePuani(BaseModel):
    ulke: str
    ad: str
    bolge: str
    puan: float
    sira: int
    bilesenler: List[Bilesen]
    ilk_sira_orani: float
    sira_araligi: Tuple[int, int]
    uyarilar: List[str] = []


class SiralamaSonucu(BaseModel):
    urun_adi: str
    nabiz_id: Optional[str]
    nabiz_tarihi: Optional[str]
    agirliklar: Dict[str, float]
    ulkeler: List[UlkePuani]
    saglamlik: str
    saglamlik_durumu: str      # saglam | kirilgan | belirsiz | yok
    deneme: int
    yontem: List[str]
    degisiklikler: List[dict] = []
    guncellenmeli: bool = False


def _clip(x, lo, hi):
    return max(lo, min(hi, x))


def _gosterge(gs: List[Gosterge], ulke: str, ad: str) -> Optional[Gosterge]:
    for g in gs:
        if g.ulke == ulke and g.gosterge == ad:
            return g
    return None


def ivme_bileseni(ulke: str, nabiz: Optional[Nabiz]) -> Bilesen:
    """Tüketici güveni (düzey + yön) ve enflasyondan [K] kuralıyla 0-100 ivme puanı."""
    gs = nabiz.gostergeler if nabiz else []
    guven, enf = _gosterge(gs, ulke, "tuketici_guveni"), _gosterge(gs, ulke, "enflasyon")
    if not guven and not enf:
        return Bilesen(anahtar="ivme", ad=BILESEN_AD["ivme"], puan=None, dayanak=["K"], veri_yok=True,
                       aciklama="Bu ülke için güncel güven/enflasyon verisi yok; puanda nötr 50 sayıldı, sağlamlık "
                                "denemelerinde 35-65 arası rastgele alındı.")
    puan, parcalar, dayanak = 50.0, [], []
    if guven:
        duzey = _clip((guven.deger + 15) * 0.8, -15, 15)
        yon_txt = ""
        if guven.gecmis:
            eski_donem, eski = guven.gecmis[0]
            fark = guven.deger - float(eski)
            puan += _clip(fark * 3, -15, 15)
            yon = "yükseliyor" if fark > 0.5 else "düşüyor" if fark < -0.5 else "yatay"
            yon_txt = f", {eski_donem}'den beri {yon} ({fark:+.1f})"
        puan += duzey
        parcalar.append(f"tüketici güveni {guven.deger:.1f} ({guven.donem}{yon_txt})")
        dayanak.append(guven.dayanak)
    if enf:
        ceza = _clip((enf.deger - 2.5) * 3, 0, 25)
        puan -= ceza
        parcalar.append(f"enflasyon %{enf.deger:.1f} ({enf.donem})" + (f", alım gücü cezası −{ceza:.0f}" if ceza else ""))
        dayanak.append(enf.dayanak)
    bayat = any(g and g.durum == "bayat" for g in (guven, enf))
    return Bilesen(anahtar="ivme", ad=BILESEN_AD["ivme"], puan=round(_clip(puan, 0, 100), 1),
                   dayanak=sorted(set(dayanak)) + ["K"], bayat=bayat,
                   aciklama="; ".join(parcalar) + ". Dönüşüm kuralı: 50 + güven düzeyi (±15) + güven yönü (±15) − "
                            "enflasyon 2,5 puanı aştıkça 3 kat ceza (en çok 25).")


def bilesenler(u: Ulke, b: BolgeSonucu, nabiz: Optional[Nabiz]) -> List[Bilesen]:
    talep = Bilesen(anahtar="talep", ad=BILESEN_AD["talep"], puan=round(b.talep_skoru, 1), dayanak=["S"],
                    aciklama=f"{b.bolge} bölgesinin simülasyon talep skoru. Simülasyon bölge düzeyinde; "
                             f"{u.ad} için aynı değer kullanıldı.")
    if b.marj_pct is None:
        kar = Bilesen(anahtar="kar", ad=BILESEN_AD["kar"], puan=None, dayanak=["S"], veri_yok=True,
                      aciklama="Analizde bu bölge için marj yok.")
    else:
        p = _clip((b.marj_pct - MARJ_ALT) / (MARJ_UST - MARJ_ALT), 0, 1) * 100
        fiyat = f"önerilen fiyat ${b.fiyat_usd:,.0f}, " if b.fiyat_usd else ""
        kar = Bilesen(anahtar="kar", ad=BILESEN_AD["kar"], puan=round(p, 1), dayanak=["S", "K"],
                      aciklama=f"{fiyat}brüt marj %{b.marj_pct:.0f} (simülasyon, {b.bolge}). Kural: %{MARJ_ALT:.0f} "
                               f"marj 0 puan, %{MARJ_UST:.0f} ve üstü 100 puan. Navlun, gümrük ve pazaryeri "
                               f"komisyonu henüz düşülmedi (sonraki aşama).")
    giris = Bilesen(anahtar="giris", ad=BILESEN_AD["giris"], puan=u.giris_kolayligi, dayanak=["K"],
                    aciklama=u.giris_gerekce + ("" if u.giris_dogrulandi else " (kural varsayımı, doğrulanmadı)"))
    return [talep, kar, ivme_bileseni(u.ulke, nabiz), giris]


def _puan(bs: List[Bilesen], w: Dict[str, float], doldur: Optional[Dict[str, float]] = None) -> float:
    top, ws = 0.0, 0.0
    for b in bs:
        v = b.puan if b.puan is not None else (doldur or {}).get(b.anahtar)
        if v is None:
            continue
        top += w.get(b.anahtar, 0) * v
        ws += w.get(b.anahtar, 0)
    return top / ws if ws else 0.0


def sirala(ist: SiralamaIstegi, ulke_listesi: List[Ulke], nabiz: Optional[Nabiz]) -> SiralamaSonucu:
    w = {**VARSAYILAN_AGIRLIK, **{k: float(v) for k, v in (ist.agirliklar or {}).items() if k in VARSAYILAN_AGIRLIK}}
    bolge = {b.bolge: b for b in ist.bolgeler}
    secili = [u for u in ulke_listesi if u.bolge in bolge and (not ist.ulkeler or u.ulke in ist.ulkeler)]
    rows = [(u, bilesenler(u, bolge[u.bolge], nabiz)) for u in secili]
    nominal = [(u, bs, _puan(bs, w, {b.anahtar: VERI_YOK_NOTR for b in bs if b.puan is None})) for u, bs in rows]
    nominal.sort(key=lambda x: -x[2])

    rng = random.Random(ist.tohum)
    ilk = {u.ulke: 0 for u, _, _ in nominal}
    siralar = {u.ulke: [] for u, _, _ in nominal}
    for _ in range(ist.deneme if nominal else 0):
        wd = {k: v * rng.uniform(*AGIRLIK_OYNAMA) for k, v in w.items()}
        puanlar = []
        for u, bs, _ in nominal:
            doldur = {b.anahtar: rng.uniform(*VERI_YOK_ARALIK) for b in bs if b.puan is None}
            puanlar.append((u.ulke, _puan(bs, wd, doldur)))
        puanlar.sort(key=lambda x: -x[1])
        ilk[puanlar[0][0]] += 1
        for i, (k, _) in enumerate(puanlar):
            siralar[k].append(i + 1)

    def aralik(xs):
        if not xs:
            return (1, 1)
        s = sorted(xs)
        return (s[int(0.1 * (len(s) - 1))], s[int(0.9 * (len(s) - 1))])

    out = []
    for i, (u, bs, p) in enumerate(nominal):
        uyar = [f"{b.ad}: bayat veri kullanıldı" for b in bs if b.bayat]
        uyar += [f"{b.ad}: veri yok" for b in bs if b.veri_yok]
        out.append(UlkePuani(ulke=u.ulke, ad=u.ad, bolge=u.bolge, puan=round(p, 1), sira=i + 1, bilesenler=bs,
                             ilk_sira_orani=round(ilk[u.ulke] / ist.deneme, 3), sira_araligi=aralik(siralar[u.ulke]),
                             uyarilar=uyar))
    saglamlik, durum = saglamlik_cumlesi(out, ist.deneme)
    return SiralamaSonucu(
        urun_adi=ist.urun_adi, nabiz_id=nabiz.id if nabiz else None, nabiz_tarihi=nabiz.olusturma if nabiz else None,
        agirliklar=w, ulkeler=out, saglamlik=saglamlik, saglamlik_durumu=durum, deneme=ist.deneme,
        yontem=[
            "Puan = bileşenlerin ağırlıklı ortalaması; verisi olmayan bileşen nötr 50 sayılır (eksik veri avantaj "
            "ya da ceza olmasın) [K].",
            f"Sağlamlık: ağırlıklar {ist.deneme} kez %50-%150 arası rastgele oynatıldı; verisi olmayan bileşen "
            "35-65 arası rastgele alındı [K].",
            "Talep ve marj bölge düzeyindeki simülasyondan gelir; aynı bölgedeki ülkeler arasındaki fark yalnızca "
            "pazar ivmesi ve giriş kolaylığından doğar.",
            "Navlun, gümrük, pazaryeri komisyonu, rekabet ve zamanlama bileşenleri sonraki aşamada eklenecek.",
        ])


def saglamlik_cumlesi(out: List[UlkePuani], n: int) -> Tuple[str, str]:
    if not out:
        return "Sıralanacak ülke yok.", "yok"
    if len(out) == 1:
        return f"Tek aday ülke var: {out[0].ad}.", "yok"
    a, b = out[0], out[1]
    k = round(a.ilk_sira_orani * n)
    if a.ilk_sira_orani >= 0.7:
        return (f"Sıralama sağlam: ağırlıklar {n} kez oynatıldığında {a.ad} {k} denemede ilk sırada.", "saglam")
    if a.ilk_sira_orani >= 0.4:
        return (f"Sıralama kırılgan: {a.ad} {n} denemenin {k}'inde ilk sırada, {b.ad} yakın "
                f"(%{b.ilk_sira_orani * 100:.0f}). İkisini birlikte test etmek mantıklı.", "kirilgan")
    return (f"Belirgin bir önde giden yok: {a.ad} yalnızca {n} denemenin {k}'inde ilk sırada. "
            f"İlk üç ülkeyi küçük bütçeyle birlikte test edin.", "belirsiz")
