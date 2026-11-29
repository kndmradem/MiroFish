"""Uygulama içi asistan: olgu seçimi, yönlendirme, dayanak etiketi, uydurma sayı koruması, LLM gizlilik politikası."""
import base64
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.asistan import motor
from app.asistan.metin import sayilar
from app.asistan.routes import asistan as asistan_servisi
from app.asistan.servis import Asistan, SoruIstegi
from app.main import app

from .test_collection import _upload, _wait, client  # noqa: F401  (fixture)

IMG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 50).decode()
YEREL = SimpleNamespace(llm_api_key="ollama", llm_base_url="http://localhost:11434/v1", llm_model="qwen2.5:7b-instruct")
BULUT = SimpleNamespace(llm_api_key="sk-x", llm_base_url="https://api.openai.com/v1", llm_model="gpt-4o-mini")
YOK = SimpleNamespace(llm_api_key=None, llm_base_url="https://api.openai.com/v1", llm_model="gpt-4o-mini")


@pytest.fixture(scope="module")
def tekli():
    with TestClient(app) as c:
        r = c.post("/api/predict", json={"product_name": "Kışlık Oversize Yün Kaban", "image_base64": IMG,
                                         "technical_specs": "GSM 450, %80 yün", "unit_cost": 25.5,
                                         "total_production_budget": 100000, "target_regions": ["EU", "MENA", "TR"]})
        assert r.status_code == 200
        return r.json()


def _sor(c, soru, sonuc=None, ekran="/", gecmis=None, **baglam):
    b = {"tur": "tekli", "sonuc": sonuc} if sonuc else baglam or {"tur": "yok"}
    r = c.post("/api/asistan/sor", json={"soru": soru, "ekran": ekran, "baglam": b, "gecmis": gecmis or []})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def kural_modu(monkeypatch):
    monkeypatch.setenv("ASISTAN_LLM", "kapali")


def test_tekli_veri_sorusu_bolgeye_ve_konuya_gore_olgu_ve_yonlendirme(tekli, kural_modu):
    with TestClient(app) as c:
        a = _sor(c, "EU'da 90 günde kaç adet satar?", tekli)
    assert a["niyet"] == "veri" and a["mod"] == "kural"
    assert "90. gün" in a["cevap"] and a["kaynaklar"][0]["metin"].startswith("EU kümülatif satış")
    assert all(k["dayanak"] for k in a["kaynaklar"])  # her olgu dayanağıyla
    assert a["yonlendirmeler"][0]["bolum"] == "satis" and a["yonlendirmeler"][0]["bolge"] == "EU"


def test_devam_sorusu_onceki_bolgeyi_ve_konu_ekranini_kullanir(tekli, kural_modu):
    with TestClient(app) as c:
        a = _sor(c, "iade neden yüksek?", tekli, gecmis=[{"rol": "kullanıcı", "metin": "TR için durum ne?"}])
    assert a["kaynaklar"][0]["metin"].startswith("TR iade tahmini")
    assert all(k["metin"].startswith("TR") or "TR" not in k["metin"][:4] for k in a["kaynaklar"])
    assert any(y["bolum"] == "iade" for y in a["yonlendirmeler"])


def test_kavram_dayanak_yonlendirme_sinir_ve_konu_disi(tekli, kural_modu):
    with TestClient(app) as c:
        assert "kesişim" in _sor(c, "Van Westendorp nedir?", tekli)["cevap"]
        d = _sor(c, "Önerilen fiyat neye dayanıyor?", tekli)
        assert d["niyet"] == "dayanak" and "kural varsayımı" in d["cevap"]
        y = _sor(c, "Koleksiyon yükleme nerede?", tekli)
        assert y["niyet"] == "yonlendirme" and y["yonlendirmeler"][0]["href"] == "/koleksiyon"
        s = _sor(c, "Eritme planı var mı?", tekli)
        assert s["niyet"] == "sinir" and "henüz" in s["cevap"]
        k = _sor(c, "Yarın hava nasıl olacak?", tekli)
        assert k["niyet"] == "konu_disi" and not k["kaynaklar"] and not k["yonlendirmeler"]


def test_sonucta_olmayan_bolge_icin_baska_bolgenin_sayisini_vermez(tekli, kural_modu):
    with TestClient(app) as c:
        a = _sor(c, "ABD'de 90 günde kaç adet satar?", tekli)  # sonuç EU, MENA, TR
    assert "US bölgesi yok" in a["cevap"] and not a["kaynaklar"] and not a["yonlendirmeler"]


def test_sonuc_yokken_uydurmaz_once_calistirmayi_soyler(kural_modu):
    with TestClient(app) as c:
        a = _sor(c, "Kaç adet üretmeliyim?", ekran="/")
    assert "henüz" in a["cevap"] and not a["kaynaklar"]
    assert not any(ch.isdigit() for ch in a["cevap"])


def test_koleksiyon_sonucunu_sunucudan_okur_urun_adiyla_bulur(client, kural_modu):  # noqa: F811
    prev = _upload(client).json()
    cid = prev["collection_id"]
    client.post(f"/api/collections/{cid}/confirm", json={"meta": prev["meta"], "items": [p["item"] for p in prev["items"]]})
    client.post(f"/api/collections/{cid}/run", json={})
    _wait(client, cid)
    a = _sor(client, "Keten pantolon için karar ne?", ekran="/koleksiyon", tur="koleksiyon", cid=cid)
    assert a["kaynaklar"] and "SW27-002" in a["kaynaklar"][0]["metin"]
    assert all("SW27-002" in k["metin"] or "(" not in k["metin"][:40] for k in a["kaynaklar"])
    assert a["yonlendirmeler"][0]["sekme"] == "Ürünler" and a["yonlendirmeler"][0]["sku"] == "SW27-002"
    g = _sor(client, "Genel durum nasıl?", ekran="/koleksiyon", tur="koleksiyon", cid=cid)
    assert "değerlendirildi" in g["cevap"]
    # bilinmeyen koleksiyon: hata değil, veri yok
    y = _sor(client, "Karar ne?", ekran="/koleksiyon", tur="koleksiyon", cid="yok-boyle-bir-sey")
    assert "henüz" in y["cevap"]


# ---------- LLM modu ----------

class SahteLLM:
    def __init__(self, cevap):
        self.cevap, self.istem = cevap, None

    async def chat_json(self, system, prompt, retries=1):
        self.istem = prompt
        if isinstance(self.cevap, Exception):
            raise self.cevap
        return self.cevap


async def _llm_sor(tekli, cevap, soru="EU'da 90 günde kaç adet satar?"):
    sahte = SahteLLM(cevap)
    a = Asistan(YEREL, llm_fabrika=lambda pol: sahte)
    return await a.sor(SoruIstegi(soru=soru, ekran="/", baglam={"tur": "tekli", "sonuc": tekli})), sahte


@pytest.mark.anyio
async def test_llm_cevabi_olgulardaki_sayilarla_kabul_edilir(tekli):
    eu = next(r for r in tekli["regional_breakdown"] if r["region"] == "EU")
    m90 = next(m for m in eu["forecast"]["milestones"] if m["day"] == 90)
    adet = f"{m90['units']:,}".replace(",", ".")
    c, sahte = await _llm_sor(tekli, {"cevap": f"EU'da 90 günde yaklaşık {adet} adet (ajan + kural varsayımı).",
                                      "olgular": ["O999", "O1"], "ekranlar": ["tekli-satis", "uydurma-ekran"]})
    assert c.mod == "llm" and adet in c.cevap
    assert "OLGULAR" in sahte.istem and "<<<" in sahte.istem
    assert [y.id for y in c.yonlendirmeler].count("tekli-satis") == 1
    assert all(y.id != "uydurma-ekran" for y in c.yonlendirmeler)


@pytest.mark.anyio
async def test_llm_uydurma_sayi_yazarsa_kural_cevabina_doner(tekli):
    c, _ = await _llm_sor(tekli, {"cevap": "EU'da 90 günde 987654 adet satar, kesin.", "olgular": [], "ekranlar": []})
    assert c.mod == "kural" and "987654" not in c.cevap
    assert any("olmayan bir sayı" in u for u in c.uyarilar)


@pytest.mark.anyio
async def test_llm_ulasilamazsa_kural_cevabi_ve_uyari(tekli):
    c, _ = await _llm_sor(tekli, RuntimeError("bağlantı reddedildi"))
    assert c.mod == "kural" and c.kaynaklar and any("ulaşılamadı" in u for u in c.uyarilar)


def test_llm_politikasi_bulutu_varsayilanda_kapatir(monkeypatch):
    monkeypatch.delenv("ASISTAN_LLM", raising=False)
    monkeypatch.delenv("ASISTAN_LLM_BASE_URL", raising=False)
    assert motor.llm_politikasi(YEREL)["durum"] == "açık"
    p = motor.llm_politikasi(BULUT)
    assert p["durum"] == "kapalı" and "buluta" in p["neden"]
    assert motor.llm_politikasi(YOK)["durum"] == "kapalı"
    monkeypatch.setenv("ASISTAN_LLM", "acik")
    assert motor.llm_politikasi(BULUT)["durum"] == "açık"
    monkeypatch.setenv("ASISTAN_LLM", "kapali")
    assert motor.llm_politikasi(YEREL)["durum"] == "kapalı"


def test_sayi_dogrulama_bicim_farklarini_tolere_eder():
    assert not motor.sayilari_dogrula("1.204 adet, %68,7 marj, $81.45", ["1,204 adet; marj %68.7; fiyat $81.45"])
    assert motor.sayilari_dogrula("1.300 adet", ["1,204 adet"]) == ["1.300"]
    assert "1204" in sayilar("1.204")


def test_durum_ucu_anahtar_sizdirmaz():
    with TestClient(app) as c:
        d = c.get("/api/asistan/durum").json()
    assert d["salt_okunur"] is True and "api_key" not in d["llm"] and "base_url" not in d["llm"]
    assert any(e["id"] == "koleksiyon-urunler" for e in d["ekranlar"])
    assert asistan_servisi.cfg is not None
