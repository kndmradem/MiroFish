"""Asistanın sabit bilgisi: ekran kataloğu (yönlendirme hedefleri), kavramlar sözlüğü ve sistemin sınırları.

Buradaki metinler müşteriye gösterilir; bir modülün nasıl çalıştığı değişirse burası da güncellenmelidir.
Hiçbir marka, ürün ya da müşteriye özel bilgi içermez.
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass(frozen=True)
class Ekran:
    id: str
    etiket: str
    href: str
    ne_yapar: str
    anahtarlar: tuple = ()
    sekme: Optional[str] = None     # koleksiyon / toplu sonuç sekmesi
    bolum: Optional[str] = None     # tekli ürün sayfasındaki bölümün HTML id'si


# Yönlendirme yalnızca bu listedeki hedeflere yapılabilir (LLM yeni bağlantı uyduramaz).
EKRANLAR: List[Ekran] = [
    Ekran("tekli", "Tekli ürün", "/", "Tek bir ürün tasarımını (görsel + teknik bilgi + maliyet + bütçe) seçilen bölgelerde "
          "ayrıntılı simüle eder: talep skoru, fiyat bölgeleri, üretim dağıtımı, iade, 30/60/90/120 gün satış, senaryolar.",
          ("tekli", "tek urun", "tasarim", "gorsel yukle", "simulasyon", "simule")),
    Ekran("tekli-ozet", "Yönetici özeti", "/", "Tekli ürün sonucunun tek sayfalık özeti ve yazdırılabilir rapor.",
          ("ozet", "yonetici", "rapor", "yazdir", "pdf"), bolum="ozet"),
    Ekran("tekli-denetim", "Denetim uyarıları", "/", "Sonucun kendi içinde tutarlı olup olmadığını kontrol eden kural tabanlı "
          "denetim bulguları.", ("denetim", "tutarli", "tutarsiz", "uyari", "hata"), bolum="denetim"),
    Ekran("tekli-fiyat", "Fiyat bölgeleri (Van Westendorp)", "/", "Ajanların fiyat eşiklerinden çıkan kabul edilebilir fiyat "
          "aralığı, optimal ve kayıtsızlık fiyatı, fiyat bölgeleri.",
          ("fiyat", "van westendorp", "opp", "ipp", "fiyat bolge", "pahali", "ucuz", "kabul edilebilir"), bolum="fiyat"),
    Ekran("tekli-satis", "30/60/90/120 gün satış", "/", "Üretim adediyle sınırlı satış eğrisi, stok bitiş günü, kalan stok.",
          ("satis", "30 gun", "60 gun", "90 gun", "120 gun", "stok", "sell through", "kalan stok", "tukenme"), bolum="satis"),
    Ekran("tekli-fiyat-plani", "Fiyat planı (lansman / kampanya / eritme)", "/", "Üç aşamalı fiyat planının tek fiyatla "
          "karşılaştırması.", ("fiyat plani", "lansman", "eritme", "indirim plani"), bolum="fiyat-plani"),
    Ekran("tekli-kampanya", "Kampanya senaryoları", "/", "Stok eritme, satışı artırma ve rakibe karşı koruma kampanyaları.",
          ("kampanya", "indirim", "rakip", "promosyon"), bolum="kampanya"),
    Ekran("tekli-guven", "Güvenilirlik ve ek analizler", "/", "Güven düzeyi, başa baş noktası, fiyat/maliyet duyarlılığı, "
          "beden dağılımı, mevsim uyumu.", ("guven", "basa bas", "duyarlilik", "beden", "mevsim"), bolum="guven"),
    Ekran("tekli-iade", "İade tahmini", "/", "Bölge ve kanal bazında iade oranı, etkenleri ve net marja etkisi.",
          ("iade", "net marj", "geri donus"), bolum="iade"),
    Ekran("tekli-dagitim", "Üretim dağıtımı", "/", "Bütçenin bölgelere dağıtımı, adetler, satılan / kalan / karşılanmayan talep.",
          ("dagitim", "uretim", "adet", "butce", "kac adet"), bolum="dagitim"),
    Ekran("koleksiyon", "Koleksiyon (çoklu)", "/koleksiyon", "Bir koleksiyonun bütün ürünlerini Excel + görsellerle toplu yükler; "
          "aynı panel hepsine bakar, ürünler birbirine göre de değerlendirilir (rol, kanibalizasyon, erişim, vitrin).",
          ("koleksiyon", "toplu yukle", "excel", "sezon")),
    Ekran("koleksiyon-ozet", "Koleksiyon özeti", "/koleksiyon", "Erişim, kararlar, yapılacaklar listesi, kanibalizasyon.",
          ("ozet", "erisim", "kanibal", "yapilacak", "aksiyon"), sekme="Özet"),
    Ekran("koleksiyon-urunler", "Koleksiyon ürünleri", "/koleksiyon", "Ürün bazında karar (üret / azalt / üretme), rol, fiyat, adet; "
          "kararı elle değiştirme.", ("urun", "karar", "uret", "uretme", "azalt", "rol", "hero"), sekme="Ürünler"),
    Ekran("koleksiyon-renkler", "Renk planı", "/koleksiyon", "Model içi renk payları ve renk kararları.",
          ("renk", "renkler"), sekme="Renkler"),
    Ekran("koleksiyon-vitrin", "Vitrin", "/koleksiyon", "Ürünler yan yana gösterildiğinde en çok/az seçilenler, kombin çiftleri.",
          ("vitrin", "kombin", "yan yana"), sekme="Vitrin"),
    Ekran("koleksiyon-bolgeler", "Bölge ısı haritası", "/koleksiyon", "Ürün x bölge talep ısı haritası.",
          ("bolge", "isi harita", "hangi bolge"), sekme="Bölgeler"),
    Ekran("koleksiyon-fiyat", "Koleksiyon fiyatları", "/koleksiyon", "Ürün bazında önerilen fiyat, aralık ve planlanan fiyatı deneme.",
          ("fiyat", "fiyat dene", "planlanan fiyat"), sekme="Fiyat"),
    Ekran("koleksiyon-butce", "Bütçe dağıtımı", "/koleksiyon", "Bütçenin ürünlere ve bölgelere dağıtımı, bütçe değişikliğini deneme.",
          ("butce", "adet", "dagitim"), sekme="Bütçe"),
    Ekran("toplu", "Toplu ürün (ayrı ayrı)", "/toplu", "Koleksiyonu olmayan ürünleri tek Excel ile yükler; her ürün tek başına "
          "değerlendirilir (ürünler birbirine göre kıyaslanmaz).", ("toplu", "bagimsiz", "ayri ayri")),
    Ekran("yeni-magaza", "Yeni mağaza", "/yeni-magaza", "Yeni bir lokasyon (cadde / AVM) için ERP'deki benzer mağazalardan satış "
          "öngörüsü; AVM seçilirse ziyaretçi profili.", ("yeni magaza", "magaza ac", "lokasyon", "avm", "sube")),
]
EKRAN: Dict[str, Ekran] = {e.id: e for e in EKRANLAR}


@dataclass(frozen=True)
class Kavram:
    id: str
    ad: str
    aciklama: str
    anahtarlar: tuple = ()
    ekran: Optional[str] = None


KAVRAMLAR: List[Kavram] = [
    Kavram("talep-skoru", "Talep skoru (0-100)",
           "Paneldeki kişilerin (dil modeliyle canlandırılan sentetik tüketiciler) ürüne verdiği ilgi puanlarının ortalamasıdır; "
           "kalibrasyon varsa gerçek satış gözlemleriyle ölçeklenir. Göreli karşılaştırma içindir, ölçülmüş satış değildir.",
           ("talep skoru", "talep puani", "ilgi puani", "skor"), "tekli-ozet"),
    Kavram("van-westendorp", "Van Westendorp fiyat bölgeleri",
           "Her kişiye dört eşik sorulur: şüphe uyandıracak kadar ucuz, ucuz, pahalı ama düşünülebilir, asla almam. "
           "Eğrilerin kesişimleri kabul edilebilir aralığı (alt ve üst sınır), optimal fiyatı (OPP) ve kayıtsızlık fiyatını (IPP) verir. "
           "Kişi sayısı azsa bölgeler geniş ve güvenilirliği düşük olur.",
           ("van westendorp", "opp", "ipp", "fiyat bolge", "kabul edilebilir aralik", "optimal fiyat"), "tekli-fiyat"),
    Kavram("dayanak", "Dayanak etiketleri",
           "Her sayının yanında nereden geldiği yazar: 'ajan' (panel cevabı), 'kural varsayımı' (sabit iş kuralı ya da sektör "
           "varsayımı), 'LLM tahmini' (dil modelinin bilgisinden, ör. marka profili), 'ERP' (firmanın gerçek verisi), "
           "'kullanıcı girdisi' (sizin girdiğiniz değer). Kural varsayımlarını kendi verinizle değiştirebilirsiniz.",
           ("dayanak", "neye dayan", "nereden geliyor", "kaynak", "basis", "etiket")),
    Kavram("iade", "İade tahmini",
           "Bölge ve kanalın taban iade oranına ürün özelliklerinden (ör. bol kesim, beden hassasiyeti) gelen kural tabanlı "
           "puanlar eklenir. Gerçek iade veriniz varsa varsayımlar bölümünden bölge taban oranını girin.",
           ("iade",), "tekli-iade"),
    Kavram("satis-tahmini", "30/60/90/120 gün satış",
           "Ulaşılabilir kitle x panelden gelen fiyat kabulü x dönüşüm tavanı ile talep eğrisi kurulur ve üretim adediyle sınırlanır. "
           "Talep skoru ve fiyat kabulü ajandan, kitle ve dönüşüm varsayımdır; aralık düşük / orta / yüksek senaryodur.",
           ("satis tahmini", "30 gun", "60 gun", "90 gun", "120 gun", "kac tane satar", "ne kadar satar"), "tekli-satis"),
    Kavram("dagitim", "Üretim dağıtımı",
           "Bütçe, bölgelerin beklenen talebine ve seçilen hedefe (dengeli / kâr / karışık) göre dağıtılır; talep bütçeden azsa "
           "fazla üretmemek için bütçenin bir kısmı harcanmaz.",
           ("dagitim", "butce dagit", "kac adet uret", "uretim adedi"), "tekli-dagitim"),
    Kavram("kanibalizasyon", "Kanibalizasyon",
           "Koleksiyonda aynı kategorideki iki ürüne hevesli kişiler büyük ölçüde örtüşüyorsa biri diğerinin satışını yiyebilir. "
           "Oran, ortak hevesli kişi sayısının paydaya bölünmesidir; farklı kategorideki ürünler eşleştirilmez.",
           ("kanibal", "birbirini yiyor", "ortusme"), "koleksiyon-ozet"),
    Kavram("erisim", "Erişim eğrisi",
           "Ürünler sırayla eklendikçe paneldeki kişilerin yüzde kaçının en az bir ürüne hevesli olduğunu gösterir. Yeni kişi "
           "eklemeyen ürünün hevesli kişileri zaten önceki ürünlerce kapsanmıştır.",
           ("erisim", "kapsama", "reach"), "koleksiyon-ozet"),
    Kavram("rol", "Ürün rolleri",
           "Koleksiyonda her ürün panel ilgisine göre hero, çekirdek, tamamlayıcı, destek, riskli ya da belirsiz olarak "
           "sınıflanır; nedeni ürün satırında yazar.", ("rol", "hero", "cekirdek", "tamamlayici", "riskli"), "koleksiyon-urunler"),
    Kavram("vitrin", "Vitrin turu",
           "Kişilere ürünler gruplar halinde yan yana gösterilir; en çok / en az seçilenler ve birlikte seçilen çiftler çıkar. "
           "Konum etkisi (ilk sıradakinin daha çok seçilmesi) ayrıca ölçülür.", ("vitrin", "kombin", "yan yana"), "koleksiyon-vitrin"),
    Kavram("denetim", "Mantık denetimi",
           "Her koşudan sonra kural tabanlı kontroller çalışır (ör. farklı kategoride kanibalizasyon, tutarsız fiyat). Denetim "
           "sonucun kendi içinde tutarlı olup olmadığını ölçer, doğru olup olmadığını ölçmez.",
           ("denetim", "tutarli", "kontrol"), "tekli-denetim"),
    Kavram("panel", "Panel / ajanlar",
           "Sonuçlar bir dil modelinin canlandırdığı sentetik tüketici panelinden gelir; kişiler bölge ve hedef kitle "
           "dağılımına göre seçilir. Gerçek satış verisiyle kalibre edilene kadar mutlak adetler göreli karşılaştırma kadar "
           "güvenilir değildir.", ("ajan", "panel", "persona", "kim cevapladi", "kime soruldu", "sentetik")),
    Kavram("marka", "Marka profili",
           "Marka adı verilirse fiyat çarpanı, fiyat duyarlılığı ve bölgesel güç bir profil olarak çıkarılır. Kaynak dil modelinin "
           "bilgisi ise 'LLM tahmini' etiketlidir; düzenleyebilirsiniz. Marka listesi sabit değildir, her marka için aynı mantık işler.",
           ("marka", "marka profili", "fiyat carpani")),
    Kavram("yeni-magaza", "Yeni mağaza öngörüsü",
           "Yeni lokasyonun satışı ERP'deki benzer mağazaların gerçek satışından tahmin edilir. ERP bağlı değilse ekran etiketli "
           "sentetik örnek veriyle çalışır; bu durumda sonuç demo amaçlıdır.", ("yeni magaza", "magaza ac", "avm"), "yeni-magaza"),
]

# Sistemde olmayan ya da yalnızca ERP bağlantısıyla gelen işler: dürüstçe söylenir.
SINIRLAR: List[Dict[str, str]] = [
    {"anahtar": "erp|gecmis satis|backtest|geriye donuk|stok devir|replenishment|ikmal|sevkiyat",
     "metin": "Geçmiş satış, stok ve sevkiyat verisi ancak ERP bağlantısı kurulduğunda kullanılabilir. Bu ekranlardaki "
              "sonuçlar ERP verisi değil, panel ve kural varsayımlarıdır (yeni mağaza ekranı hariç)."},
    {"anahtar": "eritme|kampanya takvimi|perakende takvimi|black friday",
     "metin": "Mevcut stok için eritme planı ve perakende takvimine göre kampanya planı tasarım aşamasında; arayüzde henüz "
              "ekranı yok. Tekli ürün sonucundaki 'Fiyat planı' ve 'Kampanya senaryoları' yeni ürün için benzer bir görünüm verir."},
    {"anahtar": "rakip fiyat|rakip site|rakip izleme",
     "metin": "Rakip sitelerin otomatik izlenmesi henüz bağlı değil. Tekli üründe bölge bazında rakip fiyatını varsayımlar "
              "bölümünden elle girebilirsiniz; kampanya senaryosu bunu kullanır."},
]
