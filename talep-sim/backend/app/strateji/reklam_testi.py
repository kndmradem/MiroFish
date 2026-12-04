"""Pazara giriş S3: reklam varyantlarını panel ajanlarında test edip en iyi reklamı ve hedef kitleyi seçmek.

Akış (ülke başına):
1. Mesaj açıları bugünkü piyasa verisinden seçilir (mesaj.py, [K]).
2. LLM her açıdan bir, toplam N reklam varyantı yazar (ülke dilinde + Türkçe çevirisi) [L].
3. Bölgenin persona kütüphanesinden, ürünün hedef kitlesine göre panel örneklenir. Ülkeye ait şehirlerdeki
   segmentler kendi şehirleriyle kalır; diğerleri ülkenin ana şehrine uyarlanır (ekranda yazılır).
4. Her ajan tüm varyantları kendine özgü rastgele sırayla görür (sıra etkisi olmasın) ve her biri için 0-10
   dikkat / tıklama / satın alma puanı ve kısa neden verir; sonra en beğendiğini seçer [S].
5. Varyant başına ortalama ve 1000 yeniden örneklemeyle P10-P90 aralığı; kazananın önde kalma oranı.
6. Kazanan reklama en çok karşılık veren kitle: segment, yaş grubu ve cinsiyet kırılımı (n ile).

Panel küçüktür (varsayılan 8-12 kişi): sonuçlar kesin değil, yön göstericidir; ekranda aralık ve n yazar.
"""
import asyncio
import re
import hashlib
import random
from datetime import date
from statistics import mean
from typing import Dict, List, Optional, Sequence, Tuple

from pydantic import BaseModel

from .. import audience as audlib
from ..services.llm import KaliciLLMError
from ..panel import prompts as PP
from ..panel.engine import member_label
from ..panel.library import PanelMember, PanelStore, sample_panel
from . import mesaj as M
from .nabiz import Nabiz, Ulke

HARFLER = "ABCDEF"
YENIDEN_ORNEKLEME = 1000
MIN_GECERLI = 4


class Varyant(BaseModel):
    id: str
    aci: str
    aci_baslik: str
    dil: str
    baslik: str
    metin: str
    ceviri: str
    onerilen_kitle: str = ""      # LLM'in yazarken hedeflediği kitle [L]
    dayanak: List[str] = ["L"]


class AjanCevabi(BaseModel):
    kisi: str                     # "Kadın, 34 · Riyad · Muhafazakâr şık"
    segment: str
    yas: int
    kadin: bool
    puanlar: Dict[str, Dict[str, float]]   # varyant -> {dikkat, tiklama, satin_alma}
    nedenler: Dict[str, str]
    en_iyi: str
    sira: List[str]               # gösterilen sıra


class VaryantSonucu(BaseModel):
    id: str
    n: int
    dikkat: float
    tiklama: float
    satin_alma: float
    satin_alma_p10: float
    satin_alma_p90: float
    tercih_orani: float
    one_cikan_nedenler: List[str]


class KitleSatiri(BaseModel):
    grup: str                     # "Segment: Muhafazakâr şık (Riyad)" / "Yaş 25-34" / "Kadın"
    tur: str                      # segment | yas | cinsiyet
    n: int
    satin_alma: float
    tercih_ettigi: str            # bu grubun en yüksek puan verdiği varyant
    tercih_puani: float = 0       # o varyanta verdiği satın alma puanı


class ReklamTestiSonucu(BaseModel):
    ulke: str
    ad: str
    tarih: str
    nabiz_id: Optional[str] = None
    acilar: List[M.MesajAcisi]
    varyantlar: List[Varyant]
    sonuclar: List[VaryantSonucu]          # satın alma ortalamasına göre sıralı
    kazanan: Optional[str] = None
    kazanan_saglamlik: float = 0           # yeniden örneklemelerde önde kalma oranı
    saglamlik_cumlesi: str = ""
    hedef_kitle: List[KitleSatiri] = []    # kazanan reklam için, satın almaya göre sıralı
    en_dogru_kitle: str = ""
    panel_notu: List[str] = []
    cevaplar: List[AjanCevabi] = []
    gecersiz: int = 0
    uyarilar: List[str] = []


# ---------------------------------------------------------------- varyant üretimi [L]

VARYANT_SISTEM = (
    "Sen moda markaları için performans reklamı yazan deneyimli bir metin yazarısın. Sadece JSON dön. "
    "Uydurma fiyat, indirim, ödül, sertifika, kargo vaadi ya da iddia yazma; yalnızca verilen bilgiyi kullan. "
    "Varyantlar birbirinden gerçekten farklı olsun: farklı vaat, farklı hedef kitle, farklı ton."
)


def varyant_istemi(urun_adi: str, urun_ozeti: str, fiyat_usd: Optional[float], u: Ulke, dil: str,
                   acilar: Sequence[M.MesajAcisi], kitle: str, n: int) -> str:
    satir = "\n".join(f"- {a.anahtar}: {a.baslik}. Vaat: {a.vaat}. Neden şimdi: "
                      + "; ".join(g.metin for g in a.gerekce) for a in acilar)
    return (f"Ürün: {urun_adi}\nÜrün özeti: {urun_ozeti or '-'}\n"
            + (f"Satış fiyatı: yaklaşık ${fiyat_usd:,.0f}\n" if fiyat_usd else "")
            + f"Ürünün hedef kitlesi: {kitle or 'belirtilmedi'}\nÜlke: {u.ad}\nReklam dili: {dil}\n"
            f"Mesaj açıları (bugünkü piyasa verisinden):\n{satir}\n\n"
            f"{n} reklam varyantı yaz. Her biri bir açıya dayansın (açılar bitince en güçlü açıyı farklı bir kitleye "
            "yönelt). Başlık en çok 40, metin en çok 125 karakter, ikisi de {dil}. Her varyant için kimi hedeflediğini "
            "Türkçe tek cümleyle 'onerilen_kitle' alanına yaz (yaş, yaşam tarzı, alım nedeni; boş bırakma). KURALLAR: her varyantın "
            "başlığı ve metni diğerlerinden farklı olsun (aynı metni tekrar etme); başlık ve metin tamamen {dil} olsun, "
            "içine Türkçe ya da başka dilden kelime karıştırma; ürünün adını da {dil} karşılığıyla yaz (Türkçe ürün adını aynen "
            "kullanma); başlık bu ürüne uysun (başka ürün türünü çağrıştırmasın); "
            "indirim, yüzde, ücretsiz kargo, 'sınırlı süre' gibi verilmemiş bir kampanya vaadi yazma; ürün özetinde olmayan "
            "malzeme ya da özellik iddiası yazma (ör. yün karışımı ürüne 'saf yün', '%100 yün', 'kaşmir' deme; özette yoksa "
            "'su geçirmez', 'organik', 'el yapımı' gibi iddia yok); ürün adı için bu ülkenin e-ticaret sitelerinde en yaygın "
            "kullanılan kelimeyi seç (ör. Körfez Arapçasında hırka için 'كارديغان'); 'ceviri' alanı reklamın TÜRKÇE çevirisi olsun (İngilizce "
            "değil); takvim tarihleri yaklaşık olduğu için reklama gün/ay tarihi yazma. Şema: "
            '{"varyantlar": [{"aci": str, "baslik": str, "metin": str, "ceviri": str, "onerilen_kitle": str}]}'
            ).replace("{dil}", dil)


_YAZI = {"Arapça": "arap", "Rusça": "kiril", "Kazakça": "kiril", "Özbekçe": "latin"}
_TR_HARF = set("çğıöşüÇĞİÖŞÜ")
_TR_KELIME = {"ve", "bir", "için", "bu", "ile", "çok", "yeni", "sizin", "senin", "her", "olan", "daha", "gibi"}


def _harf_yazisi(ch: str) -> Optional[str]:
    o = ord(ch)
    if 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F or 0xFB50 <= o <= 0xFEFF:
        return "arap"
    if 0x0400 <= o <= 0x04FF:
        return "kiril"
    if ch.isalpha():
        return "latin"
    return None


def dil_sorunu(metin: str, dil: str) -> str:
    """Reklam metni beklenen dilde mi? Karışık dil (ör. Arapçanın içinde Türkçe) varsa açıklama döner."""
    yazi = _YAZI.get(dil, "latin")
    harfler = [y for y in (_harf_yazisi(c) for c in metin) if y]
    if not harfler:
        return "metin boş"
    yabanci = sum(1 for y in harfler if y != yazi) / len(harfler)
    if yabanci > 0.2:   # marka adı gibi kısa Latin parçalara izin; fazlası karışık dil
        return f"{dil} metnin %{yabanci * 100:.0f}'i başka alfabe"
    for w in metin.split():   # tek kelimenin içinde iki alfabe (ör. "زiyارتك") bozuk üretimdir
        if len({y for y in (_harf_yazisi(c) for c in w) if y}) > 1:
            return f"'{w}' kelimesinde iki alfabe karışmış"
    kel = {w.strip(".,!?:;\"'").lower() for w in metin.split()}
    if dil == "İngilizce":   # İngilizcede ç, ğ, ı, ö, ş, ü yok: varsa Türkçe kelime sızmıştır (ör. "New hırka")
        tr = [w for w in metin.split() if set(w) & _TR_HARF]
        if tr:
            return f"İngilizce metinde Türkçe kelime var ('{tr[0].strip('.,!?:;')}')"
    if dil not in ("Türkçe", "Azerbaycan Türkçesi") and (kel & _TR_KELIME or (yazi != "latin" and set(metin) & _TR_HARF)):
        return f"{dil} metinde Türkçe kelime var"
    return ""


_TEKLIF = re.compile(r"\d+\s*%|%\s*\d+|\b(off|discount|sale|limited[- ]time|free shipping|indirim|скидк\w*|خصم|تخفيض)\b",
                     re.IGNORECASE)


_IDDIA = {"saf": "saf", "%100": "%100", "yüzde yüz": "%100", "kaşmir": "kaşmir", "ipek": "ipek", "organik": "organik",
          "el yapımı": "el yapımı", "su geçirmez": "su geçirmez", "merinos": "merinos", "keten": "keten",
          "deri": "deri", "pamuklu": "pamuk", "pamuk": "pamuk"}


def uydurma_iddia(ceviri: str, urun: str) -> str:
    """Türkçe çeviride, ürün adı/özetinde geçmeyen malzeme ya da özellik iddiası var mı (ör. karışıma 'saf yün')."""
    c, u = f" {ceviri.lower()} ", f" {urun.lower()} "
    for k, kok in _IDDIA.items():
        if re.search(rf"(?<!\w){re.escape(k)}(?!\w)", c) and kok not in u:
            return f"ürün özetinde olmayan iddia ('{k}')"
    if "karışım" in u and ("saf " in c or "%100" in c or "yüzde yüz" in c):
        return "karışım ürüne saf/%100 deniyor"
    return ""


def uydurma_teklif(metin: str) -> str:
    """Kullanıcı kampanya girmedi: indirim/süre sınırı vaadi uydurmadır, yayına girerse yanıltır."""
    m = _TEKLIF.search(metin)
    return f"girilmemiş bir indirim/kampanya vaat ediyor ('{m.group(0)}')" if m else ""


def _kelimeler(x: str) -> set:
    return {w.strip(".,!?:;\"'()").lower() for w in x.split()}


def _imza(x: str) -> str:
    return "".join(c for c in x.lower() if c.isalnum())


def ceviri_sorunu(ceviri: str) -> str:
    if not ceviri.strip():
        return "Türkçe çeviri yok"
    kel = {w.strip(".,!?:;\"'").lower() for w in ceviri.split()}
    if not (set(ceviri) & _TR_HARF) and not (kel & _TR_KELIME):
        return "çeviri Türkçe görünmüyor"
    return ""


def ulke_dilleri(u: Ulke) -> List[str]:
    """ulkeler.csv'deki reklam dilleri, öncelik sırasıyla (ör. BAE: Arapça, İngilizce)."""
    return [d.strip() for d in u.dil.split(";") if d.strip()] or ["İngilizce"]


async def varyant_uret(llm, urun_adi: str, urun_ozeti: str, fiyat_usd: Optional[float], u: Ulke,
                       acilar: List[M.MesajAcisi], kitle: str, n: int = 4, deneme: int = 3,
                       dil: Optional[str] = None) -> Tuple[List[Varyant], List[str]]:
    """Varyantları yazdırır; dili karışık ya da çevirisi Türkçe olmayanı eler ve eksik kalanı yeniden ister."""
    dil = (dil or ulke_dilleri(u)[0]).strip()
    baslik = {a.anahtar: a.baslik for a in acilar}
    out: List[Varyant] = []
    elenen: List[str] = []
    for i in range(deneme):
        eksik = n - len(out)
        if eksik <= 0:
            break
        istem = varyant_istemi(urun_adi, urun_ozeti, fiyat_usd, u, dil, acilar, kitle, eksik)
        if elenen:
            istem += ("\n\nÖNCEKİ DENEMEDE ELENENLER (aynı hatayı yapma): " + " | ".join(elenen[-4:]))
        try:
            j = await llm.chat_json(VARYANT_SISTEM, istem)
        except KaliciLLMError:
            raise   # kredi/anahtar hatası: yeniden denemek ya da başka dile geçmek işe yaramaz
        except Exception as e:  # noqa: BLE001
            elenen.append(f"model hatası: {str(e)[:80]}")
            continue
        for t in (j.get("varyantlar") if isinstance(j, dict) else None) or []:
            if len(out) >= min(n, len(HARFLER)):
                break
            if not isinstance(t, dict) or not str(t.get("baslik", "")).strip() or not str(t.get("metin", "")).strip():
                continue
            sorun = dil_sorunu(f"{t['baslik']} {t['metin']}", dil) or ceviri_sorunu(str(t.get("ceviri", "")))
            if not sorun and dil not in ("Türkçe", "Azerbaycan Türkçesi"):   # ürün adı çevrilmeden kalmış mı
                ad = [w for w in _kelimeler(urun_adi) if len(w) > 3]
                kalan = [w for w in ad if w in _kelimeler(f"{t['baslik']} {t['metin']}")]
                if kalan:
                    sorun = f"Türkçe ürün adı çevrilmemiş ('{kalan[0]}')"
            if not sorun:
                sorun = (uydurma_teklif(f"{t['baslik']} {t['metin']}")
                         or uydurma_iddia(str(t.get("ceviri", "")), f"{urun_adi} {urun_ozeti}"))
            if not sorun and not str(t.get("onerilen_kitle", "")).strip():
                sorun = "önerilen kitle boş"
            imza = _imza(str(t["metin"]))
            if not sorun and any(_imza(v.metin) == imza or _imza(v.baslik) == _imza(str(t["baslik"])) for v in out):
                sorun = "önceki bir varyantla aynı (tekrar)"
            if sorun:
                elenen.append(f'"{str(t["baslik"])[:30]}": {sorun}')
                continue
            aci = str(t.get("aci", "")).strip()
            if aci not in baslik:   # model açı anahtarını uydurduysa eşleştirme yapma, boş bırak
                aci = ""
            out.append(Varyant(id=HARFLER[len(out)], aci=aci, aci_baslik=baslik.get(aci, "açı belirtilmedi"), dil=dil,
                               baslik=str(t["baslik"]).strip()[:60], metin=str(t["metin"]).strip()[:200],
                               ceviri=str(t.get("ceviri", "")).strip()[:240],
                               onerilen_kitle=str(t.get("onerilen_kitle", "")).strip()[:200]))
    return out, elenen


# ---------------------------------------------------------------- panel

def ulke_paneli(store: PanelStore, u: Ulke, n: int, seed: str, hedef_kitle: Optional[dict]
                ) -> Tuple[List[PanelMember], List[str]]:
    """Bölge kütüphanesinden ülke paneli. Ülkenin şehirlerindeki segmentlerin ağırlığı 3 katına çıkar; diğer
    segmentler ülkenin ana şehrine taşınır (alışkanlık ve tarz aynı kalır) ve bu ekranda yazılır [K]."""
    lib = store.personas(u.bolge)
    sehirler = [s.strip() for s in u.sehirler.split(";") if s.strip()]
    ana = sehirler[0] if sehirler else u.ad
    yerel = [s for s in lib.segments if s.city in sehirler]
    segs, uyarlanan = [], []
    for s in lib.segments:
        if s.city in sehirler:
            segs.append(s.model_copy(update={"weight": s.weight * 3}))
        else:
            segs.append(s.model_copy(update={"city": ana, "notes": (s.notes + f" (Profil {s.city} segmentinden "
                                                                               f"{u.ad} için uyarlandı.)").strip()}))
            uyarlanan.append(f"{s.label} ({s.city})")
    plan = audlib.plan_from_card({"target_audience": hedef_kitle}, u.bolge, store.root) if hedef_kitle else None
    uyeler = sample_panel(lib.model_copy(update={"segments": segs}), n, seed=seed, audience=plan)
    notlar = []
    if yerel:
        notlar.append(f"{u.ad} şehirlerinden segment: " + ", ".join(f"{s.label} ({s.city})" for s in yerel)
                      + " (ağırlığı 3 katı)")
    else:
        notlar.append(f"Persona kütüphanesinde {u.ad} şehri yok: {u.bolge} bölgesinin segmentleri {ana} için uyarlandı [K]")
    if uyarlanan and yerel:
        notlar.append(f"{ana} için uyarlanan segmentler: " + ", ".join(uyarlanan) + " [K]")
    if plan:
        hediye = sum(1 for m in uyeler if m.buyer_role == "hediye")
        notlar.append(f"Panel ürünün hedef kitlesine göre kuruldu: {hedef_kitle.get('label') or hedef_kitle.get('value')}"
                      + (f"; {hediye} kişi ürünü kendisi için değil yakınına hediye olarak değerlendiriyor (karşı cins "
                         "alıcı payı, bölge dağılımından)" if hediye else ""))
    notlar.append(f"Persona kütüphanesi: {lib.region} {lib.version} ({lib.as_of})")
    return uyeler, notlar


def nabiz_ozeti(u: Ulke, nabiz: Optional[Nabiz]) -> str:
    satir = []
    for g in (nabiz.gostergeler if nabiz else []):
        if g.ulke != u.ulke or g.gosterge == "kur_try":
            continue
        satir.append(f"- {g.ad}: {g.deger:g}{'%' if g.birim == '%' else ''} ({g.donem}, {g.kaynak_adi})")
    return "\n".join(satir) or "- Bu ülke için güncel gösterge yok."


def test_istemi(u: Ulke, urun_adi: str, urun_ozeti: str, fiyat_usd: Optional[float], varyantlar: Sequence[Varyant],
                nabiz: Optional[Nabiz], bugun: date) -> str:
    reklamlar = "\n".join(f'Reklam {v.id} ({v.dil}): "{v.baslik}" — "{v.metin}"\n   Türkçesi: {v.ceviri or "-"}'
                          for v in varyantlar)
    ids = ", ".join(v.id for v in varyantlar)
    return (f"GÜNCEL BAĞLAM ({bugun.isoformat()}, {u.ad}):\n{nabiz_ozeti(u, nabiz)}\n\n"
            f"Sosyal medyada gezinirken tanımadığın bir markanın şu reklamlarını görüyorsun. Reklamlar {u.ad}'deki "
            f"yerel dilde ({varyantlar[0].dil if varyantlar else ''}); sen bu dili anlıyorsun, Türkçesi yalnızca senin "
            f"cevabın için verildi. Dil yüzünden puan kırma. Ürün: {urun_adi}"
            + (f" ({urun_ozeti})" if urun_ozeti else "") + (f". Fiyatı yaklaşık ${fiyat_usd:,.0f}." if fiyat_usd else ".")
            + f"\n\n{reklamlar}\n\n"
            "Her reklam için kendi gözünle 0-10 arası puan ver: dikkat (durup bakar mısın), tiklama (tıklar mısın), "
            "satin_alma (bu reklamla ürünü alma ihtimalin). Gerçekçi ol: ilgini çekmeyen reklama düşük puan ver. "
            "Her biri için Türkçe tek cümle neden yaz. Sonra en etkili bulduğun reklamın harfini seç.\n"
            f'Sadece JSON: {{"reklamlar": [{{"id": "<{ids}>", "dikkat": int, "tiklama": int, "satin_alma": int, '
            f'"neden": str}}], "en_iyi": "<{ids}>"}}')


def _sayi(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return max(0.0, min(10.0, v))


def cevap_ayristir(j, ids: Sequence[str]) -> Optional[Tuple[Dict[str, Dict[str, float]], Dict[str, str], str]]:
    """Ajan cevabını doğrular: her varyant için üç puan şart. Eksikse None (geçersiz sayılır)."""
    if not isinstance(j, dict):
        return None
    puan, neden = {}, {}
    for r in j.get("reklamlar") or []:
        if not isinstance(r, dict):
            continue
        k = str(r.get("id", "")).strip().upper()[:1]
        p = {a: _sayi(r.get(a)) for a in ("dikkat", "tiklama", "satin_alma")}
        if k in ids and all(v is not None for v in p.values()):
            puan[k], neden[k] = p, str(r.get("neden", "")).strip()[:200]
    if set(puan) != set(ids):
        return None
    en_iyi = str(j.get("en_iyi", "")).strip().upper()[:1]
    if en_iyi not in ids:
        en_iyi = max(ids, key=lambda k: puan[k]["satin_alma"])
    return puan, neden, en_iyi


def _seed_int(*parts: str) -> int:
    return int(hashlib.sha256("|".join(parts).encode()).hexdigest()[:8], 16)


def kisi_etiketi(m: PanelMember) -> str:
    return f"{member_label(m)} · {m.segment.city} · {m.segment.label}"


async def panele_sor(llm, uyeler: Sequence[PanelMember], u: Ulke, urun_adi: str, urun_ozeti: str,
                     fiyat_usd: Optional[float], varyantlar: Sequence[Varyant], nabiz: Optional[Nabiz], bugun: date,
                     seed: str, eszamanli: int = 2) -> Tuple[List[AjanCevabi], int]:
    sem = asyncio.Semaphore(max(1, eszamanli))
    ids = [v.id for v in varyantlar]

    async def bir(m: PanelMember) -> Optional[AjanCevabi]:
        sira = list(varyantlar)
        random.Random(_seed_int(seed, str(m.index))).shuffle(sira)   # sıra etkisini dağıt
        async with sem:
            try:
                j = await llm.chat_json(PP.system_prompt(m), test_istemi(u, urun_adi, urun_ozeti, fiyat_usd, sira,
                                                                         nabiz, bugun))
            except Exception:  # noqa: BLE001 - tek ajanın hatası testi düşürmesin
                return None
        a = cevap_ayristir(j, ids)
        if a is None:
            return None
        puan, neden, en_iyi = a
        return AjanCevabi(kisi=kisi_etiketi(m), segment=f"{m.segment.label} ({m.segment.city})", yas=m.age,
                          kadin=m.female, puanlar=puan, nedenler=neden, en_iyi=en_iyi, sira=[v.id for v in sira])

    sonuc = await asyncio.gather(*(bir(m) for m in uyeler))
    gecerli = [c for c in sonuc if c is not None]
    return gecerli, len(sonuc) - len(gecerli)


# ---------------------------------------------------------------- toplama

def _yuzdelik(xs: List[float], p: float) -> float:
    s = sorted(xs)
    return s[int(p * (len(s) - 1))]


def yas_grubu(y: int) -> str:
    return "18-24" if y < 25 else "25-34" if y < 35 else "35-44" if y < 45 else "45+"


def topla(varyantlar: Sequence[Varyant], cevaplar: Sequence[AjanCevabi], tohum: int = 7
          ) -> Tuple[List[VaryantSonucu], Optional[str], float, List[KitleSatiri]]:
    ids = [v.id for v in varyantlar]
    if not cevaplar:
        return [], None, 0.0, []
    rng = random.Random(tohum)
    n = len(cevaplar)
    onde = {k: 0 for k in ids}
    boot = {k: [] for k in ids}
    for _ in range(YENIDEN_ORNEKLEME):
        ornek = [cevaplar[rng.randrange(n)] for _ in range(n)]
        ort = {k: mean(c.puanlar[k]["satin_alma"] for c in ornek) for k in ids}
        for k in ids:
            boot[k].append(ort[k])
        onde[max(ids, key=lambda k: (ort[k], -ids.index(k)))] += 1
    out = []
    for k in ids:
        nedenler = [c.nedenler[k] for c in sorted(cevaplar, key=lambda c: -c.puanlar[k]["satin_alma"]) if c.nedenler.get(k)]
        out.append(VaryantSonucu(
            id=k, n=n, dikkat=round(mean(c.puanlar[k]["dikkat"] for c in cevaplar), 1),
            tiklama=round(mean(c.puanlar[k]["tiklama"] for c in cevaplar), 1),
            satin_alma=round(mean(c.puanlar[k]["satin_alma"] for c in cevaplar), 1),
            satin_alma_p10=round(_yuzdelik(boot[k], 0.1), 1), satin_alma_p90=round(_yuzdelik(boot[k], 0.9), 1),
            tercih_orani=round(sum(1 for c in cevaplar if c.en_iyi == k) / n, 2),
            one_cikan_nedenler=nedenler[:2] + ([nedenler[-1]] if len(nedenler) > 2 else [])))
    out.sort(key=lambda s: (-s.satin_alma, -s.tercih_orani))
    kazanan = out[0].id
    kitle = []
    for tur, anahtar in (("segment", lambda c: c.segment), ("yas", lambda c: f"Yaş {yas_grubu(c.yas)}"),
                         ("cinsiyet", lambda c: "Kadın" if c.kadin else "Erkek")):
        gruplar: Dict[str, List[AjanCevabi]] = {}
        for c in cevaplar:
            gruplar.setdefault(anahtar(c), []).append(c)
        for g, cs in gruplar.items():
            tercih = max(ids, key=lambda k: mean(c.puanlar[k]["satin_alma"] for c in cs))
            kitle.append(KitleSatiri(grup=g, tur=tur, n=len(cs),
                                     satin_alma=round(mean(c.puanlar[kazanan]["satin_alma"] for c in cs), 1),
                                     tercih_ettigi=tercih,
                                     tercih_puani=round(mean(c.puanlar[tercih]["satin_alma"] for c in cs), 1)))
    kitle.sort(key=lambda r: (-r.satin_alma, -r.n))
    return out, kazanan, onde[kazanan] / YENIDEN_ORNEKLEME, kitle


def saglamlik_cumlesi(sonuclar: List[VaryantSonucu], kazanan: Optional[str], oran: float) -> str:
    if not kazanan or len(sonuclar) < 2:
        return ""
    a, b = sonuclar[0], sonuclar[1]
    if oran >= 0.7:
        return f"Reklam {a.id} açık ara önde: panel {YENIDEN_ORNEKLEME} kez yeniden örneklendiğinde %{oran * 100:.0f} önde."
    if oran >= 0.4:
        return (f"Reklam {a.id} önde ama {b.id} yakın (yeniden örneklemelerin %{oran * 100:.0f}'inde önde). "
                f"Gerçek reklamda {a.id} ve {b.id} birlikte A/B test edilmeli.")
    return f"Belirgin kazanan yok (en iyi {a.id}, %{oran * 100:.0f}). İlk üç reklam küçük bütçeyle birlikte denenmeli."


def en_dogru_kitle(kitle: List[KitleSatiri], kazanan: Optional[str], min_n: int = 2) -> str:
    """Kazanan reklamı kendi birinci tercihi yapan en güçlü segment; yoksa bunu açıkça söyler. Ayrıca segment
    başına hangi reklamın gösterilmesi gerektiği (hedefleme eşleşmesi)."""
    seg = [r for r in kitle if r.tur == "segment"]
    if not seg or not kazanan:
        return ""
    guclu = [r for r in seg if r.n >= min_n] or seg
    kendi = sorted([r for r in guclu if r.tercih_ettigi == kazanan], key=lambda r: (-r.satin_alma, -r.n))
    eslesme = "; ".join(f"{r.grup} → Reklam {r.tercih_ettigi} ({r.tercih_puani:.1f}/10, n={r.n})"
                        for r in sorted(guclu, key=lambda r: (-r.tercih_puani, -r.n)))
    if kendi:
        r = kendi[0]
        bas = (f"Reklam {kazanan} en çok {r.grup} kitlesinde işliyor (satın alma {r.satin_alma:.1f}/10, n={r.n}); "
               "hedefleme bu kitleyle başlamalı.")
    else:
        bas = (f"Reklam {kazanan} ortalamada önde ama hiçbir segment onu birinci seçmedi: tek reklam yerine "
               "segmente göre farklı reklam gösterilmeli.")
    return bas + (f" Segmente göre en iyi reklam: {eslesme}." if eslesme else "")


async def reklam_testi(llm, store: PanelStore, u: Ulke, nabiz: Optional[Nabiz], bugun: date, urun_adi: str,
                       urun_ozeti: str = "", fiyat_usd: Optional[float] = None, hedef_kitle: Optional[dict] = None,
                       varyant_sayisi: int = 4, panel: int = 8, eszamanli: int = 2, yazar=None,
                       dil: Optional[str] = None) -> ReklamTestiSonucu:
    """`yazar`: reklam metnini yazan LLM (verilmezse `llm`). Yerel küçük model yabancı dilde zayıfsa daha güçlü bir
    model yalnızca yazım için ayrılabilir (STRATEJI_YAZAR_LLM_* ortam değişkenleri). `dil` verilmezse ülkenin ilk
    reklam dili denenir; model o dilde en az iki geçerli varyant yazamazsa ülkenin sıradaki diline geçilir."""
    acilar = M.acilar(u, nabiz, bugun, urun_ozeti)
    sonuc = ReklamTestiSonucu(ulke=u.ulke, ad=u.ad, tarih=bugun.isoformat(), nabiz_id=nabiz.id if nabiz else None,
                              acilar=acilar, varyantlar=[], sonuclar=[])
    kitle_txt = (hedef_kitle or {}).get("label") or (hedef_kitle or {}).get("value") or ""
    diller = [dil] if dil else ulke_dilleri(u)
    varyantlar: List[Varyant] = []
    for i, d in enumerate(diller):
        varyantlar, elenen = await varyant_uret(yazar or llm, urun_adi, urun_ozeti, fiyat_usd, u, acilar, kitle_txt,
                                                varyant_sayisi, dil=d)
        if elenen:
            sonuc.uyarilar.append(f"{d}: dil/çeviri kontrolünden geçemeyip yeniden yazdırılan taslak: {len(elenen)} "
                                  f"({'; '.join(elenen[:3])})")
        if len(varyantlar) >= 2:
            if i > 0:
                sonuc.uyarilar.append(f"Model {', '.join(diller[:i])} dilinde geçerli reklam yazamadı; test ülkenin "
                                      f"diğer reklam dili {d} ile yapıldı. {diller[0]} reklam için daha güçlü bir yazar "
                                      "model gerekir (STRATEJI_YAZAR_LLM_*).")
            break
    if len(varyantlar) < 2:
        sonuc.uyarilar.append("Model en az iki geçerli reklam varyantı üretemedi; test yapılamadı.")
        sonuc.varyantlar = varyantlar
        return sonuc
    sonuc.varyantlar = varyantlar
    seed = f"{urun_adi}|{u.ulke}|{bugun.isoformat()}"
    uyeler, sonuc.panel_notu = ulke_paneli(store, u, panel, seed, hedef_kitle)
    cevaplar, gecersiz = await panele_sor(llm, uyeler, u, urun_adi, urun_ozeti, fiyat_usd, varyantlar, nabiz, bugun,
                                          seed, eszamanli)
    sonuc.cevaplar, sonuc.gecersiz = cevaplar, gecersiz
    if len(cevaplar) < MIN_GECERLI:
        sonuc.uyarilar.append(f"Yalnızca {len(cevaplar)} ajan geçerli cevap verdi (en az {MIN_GECERLI} gerekli); "
                              "sonuç gösterilmedi. Modelin çalıştığını kontrol edip yeniden deneyin.")
        return sonuc
    sonuc.sonuclar, sonuc.kazanan, sonuc.kazanan_saglamlik, sonuc.hedef_kitle = topla(varyantlar, cevaplar)
    sonuc.saglamlik_cumlesi = saglamlik_cumlesi(sonuc.sonuclar, sonuc.kazanan, sonuc.kazanan_saglamlik)
    sonuc.en_dogru_kitle = en_dogru_kitle(sonuc.hedef_kitle, sonuc.kazanan)
    sonuc.uyarilar.append(f"Panel {len(cevaplar)} kişi: puanlar yön gösterir, kesin tıklama/satış oranı değildir. "
                          "Kazanan reklam gerçek kampanyada küçük bütçeyle doğrulanmalı.")
    sonuc.uyarilar.append(f"Reklam metinleri yapay zekâ ile yazıldı [L] ({getattr(yazar or llm, 'model', 'model')}): "
                          "yayından önce ana dili konuşan biri dil ve anlamı kontrol etmeli.")
    if gecersiz:
        sonuc.uyarilar.append(f"{gecersiz} ajanın cevabı eksik/bozuk olduğu için sayılmadı.")
    return sonuc
