"""Piyasa nabzı: ülke başına güncel göstergelerin tarihli, değiştirilmez anlık görüntüsü.

Her tazeleme yeni bir dosya yazar (`<STRATEJI_DIR>/nabiz/<id>.json`); strateji hangi görüntüyle hesaplandıysa
onun kimliğini taşır. Bir kaynağa ulaşılamazsa o kaynağın son bilinen değerleri "önceki görüntüden" notuyla
taşınır ve eskime kontrolü onları ayrıca işaretler. Hiçbir değer uydurulmaz: veri yoksa gösterge yoktur.
"""
import asyncio
import csv
import os
from calendar import monthrange
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional

import httpx
from pydantic import BaseModel

from . import kaynaklar as K
from .kaynaklar import Olcum

PAKET_DIR = Path(__file__).resolve().parents[2] / "panel_data" / "strateji"

# Gösterge -> (ekrandaki ad, birim, eskime sınırı gün). Sınır aşılınca "bayat".
GOSTERGELER = {
    "kur_try": ("1 birim yerel para = TL", "TL", 4),
    "enflasyon": ("Yıllık enflasyon", "%", 45),
    "enflasyon_giyim": ("Giyim-ayakkabı fiyat artışı (yıllık)", "%", 45),
    "tuketici_guveni": ("Tüketici güveni (denge)", "puan", 45),
}

# Tetikleyici eşikleri (kural varsayımı, ayarlanabilir)
ESIK_KUR_PCT = 5.0
ESIK_ENFLASYON_PUAN = 1.0
ESIK_GUVEN_PUAN = 3.0


class Ulke(BaseModel):
    ulke: str
    ad: str
    bolge: str
    para_birimi: str
    eurostat: str = ""
    giris_kolayligi: float
    giris_gerekce: str
    giris_dogrulandi: bool = False
    veri_notu: str = ""
    dil: str = "İngilizce"   # reklam dili; ";" ile birden fazla
    sehirler: str = ""       # panelde bu ülkeye ait persona şehirleri (";" ile); ilki ana şehir


class Gosterge(BaseModel):
    ulke: str
    gosterge: str
    ad: str
    birim: str
    deger: float
    donem: str
    dayanak: str
    kaynak_adi: str
    kaynak_url: str
    yayin_tarihi: Optional[str] = None
    tahmini: bool = False
    gecmis: List[List] = []
    not_: str = ""
    alt: str = ""
    onceki_goruntuden: bool = False
    durum: str = "taze"        # taze | bayat
    yas_gun: Optional[int] = None


class Nabiz(BaseModel):
    id: str
    olusturma: str
    kur_tarihi: Optional[str] = None
    kurlar: Dict[str, float] = {}
    gostergeler: List[Gosterge] = []
    hatalar: List[str] = []


def strateji_dir() -> Path:
    d = Path(os.getenv("STRATEJI_DIR") or Path(__file__).resolve().parents[2] / "strateji_data")
    (d / "nabiz").mkdir(parents=True, exist_ok=True)
    return d


def ulkeler(paket_dir: Path = PAKET_DIR) -> List[Ulke]:
    with (paket_dir / "ulkeler.csv").open(encoding="utf-8") as f:
        return [Ulke(**{**r, "giris_dogrulandi": r.get("giris_dogrulandi", "").strip().lower() in ("evet", "true", "1")})
                for r in csv.DictReader(f)]


def _donem_sonu(donem: str) -> Optional[date]:
    try:
        if len(donem) == 7:
            y, m = int(donem[:4]), int(donem[5:7])
            return date(y, m, monthrange(y, m)[1])
        return date.fromisoformat(donem[:10])
    except ValueError:
        return None


def eskime(g: Gosterge, bugun: date) -> Gosterge:
    sinir = GOSTERGELER.get(g.gosterge, ("", "", 45))[2]
    son = _donem_sonu(g.donem)
    yas = (bugun - son).days if son else None
    return g.model_copy(update={"yas_gun": yas, "durum": "bayat" if yas is None or yas > sinir else "taze"})


def _gosterge(o: Olcum) -> Gosterge:
    ad, birim, _ = GOSTERGELER.get(o.gosterge, (o.gosterge, "", 45))
    return Gosterge(ulke=o.ulke, gosterge=o.gosterge, ad=ad, birim=birim, deger=round(o.deger, 4), donem=o.donem,
                    dayanak=o.dayanak, kaynak_adi=o.kaynak_adi, kaynak_url=o.kaynak_url, yayin_tarihi=o.yayin_tarihi,
                    tahmini=o.tahmini, gecmis=[list(x) for x in o.gecmis], not_=o.not_, alt=o.alt)


def kur_olcumleri(tarih: str, kurlar: Dict[str, float], ulke_listesi: List[Ulke]) -> List[Olcum]:
    out = []
    for u in ulke_listesi:
        if u.ulke == "TR":
            for kod in ("USD", "EUR"):
                if kod in kurlar:
                    out.append(Olcum(ulke="TR", gosterge="kur_try", deger=kurlar[kod], donem=tarih, dayanak="A",
                                     kaynak_adi=f"TCMB günlük kur ({kod}/TRY, döviz satış)", kaynak_url=K.TCMB_URL,
                                     yayin_tarihi=tarih, alt=kod))
        elif u.para_birimi in kurlar:
            out.append(Olcum(ulke=u.ulke, gosterge="kur_try", deger=kurlar[u.para_birimi], donem=tarih, dayanak="A",
                             kaynak_adi=f"TCMB günlük kur ({u.para_birimi}/TRY, döviz satış)", kaynak_url=K.TCMB_URL,
                             yayin_tarihi=tarih, alt=u.para_birimi))
    return out


async def topla(client: httpx.AsyncClient, ulke_listesi: List[Ulke], paket_dir: Path = PAKET_DIR):
    """Tüm kaynakları paralel okur. Dönüş: (kur_tarihi, kurlar, ölçümler, hatalar, başarısız kaynaklar)."""
    hatalar, basarisiz, olcumler = [], set(), []
    kod_ulke = {u.eurostat: u.ulke for u in ulke_listesi if u.eurostat}
    geos = list(kod_ulke)
    gorevler = {
        "tcmb": K.tcmb_kurlar(client),
        "hicp": K.eurostat(client, K.EUROSTAT_HICP, K.hicp_params([g for g in geos if g != "TR"])),
        "hicp_giyim": K.eurostat(client, K.EUROSTAT_HICP, K.hicp_params([g for g in geos if g != "TR"], "CP03")),
        "guven": K.eurostat(client, K.EUROSTAT_GUVEN, K.guven_params(geos)),
    }
    if any(u.ulke == "US" for u in ulke_listesi):
        gorevler["bls"] = K.bls(client, date.today().year)
        gorevler["umich"] = K.umich(client)
    sonuc = await asyncio.gather(*gorevler.values(), return_exceptions=True)
    kur_tarihi, kurlar = None, {}
    for ad, r in zip(gorevler, sonuc):
        if isinstance(r, Exception):
            basarisiz.add(ad)
            hatalar.append(f"{ad}: kaynağa ulaşılamadı ({type(r).__name__}: {str(r)[:120]})")
            continue
        if ad == "tcmb":
            kur_tarihi, kurlar = r
            olcumler += kur_olcumleri(kur_tarihi, kurlar, ulke_listesi)
        elif ad in ("bls", "umich"):
            olcumler += r
        else:
            j, url = r
            gosterge = {"hicp": "enflasyon", "hicp_giyim": "enflasyon_giyim", "guven": "tuketici_guveni"}[ad]
            kaynak = {"hicp": "Eurostat HICP (prc_hicp_minr)", "hicp_giyim": "Eurostat HICP giyim-ayakkabı (CP03)",
                      "guven": "Eurostat / AB Komisyonu tüketici güveni (ei_bsco_m)"}[ad]
            olcumler += K.eurostat_olcumler(j, url, gosterge, kod_ulke, kaynak)
    # Elle girilen web kaynaklı veri: API'den aynı gösterge gelmediyse kullanılır
    var = {(o.ulke, o.gosterge) for o in olcumler}
    olcumler += [o for o in K.elle_veri_oku(paket_dir / "elle_veri.csv") if (o.ulke, o.gosterge) not in var]
    return kur_tarihi, kurlar, olcumler, hatalar, basarisiz


_KAYNAK_GOSTERGE = {"tcmb": {"kur_try"}, "hicp": {"enflasyon"}, "hicp_giyim": {"enflasyon_giyim"},
                    "guven": {"tuketici_guveni"}, "bls": {"enflasyon", "enflasyon_giyim"},
                    "umich": {"tuketici_guveni"}}


def goruntu_olustur(kur_tarihi, kurlar, olcumler: List[Olcum], hatalar, basarisiz, onceki: Optional[Nabiz],
                    simdi: Optional[datetime] = None) -> Nabiz:
    simdi = simdi or datetime.now()
    gs = [_gosterge(o) for o in olcumler]
    if onceki:  # ulaşılamayan kaynağın son bilinen değerleri taşınır (etiketli)
        tasinacak = set().union(*[_KAYNAK_GOSTERGE[k] for k in basarisiz]) if basarisiz else set()
        var = {(g.ulke, g.gosterge, g.alt) for g in gs}
        for g in onceki.gostergeler:
            if g.gosterge in tasinacak and (g.ulke, g.gosterge, g.alt) not in var:
                gs.append(g.model_copy(update={"onceki_goruntuden": True}))
        if "tcmb" in basarisiz:
            kur_tarihi, kurlar = onceki.kur_tarihi, onceki.kurlar
    nid = simdi.strftime("%Y%m%d-%H%M%S")
    return Nabiz(id=nid, olusturma=simdi.isoformat(timespec="seconds"), kur_tarihi=kur_tarihi, kurlar=kurlar,
                 gostergeler=gs, hatalar=hatalar)


def _klasor(d: Optional[Path]) -> Path:
    k = (d or strateji_dir()) / "nabiz"
    k.mkdir(parents=True, exist_ok=True)
    return k


def kaydet(n: Nabiz, d: Optional[Path] = None) -> Path:
    p = _klasor(d) / f"{n.id}.json"
    p.write_text(n.model_dump_json(indent=1), encoding="utf-8")
    return p


def oku(nid: str, d: Optional[Path] = None) -> Optional[Nabiz]:
    p = _klasor(d) / f"{Path(nid).name}.json"
    return Nabiz.model_validate_json(p.read_text(encoding="utf-8")) if p.exists() else None


def son(d: Optional[Path] = None) -> Optional[Nabiz]:
    files = sorted(_klasor(d).glob("*.json"))
    return Nabiz.model_validate_json(files[-1].read_text(encoding="utf-8")) if files else None


def eskime_uygula(n: Nabiz, bugun: Optional[date] = None) -> Nabiz:
    bugun = bugun or date.today()
    return n.model_copy(update={"gostergeler": [eskime(g, bugun) for g in n.gostergeler]})


async def tazele(client: Optional[httpx.AsyncClient] = None, d: Optional[Path] = None,
                 paket_dir: Path = PAKET_DIR) -> Nabiz:
    own = client is None
    client = client or httpx.AsyncClient(timeout=20, headers={"User-Agent": "talep-sim/1.0"})
    try:
        res = await topla(client, ulkeler(paket_dir), paket_dir)
    finally:
        if own:
            await client.aclose()
    n = goruntu_olustur(*res, onceki=son(d))
    kaydet(n, d)
    return n


# ---------------------------------------------------------------- Değişiklikler / tetikleyiciler

class Degisiklik(BaseModel):
    ulke: str
    gosterge: str
    eski: Optional[float]
    yeni: Optional[float]
    eski_donem: Optional[str] = None
    yeni_donem: Optional[str] = None
    tetik: bool
    cumle: str


def _anahtar(g: Gosterge):
    return (g.ulke, g.gosterge, g.alt)


def degisiklikler(eski: Nabiz, yeni: Nabiz, ad: Dict[str, str]) -> List[Degisiklik]:
    """Stratejinin dayandığı görüntü ile güncel görüntü arasındaki anlamlı farklar."""
    e = {_anahtar(g): g for g in eski.gostergeler}
    out = []
    for g in yeni.gostergeler:
        o = e.get(_anahtar(g))
        u = ad.get(g.ulke, g.ulke)
        if o is None or (o.deger == g.deger and o.donem == g.donem):
            continue
        if g.gosterge == "kur_try":
            pct = (g.deger / o.deger - 1) * 100 if o.deger else 0
            tetik = abs(pct) >= ESIK_KUR_PCT
            cumle = f"{u}: {g.alt}/TRY {o.deger:.2f} → {g.deger:.2f} (%{pct:+.1f})"
        elif g.gosterge.startswith("enflasyon"):
            fark = g.deger - o.deger
            tetik = abs(fark) >= ESIK_ENFLASYON_PUAN
            cumle = f"{u}: {g.ad.lower()} %{o.deger:.1f} ({o.donem}) → %{g.deger:.1f} ({g.donem})"
        else:
            fark = g.deger - o.deger
            tetik = abs(fark) >= ESIK_GUVEN_PUAN
            cumle = f"{u}: tüketici güveni {o.deger:.1f} ({o.donem}) → {g.deger:.1f} ({g.donem})"
        out.append(Degisiklik(ulke=g.ulke, gosterge=g.gosterge, eski=o.deger, yeni=g.deger, eski_donem=o.donem,
                              yeni_donem=g.donem, tetik=tetik, cumle=cumle))
    return sorted(out, key=lambda x: not x.tetik)
