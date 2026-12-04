"""LLM metin alanlarında yabancı yazı sızıntısı temizliği (ör. Türkçe alanda Çince istem parçası).

Küçük modeller zaman zaman başka dilde düşünce/istem parçası döndürür. Türkçe/Latin metin beklenen bir alanda
Çince, Japonca, Korece, Tay vb. yazı içeren cümleler atılır; geriye anlamlı bir şey kalmazsa alan boşaltılır.
Arapça ve Kiril burada sızıntı sayılmaz (reklam metni gibi alanlarda bilerek kullanılır; o alanlar ayrı kontrol edilir).
"""

from __future__ import annotations

import re
from typing import Tuple

_SIZINTI = re.compile(r"[　-ヿ㐀-䶿一-鿿가-힯฀-๿＀-￯]")
_CUMLE = re.compile(r"(?<=[.!?。！？])\s*")


def sizinti_temizle(metin: str) -> Tuple[str, bool]:
    """(temiz metin, sızıntı vardı mı). Sızıntılı cümleler tümüyle atılır; kalan çok kısaysa boş döner."""
    if not metin or not _SIZINTI.search(metin):
        return metin, False
    kalan = [c.strip() for c in _CUMLE.split(metin) if c.strip() and not _SIZINTI.search(c)]
    sonuc = " ".join(kalan).strip()
    return (sonuc if len(sonuc) >= 15 else ""), True
