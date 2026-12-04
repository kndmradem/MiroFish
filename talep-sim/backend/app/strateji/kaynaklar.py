"""Piyasa nabzı için resmi veri kaynakları: okuyucular ve ayrıştırıcılar.

Ayrıştırıcılar saf fonksiyondur (test edilebilir); okuyucular httpx istemcisiyle ağa çıkar. Hiçbir okuyucu
müşteri verisi göndermez: istekte yalnızca ülke kodu ve gösterge kodu vardır.

Kaynak biçimleri 3 Aralık 2026'da canlı yanıtla kontrol edildi:
- TCMB günlük kur: https://www.tcmb.gov.tr/kurlar/today.xml
- Eurostat HICP: ECOICOP ver.2 ile `prc_hicp_minr` (eski `prc_hicp_manr` 2025 sonunda dondu)
- Eurostat tüketici güveni: `ei_bsco_m` (AB ülkeleri + Türkiye)
- ABD TÜFE: BLS Public API v1 (anahtarsız), seriler CUUR0000SA0 (genel) ve CUUR0000SAA (giyim); Ekim 2025
  bütçe kesintisi yüzünden yayımlanmadı, yıllık değişim bu yüzden iki yılı da olan en son aydan hesaplanır
- ABD tüketici güveni: Michigan Üniversitesi Surveys of Consumers tbmics.csv (ay, yıl, endeks)
"""
import csv
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import httpx

TCMB_URL = "https://www.tcmb.gov.tr/kurlar/today.xml"
EUROSTAT_BASE = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
EUROSTAT_HICP = "prc_hicp_minr"
EUROSTAT_GUVEN = "ei_bsco_m"
BLS_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
BLS_SERILER = {"CUUR0000SA0": ("enflasyon", "BLS TÜFE (CPI-U, tüm kalemler)"),
               "CUUR0000SAA": ("enflasyon_giyim", "BLS TÜFE giyim (CPI-U apparel)")}
UMICH_URL = "https://www.sca.isr.umich.edu/files/tbmics.csv"
UMICH_UZUN_ORTALAMA = 85.0   # 1978 sonrası ortalamaya yakın [K]


@dataclass
class Olcum:
    """Tek bir gösterge değeri ve dayanağı."""
    ulke: str
    gosterge: str            # kur_usd, kur_eur, enflasyon, enflasyon_giyim, tuketici_guveni
    deger: float
    donem: str               # "2026-11" (aylık) ya da "2026-12-02" (günlük)
    dayanak: str             # "A" resmi API, "W" web kaynağı (elle girildi)
    kaynak_adi: str
    kaynak_url: str
    yayin_tarihi: Optional[str] = None
    tahmini: bool = False    # kaynak "öncü/tahmini" dediyse (Eurostat status "e")
    gecmis: List[Tuple[str, float]] = field(default_factory=list)  # önceki dönemler (eğilim için)
    not_: str = ""
    alt: str = ""            # aynı göstergenin alt anahtarı (ör. kur için para birimi)


# ---------------------------------------------------------------- TCMB

def tcmb_ayristir(xml_text: str) -> Tuple[str, Dict[str, float]]:
    """TCMB today.xml -> (tarih ISO, {para birimi: 1 birimin TL karşılığı, döviz satış}).

    Satış kuru kullanılır (ihracatçı için fiyatlama tarafı tartışmalı; ekranda yazılır). Unit 100 olan
    (JPY) kurlar 1 birime çevrilir.
    """
    root = ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
    tarih_tr = root.attrib.get("Tarih", "")
    tarih = datetime.strptime(tarih_tr, "%d.%m.%Y").date().isoformat() if tarih_tr else ""
    kurlar: Dict[str, float] = {}
    for c in root.findall("Currency"):
        kod = c.attrib.get("CurrencyCode") or c.attrib.get("Kod")
        satis = (c.findtext("ForexSelling") or "").strip()
        birim = (c.findtext("Unit") or "1").strip()
        if not kod or not satis:
            continue
        try:
            kurlar[kod] = float(satis) / float(birim or 1)
        except ValueError:
            continue
    return tarih, kurlar


async def tcmb_kurlar(client: httpx.AsyncClient) -> Tuple[str, Dict[str, float]]:
    r = await client.get(TCMB_URL)
    r.raise_for_status()
    return tcmb_ayristir(r.text)


# ---------------------------------------------------------------- Eurostat (JSON-stat 2.0)

def jsonstat_seriler(j: dict, boyut: str = "geo", sabit: Optional[Dict[str, str]] = None
                     ) -> Dict[str, List[Tuple[str, float, Optional[str]]]]:
    """JSON-stat 2.0 veri kümesini {geo: [(dönem, değer, durum)]} biçimine çevirir (eskiden yeniye).

    `boyut` ve zaman dışındaki boyutlarda tek değer olmalı; birden çok değer varsa `sabit` ile seçilir
    (ör. {"coicop18": "CP03"}).
    """
    sabit = sabit or {}
    ids, size = j.get("id") or [], j.get("size") or []
    if boyut not in ids or "time" not in ids:
        return {}
    dims = j["dimension"]
    idx = {d: {v: k for k, v in dims[d]["category"]["index"].items()} for d in ids}
    taban = 0
    strides, s = [], 1
    for n in reversed(size):
        strides.append(s)
        s *= n
    strides = list(reversed(strides))
    for d, n, st in zip(ids, size, strides):
        if d in (boyut, "time"):
            continue
        if d in sabit:
            taban += dims[d]["category"]["index"][sabit[d]] * st
        elif n != 1:
            raise ValueError(f"{d} boyutunda birden çok değer var; `sabit` ile seçilmeli")
    gi, ti = ids.index(boyut), ids.index("time")
    values, status = j.get("value") or {}, j.get("status") or {}
    out: Dict[str, List[Tuple[str, float, Optional[str]]]] = {}
    for g_pos, g in idx[boyut].items():
        rows = []
        for t_pos in sorted(idx["time"]):
            flat = taban + g_pos * strides[gi] + t_pos * strides[ti]
            v = values.get(str(flat))
            if v is None:
                continue
            rows.append((idx["time"][t_pos], float(v), status.get(str(flat))))
        out[g] = rows
    return out


def _eurostat_url(veri: str, params: List[Tuple[str, str]]) -> str:
    return EUROSTAT_BASE + veri + "?" + "&".join(f"{k}={v}" for k, v in params)


async def eurostat(client: httpx.AsyncClient, veri: str, params: List[Tuple[str, str]]) -> Tuple[dict, str]:
    url = _eurostat_url(veri, params)
    r = await client.get(url)
    r.raise_for_status()
    return r.json(), url


def hicp_params(geos: List[str], coicop: str = "TOTAL", son: int = 4) -> List[Tuple[str, str]]:
    return [("geo", g) for g in geos] + [("coicop18", coicop), ("unit", "RCH_A"), ("lastTimePeriod", str(son))]


def guven_params(geos: List[str], son: int = 4) -> List[Tuple[str, str]]:
    return [("geo", g) for g in geos] + [("indic", "BS-CSMCI"), ("s_adj", "SA"), ("unit", "BAL"),
                                        ("lastTimePeriod", str(son))]


def eurostat_olcumler(j: dict, url: str, gosterge: str, kod_ulke: Dict[str, str], kaynak_adi: str,
                      sabit: Optional[Dict[str, str]] = None) -> List[Olcum]:
    """Eurostat yanıtından her ülke için son dönemin ölçümü (önceki dönemler `gecmis`te)."""
    yayin = (j.get("updated") or "")[:10] or None
    out = []
    for geo, rows in jsonstat_seriler(j, sabit=sabit).items():
        if not rows or geo not in kod_ulke:
            continue
        donem, deger, durum = rows[-1]
        out.append(Olcum(ulke=kod_ulke[geo], gosterge=gosterge, deger=deger, donem=donem, dayanak="A",
                         kaynak_adi=kaynak_adi, kaynak_url=url, yayin_tarihi=yayin, tahmini=durum == "e",
                         gecmis=[(p, v) for p, v, _ in rows[:-1]]))
    return out


# ---------------------------------------------------------------- ABD (BLS, Michigan)

def bls_ayristir(j: dict, url: str = BLS_URL) -> List[Olcum]:
    """BLS yanıtından yıllık % değişim. Eksik ay ('-') atlanır; iki yılı da olan en son ay kullanılır."""
    if j.get("status") != "REQUEST_SUCCEEDED":
        raise ValueError(f"BLS: {j.get('status')} {j.get('message')}")
    out = []
    for seri in j.get("Results", {}).get("series", []):
        sid = seri.get("seriesID")
        if sid not in BLS_SERILER:
            continue
        deger = {}
        for d in seri.get("data", []):
            if not str(d.get("period", "")).startswith("M") or d.get("period") == "M13":
                continue
            try:
                deger[(int(d["year"]), int(d["period"][1:]))] = float(d["value"])
            except (KeyError, ValueError):
                continue
        yillik = sorted(((y, m), v / deger[(y - 1, m)] * 100 - 100) for (y, m), v in deger.items() if (y - 1, m) in deger)
        if not yillik:
            continue
        son_ay = max(deger)
        (y, m), v = yillik[-1]
        gosterge, ad = BLS_SERILER[sid]
        not_ = ""
        if (y, m) != son_ay:
            not_ = (f"{son_ay[0]}-{son_ay[1]:02d} yayımlandı ama bir yıl önceki ay yok (BLS o ayı yayımlamadı); "
                    f"yıllık değişim {y}-{m:02d} için")
        out.append(Olcum(ulke="US", gosterge=gosterge, deger=round(v, 1), donem=f"{y}-{m:02d}", dayanak="A",
                         kaynak_adi=ad, kaynak_url=f"https://data.bls.gov/timeseries/{sid}",
                         gecmis=[(f"{a}-{b:02d}", round(x, 1)) for (a, b), x in yillik[-4:-1]], not_=not_))
    return out


async def bls(client: httpx.AsyncClient, yil: int) -> List[Olcum]:
    r = await client.post(BLS_URL, json={"seriesid": list(BLS_SERILER), "startyear": str(yil - 2), "endyear": str(yil)})
    r.raise_for_status()
    return bls_ayristir(r.json())


_AYLAR = {a: i + 1 for i, a in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                           "september", "october", "november", "december"])}


def umich_ayristir(text: str) -> List[Olcum]:
    """tbmics.csv: başlık satırlarından sonra 'Ay,Yıl,Endeks'. Endeks 1966=100; AB bakiyesiyle aynı ölçek değil."""
    rows = []
    for line in text.splitlines():
        p = [x.strip().strip('"') for x in line.split(",")]
        if len(p) < 3 or p[0].lower() not in _AYLAR:
            continue
        try:
            rows.append((f"{int(p[1])}-{_AYLAR[p[0].lower()]:02d}", float(p[2])))
        except ValueError:
            continue
    rows.sort()
    if not rows:
        return []
    donem, deger = rows[-1]
    return [Olcum(ulke="US", gosterge="tuketici_guveni", deger=deger, donem=donem, dayanak="A",
                  kaynak_adi="Michigan Üniversitesi tüketici güveni endeksi", kaynak_url=UMICH_URL,
                  gecmis=rows[-4:-1], alt="umich",
                  not_=f"Endeks (1966=100), AB bakiyesiyle aynı ölçek değil; uzun dönem ortalaması ~{UMICH_UZUN_ORTALAMA:.0f}")]


async def umich(client: httpx.AsyncClient) -> List[Olcum]:
    r = await client.get(UMICH_URL)
    r.raise_for_status()
    return umich_ayristir(r.text)


# ---------------------------------------------------------------- Elle girilen (web kaynaklı) veri

def elle_veri_oku(path: Path) -> List[Olcum]:
    """API'si olmayan göstergeler (ör. TÜİK TÜFE, EVDS anahtarı yokken): link ve yayın tarihi zorunlu."""
    if not path.exists():
        return []
    out = []
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            url = (row.get("kaynak_url") or "").strip()
            yayin = (row.get("yayin_tarihi") or "").strip()
            if not url.startswith("http") or not yayin:
                continue  # kaynaksız ya da tarihsiz bilgi alınmaz
            try:
                deger = float(row["deger"])
                date.fromisoformat(yayin)
            except (KeyError, ValueError):
                continue
            out.append(Olcum(ulke=row["ulke"].strip(), gosterge=row["gosterge"].strip(), deger=deger,
                             donem=row["donem"].strip(), dayanak="W", kaynak_adi=row.get("kaynak_adi", "").strip(),
                             kaynak_url=url, yayin_tarihi=yayin, not_=(row.get("not") or "").strip()))
    return out
