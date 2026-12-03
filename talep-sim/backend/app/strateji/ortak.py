"""Pazara giriş S4: iş birliği adayları (pazaryeri, toptan platformu, fuar, destek, distribütör kanalı).

Sabit marka listesi yok: adaylar düzenlenebilir veri dosyasından (panel_data/strateji/ortaklar.csv) gelir ve her
satırın kaynak bağlantısı ile kontrol tarihi vardır. Bağlantısı olmayan satır "öneri" olarak işaretlenir.
Bağlantılar istendiğinde canlı kontrol edilir; açılmayan "link bozuk" olur. Kişi adı/iletişimi tutulmaz,
yalnızca şirket/kurum düzeyi.
"""
import asyncio
import csv
from datetime import date
from pathlib import Path
from typing import List, Optional

import httpx
from pydantic import BaseModel

from .nabiz import PAKET_DIR

TUR_AD = {"pazaryeri": "Pazaryeri", "toptan_platform": "Toptan platformu", "fuar": "Fuar",
          "distributor_kanali": "Distribütör bulma kanalı", "pazar_rehberi": "Pazar rehberi", "destek": "Devlet desteği"}
TUR_SIRA = list(TUR_AD)
ESKI_KONTROL_GUN = 90


class Ortak(BaseModel):
    ulkeler: List[str]
    tur: str
    tur_ad: str
    ad: str
    aciklama: str
    modeller: List[str]
    uygun: bool                      # firmanın satış modeline uyuyor mu
    nasil_baslanir: str
    kaynak_adi: str = ""
    kaynak_url: str = ""
    kontrol_tarihi: Optional[str] = None
    not_: str = ""
    durum: str                       # kaynakli | oneri | link_bozuk
    uyari: str = ""


class OrtakSonucu(BaseModel):
    model: str
    ulkeler: List[str]
    ortaklar: List[Ortak]
    eksik_ulkeler: List[str]         # hiç kaynaklı aday bulunamayan ülkeler
    link_kontrol: Optional[str] = None
    notlar: List[str]


def oku(paket_dir: Path = PAKET_DIR) -> List[dict]:
    p = paket_dir / "ortaklar.csv"
    if not p.exists():
        return []
    with p.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def ortaklar(ulkeler: List[str], model: str = "pazaryeri", paket_dir: Path = PAKET_DIR,
             bugun: Optional[date] = None) -> OrtakSonucu:
    bugun = bugun or date.today()
    secili = set(ulkeler)
    out = []
    for r in oku(paket_dir):
        ul = [x.strip() for x in (r.get("ulke") or "").split(";") if x.strip()]
        if "*" not in ul and not (secili & set(ul)):
            continue
        url = (r.get("kaynak_url") or "").strip()
        kt = (r.get("kontrol_tarihi") or "").strip() or None
        mods = [x.strip() for x in (r.get("modeller") or "").split(";") if x.strip()]
        durum = "kaynakli" if url.startswith("http") and kt else "oneri"
        uyari = ""
        if kt:
            try:
                if (bugun - date.fromisoformat(kt)).days > ESKI_KONTROL_GUN:
                    uyari = f"Kaynak {kt} tarihinde kontrol edildi; {ESKI_KONTROL_GUN} günden eski, yeniden kontrol edin"
            except ValueError:
                pass
        out.append(Ortak(ulkeler=["tümü"] if "*" in ul else sorted(secili & set(ul)), tur=r.get("tur", ""),
                         tur_ad=TUR_AD.get(r.get("tur", ""), r.get("tur", "")), ad=r.get("ad", ""),
                         aciklama=r.get("aciklama", ""), modeller=mods, uygun=model in mods,
                         nasil_baslanir=r.get("nasil_baslanir", ""), kaynak_adi=r.get("kaynak_adi", ""),
                         kaynak_url=url, kontrol_tarihi=kt, not_=r.get("not", ""), durum=durum, uyari=uyari))
    out.sort(key=lambda o: (not o.uygun, o.durum != "kaynakli",
                            TUR_SIRA.index(o.tur) if o.tur in TUR_SIRA else 99, o.ad))
    kapsanan = {u for o in out if o.durum == "kaynakli" and "tümü" not in o.ulkeler for u in o.ulkeler}
    return OrtakSonucu(
        model=model, ulkeler=sorted(secili), ortaklar=out, eksik_ulkeler=sorted(secili - kapsanan),
        notlar=["Liste sabit değil: panel_data/strateji/ortaklar.csv düzenlenerek genişletilir; her satıra kaynak "
                "bağlantısı ve kontrol tarihi gerekir, yoksa 'öneri' görünür.",
                "Kişi adı ve iletişim bilgisi tutulmaz; şirket/kurum düzeyinde aday ve ilk adım verilir.",
                "Komisyon, ücret ve fuar tarihleri değişir: karar vermeden önce kaynak sayfada kontrol edin."])


async def link_kontrol(s: OrtakSonucu, client: Optional[httpx.AsyncClient] = None, zaman_asimi: float = 10) -> OrtakSonucu:
    """Kaynak bağlantılarını açmayı dener (HEAD, olmazsa GET). 4xx/5xx ya da bağlantı hatası -> link_bozuk.
    403/405/429 (bot engeli) bozuk sayılmaz, 'doğrulanamadı' notu düşülür."""
    kendi = client is None
    client = client or httpx.AsyncClient(timeout=zaman_asimi, follow_redirects=True,
                                         headers={"User-Agent": "Mozilla/5.0 (link kontrol)"})
    sem = asyncio.Semaphore(4)

    async def bir(o: Ortak):
        if not o.kaynak_url:
            return
        async with sem:
            try:
                r = await client.head(o.kaynak_url)
                if r.status_code in (405, 501) or r.status_code >= 400:
                    r = await client.get(o.kaynak_url)
                kod = r.status_code
            except httpx.HTTPError as e:
                o.durum, o.uyari = "link_bozuk", f"Bağlantı açılmadı ({type(e).__name__})"
                return
        if kod in (401, 403, 429):
            o.uyari = f"Site otomatik kontrolü engelledi (HTTP {kod}); elle açıp kontrol edin"
        elif kod >= 400:
            o.durum, o.uyari = "link_bozuk", f"Bağlantı açılmadı (HTTP {kod})"
    try:
        await asyncio.gather(*(bir(o) for o in s.ortaklar))
    finally:
        if kendi:
            await client.aclose()
    s.link_kontrol = date.today().isoformat()
    return s
