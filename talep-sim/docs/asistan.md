# Uygulama içi asistan

Sağ alttaki **Asistana sor** düğmesi her ekranda açılır. Müşterinin ekrandaki sonuçla ilgili sorularını cevaplar, sayının
neye dayandığını söyler ve doğru ekrana / sekmeye / bölüme götürür.

## Kapsam

| Soru türü | Örnek | Ne yapar |
|---|---|---|
| Veri | "EU'da 90 günde kaç adet satar?", "Keten pantolon için karar ne?" | Ekrandaki sonuçtan ilgili olguları (ürün, bölge, konuya göre) seçer, her birini dayanağıyla verir |
| Dayanak | "Önerilen fiyat neye dayanıyor?", "Bu güvenilir mi?" | Dayanak etiketlerini ve o sayının "nasıl hesaplandı" açıklamasını verir |
| Kavram | "Van Westendorp nedir?", "Kanibalizasyon ne demek?" | Sabit sözlükten açıklar, varsa ekrandaki karşılığını ekler |
| Yönlendirme | "Koleksiyon yükleme nerede?" | Ekran kataloğundan doğru sayfa / sekme / bölümü önerir; düğmeye basınca oraya gider |
| Sınır | "Eritme planı var mı?", "ERP verisi kullanılıyor mu?" | Henüz olmayan ya da ERP gerektiren işi dürüstçe söyler |
| Konu dışı | "Yarın hava nasıl?" | Yalnızca uygulama hakkında yardım edebileceğini söyler |

Devam soruları ("peki MENA?") önceki sorunun ürün/bölgesini taşır. Sorulan bölge sonuçta yoksa başka bölgenin sayısı
verilmez; "bu bölge hesaplanmadı" denir.

## Veri kaynakları

* **Tekli ürün:** ekrandaki sonuç (ham ajan cevapları ve eğriler çıkarılarak) istekle gönderilir.
* **Koleksiyon / toplu:** yalnızca açık koleksiyonun kimliği gönderilir, sonuç sunucudan okunur.
  Ekranda denenen "ne olur" senaryosu (fiyat, bütçe, karar değişikliği) değil, kayıtlı sonuç okunur.
* **Sabit bilgi:** `backend/app/asistan/bilgi.py` (ekran kataloğu, kavramlar, sınırlar). Marka ya da müşteriye özel bilgi içermez.
* Yeni mağaza ekranında şimdilik yalnızca kavram / yönlendirme cevabı verilir.

## Cevap üretimi ve "uydurma sayı yok" kuralı

1. Sonuçtan tek cümlelik **olgular** çıkarılır; her olgunun dayanağı (ajan / kural varsayımı / LLM tahmini / ERP / kullanıcı girdisi) ve ekrandaki yeri vardır.
2. **Kural modu** (her zaman çalışır): seçilen olgular madde madde, dayanak çipleriyle gösterilir.
3. **LLM modu** (yerel model açıksa): olgular numaralı listeyle modele verilir, model yalnızca onları sade dille anlatır.
   Cevaptaki her sayı olgularda / soruda geçmiyorsa cevap **reddedilir** ve kural cevabı gösterilir. Model bağlantı yazamaz,
   yönlendirmeyi yalnızca katalogdaki kimliklerle yapabilir. Model ulaşılamazsa kural cevabı + uyarı.

## Güvenlik / yetki sınırı

* Salt okunur: hiçbir kaydı değiştirmez, koşu başlatmaz, karar değiştirmez.
* Yalnızca istekteki sonucu ya da adı verilen tek koleksiyonu okur.
* Olgulardaki müşteri metni (ürün adı, itiraz) modele "veri" olarak verilir; içindeki talimatlar uygulanmaz.
* **Müşteri verisi buluta gitmez:** LLM yalnızca uç nokta yerelse (localhost, özel ağ, Ollama) kullanılır.

| Ortam değişkeni | Varsayılan | Anlamı |
|---|---|---|
| `ASISTAN_LLM` | `otomatik` | `otomatik`: yalnız yerel LLM; `acik`: bulut LLM'e de izin; `kapali`: hep kural modu |
| `ASISTAN_LLM_BASE_URL` | `LLM_BASE_URL` | Asistan için ayrı model uç noktası (ör. `http://localhost:11434/v1`) |
| `ASISTAN_LLM_MODEL` | `LLM_MODEL_NAME` | Ör. `qwen2.5:7b-instruct` |

## Uç noktalar

* `POST /api/asistan/sor` → `{cevap, mod, niyet, kaynaklar[], yonlendirmeler[], oneriler[], uyarilar[], llm}`
* `GET /api/asistan/durum` → LLM durumu (anahtar ve adres döndürülmez), ekran kataloğu

## Sonraki adımlar (açık)

* Yeni mağaza sonucunu olgulara eklemek; koleksiyonda "ne olur" senaryosunu da okumak.
* ERP bağlanınca geçmiş satış / stok sorularını ERP olgularıyla cevaplamak (dayanak: ERP).
* Soru-cevap kaydı (yalnız yerel, KVKK uyumlu) ile hangi soruların cevapsız kaldığını görmek.
