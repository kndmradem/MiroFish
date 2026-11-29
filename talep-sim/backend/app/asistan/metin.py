"""Türkçe metin yardımcıları: aksan katlama, sayı çıkarma, biçimleme."""
import re
import unicodedata
from typing import Iterable, Optional, Set

_TR = str.maketrans({"ı": "i", "İ": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g", "ü": "u", "Ü": "u",
                     "ö": "o", "Ö": "o", "ç": "c", "Ç": "c", "â": "a", "î": "i", "û": "u"})


def katla(s: str) -> str:
    """Küçük harf, Türkçe karakterler ASCII'ye, noktalama boşluğa."""
    s = (s or "").translate(_TR).lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9%$€]+", " ", s).strip()


def icerir(metin_katli: str, anahtar: str) -> bool:
    """Anahtar ifade katlanmış metinde kelime başından başlayarak geçiyor mu (Türkçe ekleri tolere eder)."""
    a = katla(anahtar)
    return bool(a) and re.search(r"(^|\s)" + re.escape(a), metin_katli) is not None


def herhangi(metin_katli: str, anahtarlar: Iterable[str]) -> bool:
    return any(icerir(metin_katli, a) for a in anahtarlar)


_SAYI = re.compile(r"(?<![\w.,])[-+]?\d[\d.,]*")


def sayilar(metin: str, yuvarla: bool = True) -> Set[str]:
    """Metindeki sayıların karşılaştırılabilir biçimleri (binlik ayırıcı ve ondalık işareti farklarını tolere eder).
    yuvarla=True: kaynak tarafı; 81.45 için 81 ve 81.5 de kabul edilir (cevapta yuvarlanmış yazılabilsin)."""
    out: Set[str] = set()
    for m in _SAYI.finditer(metin or ""):
        out |= _bicimler(m.group(0).strip(".,"), yuvarla)
    return out


def _bicimler(tok: str, yuvarla: bool = True) -> Set[str]:
    tok = tok.lstrip("+")
    if not tok or not any(c.isdigit() for c in tok):
        return set()
    out = {re.sub(r"[.,]", "", tok)}  # binlik ayırıcı varsayımı
    for ondalik in (",", "."):
        binlik = "." if ondalik == "," else ","
        t = tok.replace(binlik, "")
        if t.count(ondalik) <= 1:
            try:
                v = float(t.replace(ondalik, "."))
            except ValueError:
                continue
            out.add(_norm(v))
            if yuvarla:
                out.add(_norm(round(v)))
                out.add(_norm(round(v, 1)))
    return out


def _norm(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def usd(x) -> str:
    try:
        return f"${float(x):,.2f}".replace(".00", "")
    except (TypeError, ValueError):
        return "?"


def tl(x) -> str:
    try:
        return f"{float(x):,.0f} TL".replace(",", ".")
    except (TypeError, ValueError):
        return "?"


def adet(x) -> str:
    try:
        return f"{int(round(float(x))):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "?"


def yuzde(x, ondalik: int = 1) -> str:
    try:
        return f"%{float(x):.{ondalik}f}".replace(".0", "") if ondalik == 1 and float(x).is_integer() else f"%{float(x):.{ondalik}f}"
    except (TypeError, ValueError):
        return "?"


def kisalt(s: Optional[str], n: int = 240) -> str:
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[: n - 1] + "…"
