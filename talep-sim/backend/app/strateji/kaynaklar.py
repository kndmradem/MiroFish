"""Piyasa nabzı için resmi veri kaynakları: okuyucular ve ayrıştırıcılar.

Ayrıştırıcılar saf fonksiyondur (test edilebilir); okuyucular httpx istemcisiyle ağa çıkar. Hiçbir okuyucu
müşteri verisi göndermez: istekte yalnızca ülke kodu ve gösterge kodu vardır.

Kaynak biçimleri 3 Aralık 2026'da canlı yanıtla kontrol edildi:
- TCMB günlük kur: https://www.tcmb.gov.tr/kurlar/today.xml
- Eurostat HICP: ECOICOP ver.2 ile `prc_hicp_minr` (eski `prc_hicp_manr` 2025 sonunda dondu)
- Eurostat tüketici güveni: `ei_bsco_m` (AB ülkeleri + Türkiye)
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
