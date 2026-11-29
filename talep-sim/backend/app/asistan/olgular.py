"""Ekrandaki sonuçtan asistanın kullanabileceği 'olgular' çıkarılır.

Her olgu tek cümlelik, sayısı dayanağıyla birlikte yazılmış bir bilgidir. Asistan (kural ya da LLM modu) yalnızca bu
olgulardaki sayıları kullanabilir; yeni sayı üretemez. Olgular yalnızca istekte verilen sonuçtan (tekli) ya da istenen tek
koleksiyondan okunur: başka müşteri / koleksiyon verisine erişilmez.
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .metin import adet, katla, kisalt, tl, usd, yuzde


@dataclass
class Olgu:
    metin: str
    dayanak: str
    yer: str                      # ekrandaki konumu, insan diliyle
    ekran: Optional[str] = None   # bilgi.EKRAN anahtarı
    konu: str = ""                # eşleştirme için konu kelimeleri
    bolge: Optional[str] = None
    sku: Optional[str] = None
    oncelik: int = 1              # özet olguları 2-3: soru belirsizse önce bunlar
    id: str = ""
    katli: str = field(default="", repr=False)

    def hazirla(self, i: int) -> "Olgu":
        self.id = f"O{i}"
        self.katli = katla(" ".join([self.metin, self.konu, self.yer, self.bolge or "", self.sku or ""]))
        return self


def _kitle_dayanak(src) -> str:
    # "tahmin": ürün adı / kategoriden kural tabanlı çıkarım
    return "kullanıcı girdisi" if "kullan" in str(src or "") else "kural varsayımı"


def _f(x) -> Optional[float]:
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        return None


# ---------------- Tekli ürün ----------------

def tekli(sonuc: Dict[str, Any]) -> List[Olgu]:
    o: List[Olgu] = []
    ad = kisalt((sonuc.get("product_card") or {}).get("product_name") or (sonuc.get("product_card") or {}).get("name") or "", 80)
    motor = sonuc.get("engine") or "?"
    motor_ad = {"panel": "persona paneli", "mirofish": "MiroFish ajan sürüsü", "mock": "deneme (mock) motoru"}.get(motor, motor)
    o.append(Olgu(f"Bu sonuç {motor_ad} ile üretildi" + (f" ({ad})" if ad else "") + ". Sonuçlar model tabanlı tahmindir, "
                  "ölçülmüş satış verisi değildir.", "kural varsayımı" if motor == "mock" else "ajan", "Özet",
                  "tekli-ozet", "motor kaynak nereden genel guvenilir mi", oncelik=2))
    if motor == "mock":
        o.append(Olgu("Motor 'mock' (deneme) modunda: sayılar gerçek panel cevabı değil, örnek üretimdir; karar için kullanılmamalı.",
                      "kural varsayımı", "Özet", "tekli-ozet", "mock deneme guvenilir mi", oncelik=3))
    toplam = sonuc.get("total_produced_qty")
    if toplam is not None:
        o.append(Olgu(f"Toplam önerilen üretim {adet(toplam)} adet; harcanmayan bütçe {usd(sonuc.get('unallocated_budget'))}. "
                      + kisalt(sonuc.get("allocation_note"), 200), "ajan + kural varsayımı", "Üretim dağıtımı", "tekli-dagitim",
                      "uretim adet butce dagitim toplam kac adet", oncelik=2))
    ta = sonuc.get("target_audience") or {}
    if ta.get("label"):
        o.append(Olgu(f"Hedef kitle: {ta['label']}." + (f" {kisalt(ta.get('reason'), 140)}" if ta.get("reason") else ""),
                      _kitle_dayanak(ta.get("source")), "Hedef kitle", "tekli-ozet", "hedef kitle kime kadin erkek cocuk"))
    bp = sonuc.get("brand_profile") or {}
    if bp.get("name"):
        kaynak = {"llm_knowledge": "LLM tahmini", "user_notes": "kullanıcı girdisi", "generic_default": "kural varsayımı"}.get(bp.get("source"), "LLM tahmini")
        o.append(Olgu(f"Marka profili '{kisalt(bp['name'], 40)}': fiyat çarpanı x{_f(bp.get('price_multiple')) or 0:g}, fiyat duyarlılığı "
                      f"{_f(bp.get('price_sensitivity')) or 0:g}, profil güveni {bp.get('confidence', '?')}.", kaynak,
                      "Marka profili", "tekli-ozet", "marka profil carpan"))
    for r in sonuc.get("regional_breakdown") or []:
        o += _tekli_bolge(r)
    for f in sonuc.get("failed_regions") or []:
        o.append(Olgu(f"{f.get('region')} bölgesi hesaplanamadı: {kisalt(f.get('reason'), 160)}", "ajan", "Özet", "tekli-ozet",
                      "hesaplanamadi basarisiz eksik", bolge=f.get("region"), oncelik=2))
    for rec in (sonuc.get("recommendations") or [])[:6]:
        o.append(Olgu(f"Öneri ({rec.get('category')}): {kisalt(rec.get('title'), 100)}. {kisalt(rec.get('detail'), 200)}",
                      "LLM tahmini" if rec.get("source") == "model" else "kural varsayımı", "Özet › Öneriler", "tekli-ozet",
                      "oneri ne yapmali tavsiye " + str(rec.get("category") or "")))
    o += _denetim(sonuc.get("denetim"), "tekli-denetim")
    return o


def _tekli_bolge(r: Dict[str, Any]) -> List[Olgu]:
    b = r.get("region")
    o: List[Olgu] = []
    loc = f" ({tl(r.get('local_price'))})" if r.get("local_price") and r.get("local_currency") == "TRY" else ""
    o.append(Olgu(f"{b}: talep skoru {r.get('demand_score_100')}/100, önerilen fiyat {usd(r.get('optimal_sale_price'))}{loc}, "
                  f"üretim {adet(r.get('recommended_production_qty'))} adet, brüt marj {yuzde(r.get('estimated_margin_percentage'))}.",
                  "ajan (talep, fiyat) + kural varsayımı (adet, marj)", f"Özet › {b}", "tekli-ozet",
                  "talep skor fiyat uretim adet marj ozet", bolge=b, oncelik=2))
    vw = r.get("van_westendorp") or {}
    if vw:
        o.append(Olgu(f"{b} fiyat bölgeleri: kabul edilebilir aralık {usd(vw.get('acceptable_range_low'))} – {usd(vw.get('acceptable_range_high'))}, "
                      f"optimal fiyat (OPP) {usd(vw.get('optimal_price_point'))}, kayıtsızlık fiyatı (IPP) {usd(vw.get('indifference_price_point'))}; "
                      f"güvenilirlik {vw.get('quality', '?')}. {kisalt(vw.get('quality_note'), 120)}",
                      "ajan", f"Fiyat bölgeleri › {b}", "tekli-fiyat", "fiyat aralik van westendorp opp ipp pahali ucuz", bolge=b))
    if r.get("key_objections"):
        o.append(Olgu(f"{b} panelinin başlıca itirazları: " + "; ".join(kisalt(x, 90) for x in r["key_objections"][:3]),
                      "ajan", f"Özet › {b}", "tekli-ozet", "itiraz elestiri neden sevmedi begenmedi olumsuz", bolge=b))
    for e in r.get("explanations") or []:
        o.append(Olgu(f"{b} – {e.get('label')} ({e.get('value')}) nasıl hesaplandı: {kisalt(e.get('how'), 260)}",
                      "ajan + kural varsayımı", f"Özet › {b} › açıklamalar", "tekli-ozet",
                      "nasil hesaplandi neye dayaniyor nereden " + str(e.get("key") or ""), bolge=b))
    ret = r.get("returns") or {}
    if ret:
        sur = ", ".join(f"{d.get('label')} {d.get('points'):+g} puan" for d in (ret.get("drivers") or [])[:3] if d.get("points") is not None)
        o.append(Olgu(f"{b} iade tahmini {yuzde(ret.get('rate_pct'))} (aralık {yuzde(ret.get('low_pct'))}–{yuzde(ret.get('high_pct'))}); "
                      f"net marj {yuzde(ret.get('net_margin_pct'))}." + (f" Etkenler: {sur}." if sur else ""),
                      "kural varsayımı", f"İade tahmini › {b}", "tekli-iade", "iade net marj", bolge=b))
    fc = r.get("forecast") or {}
    if fc:
        ms = "; ".join(f"{m.get('day')}. gün {adet(m.get('units'))} adet ({adet(m.get('units_low'))}–{adet(m.get('units_high'))})"
                       for m in fc.get("milestones") or [])
        bit = f"stok {fc['stockout_day']}. günde bitiyor" if fc.get("stockout_day") else "120 günde stok bitmiyor"
        o.append(Olgu(f"{b} kümülatif satış tahmini: {ms}. {bit}; 120. günde kalan stok {adet(fc.get('leftover_units'))}, "
                      f"kaçan talep {adet(fc.get('lost_units'))}, satış oranı {yuzde(fc.get('sell_through_pct'))}.",
                      "ajan (talep, fiyat kabulü) + kural varsayımı (kitle, dönüşüm)", f"Satış tahmini › {b}", "tekli-satis",
                      "satis 30 60 90 120 gun stok kalan biter tukenme ne kadar satar", bolge=b))
    pp = r.get("price_plan") or {}
    if pp.get("verdict"):
        o.append(Olgu(f"{b} fiyat planı: {kisalt(pp.get('verdict'), 240)}", "ajan + kural varsayımı", f"Fiyat planı › {b}",
                      "tekli-fiyat-plani", "fiyat plani lansman eritme indirim", bolge=b))
    for c in r.get("campaigns") or []:
        if c.get("recommended"):
            o.append(Olgu(f"{b} önerilen kampanya: {c.get('name')} ({c.get('goal_label')}), %{_f(c.get('discount_pct')) or 0:g} indirim, "
                          f"{c.get('start_day')}. günden itibaren {c.get('window_days')} gün; ek satış {adet(c.get('extra_units'))} adet "
                          f"({adet(c.get('units_low'))}–{adet(c.get('units_high'))} aralığında). {kisalt(c.get('why'), 140)}",
                          "ajan (fiyat etkisi) + kural varsayımı (kaldıraçlar)", f"Kampanya senaryoları › {b}", "tekli-kampanya",
                          "kampanya indirim promosyon", bolge=b))
    be = r.get("break_even") or {}
    if be:
        gun = f"{be['day']}. günde" if be.get("day") else "120 günde ulaşılmıyor"
        o.append(Olgu(f"{b} başa baş: {adet(be.get('units'))} adet (üretimin {yuzde(be.get('pct_of_production'))}), {gun}.",
                      "kural varsayımı", f"Güvenilirlik ve ek analizler › {b}", "tekli-guven", "basa bas zarar kar", bolge=b))
    cf = r.get("confidence") or {}
    if cf.get("level"):
        o.append(Olgu(f"{b} güven düzeyi {cf['level']}: " + "; ".join(kisalt(x, 110) for x in (cf.get("reasons") or [])[:3]),
                      "kural varsayımı", f"Güvenilirlik › {b}", "tekli-guven", "guven guvenilir mi emin", bolge=b, oncelik=2))
    al = r.get("allocation") or {}
    if al.get("why"):
        o.append(Olgu(f"{b} üretim kararı: {adet(al.get('units'))} adet; beklenen satış {adet(al.get('sold'))}, kalan {adet(al.get('leftover'))}, "
                      f"karşılanmayan talep {adet(al.get('unmet'))}. {kisalt(al.get('why'), 160)}", "ajan + kural varsayımı",
                      f"Üretim dağıtımı › {b}", "tekli-dagitim", "dagitim adet neden bu kadar uretim", bolge=b))
    return o


# ---------------- Koleksiyon / toplu ----------------

def koleksiyon(res: Dict[str, Any]) -> List[Olgu]:
    o: List[Olgu] = []
    s = res.get("summary") or {}
    tur = "koleksiyon" if res.get("kind", "koleksiyon") == "koleksiyon" else "toplu"
    sek = (lambda x: f"{tur}-{x}") if tur == "koleksiyon" else (lambda x: "toplu")
    kar = s.get("decisions") or {}
    o.append(Olgu(f"'{kisalt(res.get('name'), 60)}': {s.get('n_items')} ürün, {s.get('n_evaluated')} ürün değerlendirildi, "
                  f"{s.get('n_failed')} ürün hesaplanamadı; bölgeler {', '.join(res.get('regions') or [])}. Kararlar: "
                  + (", ".join(f"{k} {v}" for k, v in kar.items()) or "yok") + ".", "ajan + kural varsayımı", "Özet", sek("ozet"),
                  "ozet genel kac urun karar uret uretme azalt", oncelik=3))
    reach = s.get("reach") or {}
    if reach.get("value") is not None:
        o.append(Olgu(f"Koleksiyonun erişimi {yuzde(reach['value'])}: paneldeki kişilerin bu kadarı en az bir ürüne hevesli. "
                      + kisalt(reach.get("how"), 160), reach.get("basis", "ajan"), "Özet › Erişim", sek("ozet"), "erisim kapsama", oncelik=2))
    if s.get("total_qty") is not None:
        o.append(Olgu(f"Toplam önerilen üretim {adet(s.get('total_qty'))} adet; kullanılan bütçe {usd(s.get('budget_used_usd'))}"
                      + (f" / {usd(s['budget_total_usd'])}" if s.get("budget_total_usd") else "") + ".",
                      "ajan + kural varsayımı", "Bütçe", sek("butce"), "butce toplam adet uretim", oncelik=2))
    for a in (s.get("actions") or [])[:10]:
        o.append(Olgu(f"Yapılacak ({a.get('kind')}): {kisalt(a.get('text'), 220)}", a.get("basis", "kural varsayımı"),
                      "Özet › Yapılacaklar", sek("ozet"), "yapilacak aksiyon ne yapmali oneri " + str(a.get("kind")),
                      sku=",".join(a.get("skus") or []) or None, oncelik=2))
    for c in (s.get("cannibal_pairs") or [])[:6]:
        o.append(Olgu(f"Kanibalizasyon: {c.get('a')} ile {c.get('b')} ({c.get('category')}) %{_f(c.get('overlap_pct')) or 0:g} örtüşüyor "
                      f"({c.get('shared')}/{c.get('base')} kişi). {kisalt(c.get('why'), 140)}", c.get("basis", "ajan"),
                      "Özet › Kanibalizasyon", sek("ozet"), "kanibal ortusme birbirini", sku=f"{c.get('a')},{c.get('b')}"))
    for it in res.get("items") or []:
        o += _kol_urun(it, sek)
    cp = res.get("color_plan") or {}
    if cp.get("source_note"):
        o.append(Olgu(f"Renk planı: {kisalt(cp.get('source_note'), 200)} {cp.get('n_colors')} renk, {cp.get('n_dropped')} renk üretilmiyor.",
                      cp.get("source", "kural varsayımı"), "Renkler", sek("renkler"), "renk plan"))
    sh = res.get("showcase") or {}
    if sh.get("n_answers"):
        o.append(Olgu(f"Vitrin turu: {sh.get('n_persons')} kişi, {sh.get('n_answers')} cevap." + (f" {kisalt(sh.get('position_warning'), 140)}" if sh.get("position_warning") else ""),
                      "ajan", "Vitrin", sek("vitrin"), "vitrin kombin"))
    for n in (res.get("notes") or [])[:4]:
        o.append(Olgu(f"Not: {kisalt(n, 200)}", "kural varsayımı", "Özet", sek("ozet"), "not veri dayanak"))
    o += _denetim(res.get("denetim"), sek("ozet"))
    return o


def _kol_urun(it: Dict[str, Any], sek) -> List[Olgu]:
    sku, ad = it.get("sku"), kisalt(it.get("name"), 60)
    o: List[Olgu] = []
    rp, nm, rq = it.get("recommended_price") or {}, it.get("net_margin") or {}, it.get("recommended_qty") or {}
    karar = it.get("decision") or "değerlendirilmedi"
    neden = "; ".join(kisalt(r.get("text"), 100) for r in (it.get("decision_reasons") or [])[:3])
    o.append(Olgu(f"{ad} ({sku}): karar '{karar}'" + (" (kullanıcı değiştirdi)" if it.get("decision_source") == "kullanıcı" else "")
                  + f", rol {it.get('role')}, önerilen fiyat {usd(rp.get('value'))}, net marj {yuzde(nm.get('value'))}, "
                  f"adet {adet(rq.get('value'))}." + (f" Neden: {neden}." if neden else ""),
                  "ajan (ilgi, fiyat) + kural varsayımı (adet, marj)", f"Ürünler › {sku}", sek("urunler"),
                  f"urun karar rol fiyat adet neden {ad} {it.get('category')}", sku=sku))
    if it.get("role_why"):
        o.append(Olgu(f"{ad} ({sku}) rol gerekçesi: {kisalt(it.get('role_why'), 200)}", "ajan", f"Ürünler › {sku}", sek("urunler"),
                      "rol neden hero riskli", sku=sku))
    for r in it.get("regions") or []:
        o.append(Olgu(f"{ad} ({sku}) – {r.get('region')}: talep {r.get('demand')}/100, en kârlı fiyat {usd(r.get('optimal_price'))} "
                      f"(kabul aralığı {usd(r.get('range_low'))}–{usd(r.get('range_high'))}), iade {yuzde(r.get('return_pct'))}, "
                      f"120 gün talep {adet(r.get('demand_units'))} adet.", "ajan + kural varsayımı (iade)",
                      f"Bölgeler › {sku}", sek("bolgeler"), f"bolge talep fiyat iade {ad}", bolge=r.get("region"), sku=sku))
        if r.get("objections"):
            o.append(Olgu(f"{ad} ({sku}) – {r.get('region')} itirazları: " + "; ".join(kisalt(x, 80) for x in r["objections"][:3]),
                          "ajan", f"Ürünler › {sku}", sek("urunler"), "itiraz elestiri neden begenmedi", bolge=r.get("region"), sku=sku))
    for c in it.get("colors") or []:
        sh = (c.get("share") or {})
        o.append(Olgu(f"{ad} ({sku}) rengi {c.get('color')}: pay {yuzde(sh.get('value'))}, adet {adet(c.get('qty'))}, karar {c.get('decision') or '-'}.",
                      sh.get("basis", "kural varsayımı"), f"Renkler › {sku}", sek("renkler"), f"renk {c.get('family_label') or ''}", sku=sku))
    if it.get("flags"):
        o.append(Olgu(f"{ad} ({sku}) işaretleri: " + "; ".join(kisalt(f, 80) for f in it["flags"][:4]), "kural varsayımı",
                      f"Ürünler › {sku}", sek("urunler"), "uyari isaret risk", sku=sku))
    return o


def _denetim(d: Optional[Dict[str, Any]], ekran: str) -> List[Olgu]:
    if not d:
        return []
    o = [Olgu(f"Mantık denetimi: {d.get('durum')}. {kisalt(d.get('ozet'), 200)}", "kural varsayımı", "Denetim uyarıları", ekran,
              "denetim tutarli uyari hata kontrol guvenilir", oncelik=2)]
    for b in (d.get("bulgular") or [])[:6]:
        o.append(Olgu(f"Denetim {b.get('seviye')}: {b.get('baslik')} – {kisalt(b.get('mesaj'), 200)}", b.get("dayanak") or "kural varsayımı",
                      "Denetim uyarıları", ekran, "denetim uyari hata " + str(b.get("kural")), bolge=b.get("bolge"),
                      sku=",".join(b.get("skus") or []) or None))
    return o


def hazirla(olgular: List[Olgu]) -> List[Olgu]:
    return [x.hazirla(i + 1) for i, x in enumerate(olgular)]
