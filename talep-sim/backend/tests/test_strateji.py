"""Pazara giriş S1: kaynak ayrıştırıcıları, piyasa nabzı, eskime, tetikleyiciler, ülke puanı ve API.

Örnek yanıtlar 3 Aralık 2026'da canlı TCMB ve Eurostat yanıtlarından kısaltıldı (tests/fixtures/strateji).
"""
import asyncio
import json
from datetime import date, datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.strateji import kaynaklar as K
from app.strateji import nabiz as N
from app.strateji.puan import BolgeSonucu, SiralamaIstegi, ivme_bileseni, sirala

FX = Path(__file__).parent / "fixtures" / "strateji"


def _txt(name):
    return (FX / name).read_text(encoding="utf-8")


def test_tcmb_ayristir_satis_kuru_ve_birim():
    tarih, kur = K.tcmb_ayristir(_txt("tcmb_today.xml"))
    assert tarih == "2026-12-02"
    assert kur["USD"] == pytest.approx(50.8592)
    assert kur["EUR"] == pytest.approx(55.2432)
    assert kur["JPY"] == pytest.approx(0.316380)  # 100 birim -> 1 birim
    assert "XDR" not in kur                         # satış kuru boş


def test_jsonstat_sabit_boyut_ve_eksik_deger():
    j = json.loads(_txt("hicp_de_nl.json"))
    with pytest.raises(ValueError):
        K.jsonstat_seriler(j)  # coicop18 iki değerli, seçilmeden okunamaz
    top = K.jsonstat_seriler(j, sabit={"coicop18": "TOTAL"})
    assert top["DE"][-1] == ("2026-11", 2.7, "e")
    assert top["NL"][-1] == ("2026-11", 3.0, "e")
    giyim = K.jsonstat_seriler(j, sabit={"coicop18": "CP03"})
    assert giyim["DE"][-1] == ("2026-10", -0.1, None)  # Kasım değeri henüz yok


def test_eurostat_olcum_gecmis_ve_tahmini():
    j = json.loads(_txt("guven_de_nl.json"))
    o = {x.ulke: x for x in K.eurostat_olcumler(j, "https://u", "tuketici_guveni", {"DE": "DE", "NL": "NL"}, "Eurostat")}
    assert o["DE"].deger == -14.3 and o["DE"].donem == "2026-11"
    assert o["DE"].gecmis[0] == ("2026-08", -12.6)
    assert o["DE"].yayin_tarihi == "2026-11-27" and o["DE"].dayanak == "A"


def test_elle_veri_kaynaksiz_satir_alinmaz(tmp_path):
    p = tmp_path / "elle_veri.csv"
    p.write_text("ulke,gosterge,deger,donem,kaynak_adi,kaynak_url,yayin_tarihi,not\n"
                 "TR,enflasyon,29.77,2026-10,TÜİK,https://x.example/a,2026-11-04,\n"
                 "AE,enflasyon,2.0,2026-09,uydurma,,2026-10-01,\n"
                 "SA,enflasyon,abc,2026-09,x,https://x.example/b,2026-10-01,\n", encoding="utf-8")
    rows = K.elle_veri_oku(p)
    assert [(r.ulke, r.deger, r.dayanak) for r in rows] == [("TR", 29.77, "W")]


def _mock_client(fail=()):
    def handler(req: httpx.Request):
        u = str(req.url)
        if "tcmb" in u:
            return httpx.Response(503) if "tcmb" in fail else httpx.Response(200, text=_txt("tcmb_today.xml"))
        if "ei_bsco_m" in u:
            return httpx.Response(200, text=_txt("guven_de_nl.json"))
        if "prc_hicp_minr" in u:
            j = json.loads(_txt("hicp_de_nl.json"))
            sec = "CP03" if "coicop18=CP03" in u else "TOTAL"
            # canlı istek tek coicop döner: örneği o coicop'a indir
            rows = K.jsonstat_seriler(j, sabit={"coicop18": sec})
            out = {"version": "2.0", "updated": j["updated"], "id": ["coicop18", "geo", "time"], "size": [1, 2, 3],
                   "dimension": {"coicop18": {"category": {"index": {sec: 0}}},
                                 "geo": {"category": {"index": {"DE": 0, "NL": 1}}},
                                 "time": {"category": {"index": {"2026-09": 0, "2026-10": 1, "2026-11": 2}}}},
                   "value": {}, "status": {}}
            for gi, g in enumerate(("DE", "NL")):
                for p, v, s in rows[g]:
                    k = str(gi * 3 + ["2026-09", "2026-10", "2026-11"].index(p))
                    out["value"][k] = v
                    if s:
                        out["status"][k] = s
            return httpx.Response(200, json=out)
        return httpx.Response(404)
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.fixture
def veri_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("STRATEJI_DIR", str(tmp_path))
    return tmp_path


async def test_tazele_goruntu_yazar_ve_kaynak_tasir(veri_dir):
    n = await N.tazele(_mock_client(), d=veri_dir)
    g = {(x.ulke, x.gosterge, x.alt): x for x in n.gostergeler}
    assert g[("TR", "kur_try", "USD")].deger == pytest.approx(50.8592)
    assert g[("DE", "kur_try", "EUR")].kaynak_url == K.TCMB_URL
    assert g[("DE", "enflasyon", "")].deger == 2.7 and g[("DE", "enflasyon", "")].tahmini
    assert g[("NL", "tuketici_guveni", "")].deger == -16.6
    assert g[("TR", "enflasyon", "")].dayanak == "W"          # elle girilen, linkli
    assert all(x.kaynak_url.startswith("https://") for x in n.gostergeler)
    assert (veri_dir / "nabiz" / f"{n.id}.json").exists() and N.son(veri_dir).id == n.id


async def test_kaynak_dusunce_onceki_deger_etiketle_tasinir(veri_dir):
    ilk = await N.tazele(_mock_client(), d=veri_dir)
    raw = N.goruntu_olustur(*await N.topla(_mock_client(fail=("tcmb",)), N.ulkeler()), onceki=ilk,
                            simdi=datetime(2030, 1, 1))
    kur = [x for x in raw.gostergeler if x.gosterge == "kur_try"]
    assert kur and all(x.onceki_goruntuden for x in kur)
    assert any("tcmb" in h for h in raw.hatalar)
    assert raw.kurlar == ilk.kurlar


def test_eskime_kur_ve_aylik():
    g = N.Gosterge(ulke="TR", gosterge="kur_try", ad="", birim="", deger=1, donem="2026-12-02", dayanak="A",
                   kaynak_adi="", kaynak_url="https://x")
    assert N.eskime(g, date(2026, 12, 3)).durum == "taze"
    assert N.eskime(g, date(2026, 12, 9)).durum == "bayat"
    a = g.model_copy(update={"gosterge": "enflasyon", "donem": "2026-10"})
    assert N.eskime(a, date(2026, 12, 3)).durum == "taze"     # 33 gün
    assert N.eskime(a, date(2026, 12, 20)).durum == "bayat"   # 50 gün


def _n(nid, kur_eur=55.0, enf_de=2.7, guven_de=-14.3):
    def gg(u, gs, v, donem, alt=""):
        return N.Gosterge(ulke=u, gosterge=gs, ad=N.GOSTERGELER[gs][0], birim="", deger=v, donem=donem,
                          dayanak="A", kaynak_adi="k", kaynak_url="https://x", alt=alt)
    return N.Nabiz(id=nid, olusturma=nid, gostergeler=[
        gg("DE", "kur_try", kur_eur, "2026-12-02", "EUR"), gg("DE", "enflasyon", enf_de, "2026-11"),
        gg("DE", "tuketici_guveni", guven_de, "2026-11")])


def test_degisiklik_tetikleyicileri():
    eski, yeni = _n("a"), _n("b", kur_eur=58.0, enf_de=2.9, guven_de=-18.0)
    d = {x.gosterge: x for x in N.degisiklikler(eski, yeni, {"DE": "Almanya"})}
    assert d["kur_try"].tetik and "%+5.5" in d["kur_try"].cumle
    assert not d["enflasyon"].tetik                            # 0,2 puan
    assert d["tuketici_guveni"].tetik                          # 3,7 puan
    assert N.degisiklikler(eski, _n("c"), {}) == []


def _ist(**kw):
    return SiralamaIstegi(bolgeler=[BolgeSonucu(bolge="EU", talep_skoru=70, fiyat_usd=60, marj_pct=55),
                                    BolgeSonucu(bolge="TR", talep_skoru=60, fiyat_usd=40, marj_pct=40),
                                    BolgeSonucu(bolge="US", talep_skoru=30, fiyat_usd=70, marj_pct=20)], **kw)


def _canli_nabiz():
    hicp = json.loads(_txt("hicp_de_nl.json"))
    olc = K.eurostat_olcumler(hicp, "https://h", "enflasyon", {"DE": "DE", "NL": "NL"}, "E", {"coicop18": "TOTAL"})
    olc += K.eurostat_olcumler(json.loads(_txt("guven_de_nl.json")), "https://g", "tuketici_guveni",
                               {"DE": "DE", "NL": "NL"}, "E")
    olc += K.elle_veri_oku(N.PAKET_DIR / "elle_veri.csv")
    return N.eskime_uygula(N.goruntu_olustur("2026-12-02", {}, olc, [], set(), None, datetime(2026, 12, 3)),
                           date(2026, 12, 3))


def test_siralama_bilesen_dayanak_ve_saglamlik():
    s = sirala(_ist(ulkeler=["DE", "NL", "TR", "US"]), N.ulkeler(), _canli_nabiz())
    assert [u.ulke for u in s.ulkeler][:2] in (["DE", "NL"], ["NL", "DE"])
    assert s.ulkeler[-1].ulke == "US"
    de = next(u for u in s.ulkeler if u.ulke == "DE")
    b = {x.anahtar: x for x in de.bilesenler}
    assert b["talep"].dayanak == ["S"] and "bölge düzeyinde" in b["talep"].aciklama
    assert "A" in b["ivme"].dayanak and "-14.3" in b["ivme"].aciklama.replace(",", ".")
    assert b["giris"].dayanak == ["K"]
    us = next(u for u in s.ulkeler if u.ulke == "US")
    assert {x.anahtar: x for x in us.bilesenler}["ivme"].veri_yok
    assert sum(u.ilk_sira_orani for u in s.ulkeler) == pytest.approx(1.0)
    assert s.saglamlik_durumu in ("saglam", "kirilgan", "belirsiz") and s.saglamlik
    tr = {x.anahtar: x for x in next(u for u in s.ulkeler if u.ulke == "TR").bilesenler}
    assert "enflasyon %29.8" in tr["ivme"].aciklama and tr["ivme"].puan < 40  # yüksek enflasyon cezası


def test_ayni_girdi_farkli_nabiz_farkli_ivme():
    """Canlılık kuralı: piyasa verisi değişince puan değişmeli (şablon strateji olmamalı)."""
    a = sirala(_ist(ulkeler=["DE"]), N.ulkeler(), _n("a", guven_de=-14.3))
    b = sirala(_ist(ulkeler=["DE"]), N.ulkeler(), _n("b", guven_de=-25.0, enf_de=6.0))
    assert a.ulkeler[0].puan > b.ulkeler[0].puan


def test_api_siralama_ve_degisiklik(veri_dir):
    N.kaydet(_n("20261201-000000"), veri_dir)
    N.kaydet(_n("20261203-000000", kur_eur=58.5), veri_dir)
    c = TestClient(app)
    body = json.loads(_ist(ulkeler=["DE", "NL"], nabiz_id="20261201-000000").model_dump_json())
    r = c.post("/api/strateji/siralama", json=body)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["nabiz_id"] == "20261201-000000"                 # kayıtlı stratejinin görüntüsü
    assert j["guncellenmeli"] and j["degisiklikler"][0]["gosterge"] == "kur_try"
    body.pop("nabiz_id")
    yeni = c.post("/api/strateji/siralama", json=body).json()
    assert yeni["nabiz_id"] == "20261203-000000" and not yeni["guncellenmeli"] and yeni["degisiklikler"] == []
    assert c.get("/api/strateji/nabiz").json()["id"] == "20261203-000000"
    assert len(c.get("/api/strateji/ulkeler").json()) >= 10
    assert c.post("/api/strateji/siralama", json={"bolgeler": []}).status_code == 422


# ---------------------------------------------------------------- S2: net kâr, zamanlama, dalgalar, kanallar
from app.strateji import plan as P  # noqa: E402


def test_net_kar_ulke_giderleri_ve_model_farki():
    nk = P.net_kar("DE", 60, 15, "pazaryeri", None, None)
    adlar = " ".join(k.ad for k in nk.kalemler).lower()
    assert "kdv" in adlar and "komisyon" in adlar and "kargo" in adlar
    assert nk.kar_alt < nk.kar_ust < 60 - 15                 # giderler düşülünce brüt kârdan az
    assert nk.marj_alt_pct < nk.marj_ust_pct
    kendi = P.net_kar("DE", 60, 15, "kendi_site", None, None)
    assert kendi.kar_ust != nk.kar_ust                        # satış modeli sonucu değiştirir
    zarar = P.net_kar("DE", 20, 15, "pazaryeri", None, None)
    assert zarar.kar_alt < 0 and any("zarar" in u for u in zarar.uyarilar)
    assert P.kar_puani(zarar) < P.kar_puani(nk)


def test_zamanlama_indirim_haftasi_cezali():
    # Kasım sonu (Black Friday) girişi, şubat girişinden kötü olmalı
    bf, _, _ = P.zamanlama("DE", "EU", date(2026, 11, 16))
    sakin, _, _ = P.zamanlama("DE", "EU", date(2027, 2, 15))
    assert bf < sakin
    gt, neden = P.giris_tarihi("DE", "EU", date(2026, 11, 16))
    assert gt.weekday() == 0 and gt >= date(2026, 11, 16) and neden


def test_dalgalar_butce_sinirlar():
    sirali = [("DE", "Almanya", "EU", 70.0), ("NL", "Hollanda", "EU", 69.0), ("PL", "Polonya", "EU", 60.0),
              ("FR", "Fransa", "EU", 55.0), ("IT", "İtalya", "EU", 50.0), ("ES", "İspanya", "EU", 45.0),
              ("AT", "Avusturya", "EU", 40.0)]
    bol = P.FirmaProfili(pazarlama_butcesi_usd=20000, test_payi_pct=30)
    d, notlar = P.dalgalar(sirali, "kirilgan", bol, date(2027, 2, 1))
    assert len(d[0].ulkeler) == 2 and len(d) == 3
    assert d[1].baslangic > d[0].baslangic and "6. haftasında" in d[1].kosul
    assert any("beklenen" in n for n in notlar)
    dar = P.FirmaProfili(pazarlama_butcesi_usd=4000, test_payi_pct=30)   # 1.200 $ test bütçesi
    d2, n2 = P.dalgalar(sirali, "kirilgan", dar, date(2027, 2, 1))
    assert len(d2[0].ulkeler) == 1 and any("yetmiyor" in n for n in n2)


def test_kanal_plani_aralik_kaynak_ve_uyari():
    nk = P.net_kar("DE", 60, 15, "pazaryeri", None, None)
    k = P.kanal_plani("DE", "Almanya", 3000, "pazaryeri", 60, nk, aylik_kapasite=5)
    assert abs(sum(s.butce_usd for s in k.satirlar) - 3000) <= len(k.satirlar)
    for s in k.satirlar:
        if s.siparis_p50 is not None:
            assert s.siparis_p10 <= s.siparis_p50 <= s.siparis_p90
    assert any(s.erisim_kaynak and s.erisim_kaynak["url"].startswith("http") for s in k.satirlar)
    assert k.toplam_siparis_p10 <= k.toplam_siparis_p90
    assert any("kapasite" in u for u in k.uyarilar)
    toptan = P.kanal_plani("DE", "Almanya", 3000, "toptan", 60, nk)
    assert {s.kanal for s in toptan.satirlar} != {s.kanal for s in k.satirlar}


def test_siralama_firma_profiliyle_dalga_ve_kanal():
    ist = _ist(ulkeler=["DE", "NL", "TR", "US"], birim_maliyet_usd=15,
               firma=P.FirmaProfili(satis_modeli="pazaryeri", pazarlama_butcesi_usd=15000, test_payi_pct=30),
               bugun=date(2027, 2, 1))
    s = sirala(ist, N.ulkeler(), _canli_nabiz())
    assert all(u.net_kar for u in s.ulkeler)
    assert {x.anahtar for x in s.ulkeler[0].bilesenler} >= {"talep", "kar", "ivme", "giris", "zaman"}
    assert s.dalgalar and s.kanal_planlari
    assert {k.ulke for k in s.kanal_planlari} == {x.ulke for x in s.dalgalar[0].ulkeler}
    assert not any("sonraki aşamada" in y for y in s.yontem)
    # firma profili yoksa plan da yok (S1 davranışı korunur)
    s1 = sirala(_ist(ulkeler=["DE", "NL"]), N.ulkeler(), _canli_nabiz())
    assert s1.dalgalar == [] and s1.kanal_planlari == [] and s1.ulkeler[0].net_kar is None


# ---------------------------------------------------------------- 4 ülke kaynakları, S3 mesaj + reklam testi, S4 ortaklar
from app.panel.library import PanelStore  # noqa: E402
from app.strateji import mesaj as M  # noqa: E402
from app.strateji import ortak as O  # noqa: E402
from app.strateji import reklam_testi as R  # noqa: E402


def test_bls_eksik_ayi_atlar_ve_yillik_hesaplar():
    # Ekim 2025 BLS'de yok ('-'): Ekim 2026 yıllığı hesaplanamaz, Eylül kullanılır (3 Ara 2026 canlı yanıt biçimi)
    j = {"status": "REQUEST_SUCCEEDED", "Results": {"series": [{"seriesID": "CUUR0000SA0", "data": [
        {"year": "2026", "period": "M10", "value": "337.511"}, {"year": "2026", "period": "M09", "value": "336.940"},
        {"year": "2026", "period": "M08", "value": "334.980"}, {"year": "2025", "period": "M10", "value": "-"},
        {"year": "2025", "period": "M09", "value": "324.800"}, {"year": "2025", "period": "M08", "value": "323.976"}]}]}}
    o = K.bls_ayristir(j)[0]
    assert o.ulke == "US" and o.gosterge == "enflasyon" and o.donem == "2026-09"
    assert o.deger == pytest.approx(336.940 / 324.800 * 100 - 100, abs=0.05)
    assert "yayımlamadı" in o.not_ and o.gecmis[-1][0] == "2026-08"
    with pytest.raises(ValueError):
        K.bls_ayristir({"status": "REQUEST_NOT_PROCESSED"})


def test_umich_ayristir_ve_ivme_olcegi():
    csv_txt = "Table 1,,\nMonth,Year,Index\nSeptember,2026,48.1\nOctober,2026,48\nNovember,2026,51.5\n"
    o = K.umich_ayristir(csv_txt)[0]
    assert (o.ulke, o.gosterge, o.deger, o.donem, o.alt) == ("US", "tuketici_guveni", 51.5, "2026-11", "umich")
    n = N.goruntu_olustur("2026-12-03", {}, [o], [], set(), None)
    b = ivme_bileseni("US", n)
    assert b.puan is not None and b.puan < 50 and "endeks" in b.aciklama


def test_dort_ulke_elle_veri_linkli():
    olc = {(o.ulke, o.gosterge): o for o in K.elle_veri_oku(N.PAKET_DIR / "elle_veri.csv")}
    for k in [("SA", "enflasyon"), ("SA", "enflasyon_giyim"), ("KZ", "enflasyon"), ("AZ", "enflasyon")]:
        assert k in olc and olc[k].kaynak_url.startswith("https://") and olc[k].yayin_tarihi
    ul = {u.ulke: u for u in N.ulkeler()}
    assert "tüketici güveni" in ul["SA"].veri_notu and ul["AZ"].sehirler == "Bakü" and ul["KZ"].dil.startswith("Rusça")


def _nabiz_4():
    olc = K.elle_veri_oku(N.PAKET_DIR / "elle_veri.csv") + K.umich_ayristir("August,2026,51.7\nSeptember,2026,48.1\n"
                                                                             "October,2026,48\nNovember,2026,51.5\n")
    return N.goruntu_olustur("2026-12-03", {}, olc, [], set(), None, datetime(2026, 12, 3))


def test_mesaj_acilari_canli_veriden():
    n, ul = _nabiz_4(), {u.ulke: u for u in N.ulkeler()}
    kz = M.acilar(ul["KZ"], n, date(2026, 12, 3))
    assert kz[0].anahtar == "deger" and "9.2" in kz[0].gerekce[0].metin and kz[0].gerekce[0].kaynak_url
    sa = {a.anahtar for a in M.acilar(ul["SA"], n, date(2026, 12, 3))}
    assert "fark" in sa                                            # giyim fiyatı yıllık -0.2
    us = M.acilar(ul["US"], n, date(2026, 12, 3))
    assert us[0].anahtar == "guven"
    # Aynı ülke, farklı ay: sezon ve takvim açısı değişir (şablon değil)
    assert {a.baslik for a in M.acilar(ul["KZ"], n, date(2027, 6, 1))} != {a.baslik for a in kz}


class _SahteLLM:
    """Varyant yazar; ajan olarak segmente göre farklı puan verir (B reklamı fiyat duyarlı segmentlere iyi gelir)."""

    def __init__(self, bozuk_her=0):
        self.n, self.bozuk_her = 0, bozuk_her

    async def chat_json(self, system, prompt, retries=1):
        self.n += 1
        if "metin yazarısın" in system and "Reklam dili: Rusça" not in prompt:
            return {"varyantlar": [{"aci": "sezon", "baslik": f"Qış üçün {i}", "metin": f"Yeni qış parçası {i}, hər gün rahat.",
                                    "ceviri": "Kış için yeni parça", "onerilen_kitle": "genç"} for i in "abc"]}
        if "metin yazarısın" in system:
            return {"varyantlar": [
                {"aci": "deger", "baslik": "Надолго", "metin": "Качество, которое служит годами.", "ceviri": "Uzun ömür",
                 "onerilen_kitle": "30-45 yaş, fiyat bilinçli"},
                {"aci": "etkinlik_new_year", "baslik": "К Новому году", "metin": "Подарок к празднику.",
                 "ceviri": "Yılbaşı hediyesi", "onerilen_kitle": "hediye alanlar"},
                {"aci": "sezon", "baslik": "Зима", "metin": "Новая зимняя вещь.", "ceviri": "Kış", "onerilen_kitle": "genç"},
                {"aci": "x", "baslik": "", "metin": "eksik başlık atlanır"}]}
        if self.bozuk_her and self.n % self.bozuk_her == 0:
            return {"reklamlar": [{"id": "A", "dikkat": 5}]}
        fiyat_duyarli = "yüksek (" in system
        puan = {"A": 7 if fiyat_duyarli else 4, "B": 5, "C": 2}
        ids = sorted(set(__import__("re").findall(r"Reklam ([A-F]) \(", prompt)))
        return {"reklamlar": [{"id": k, "dikkat": 5, "tiklama": 4, "satin_alma": puan.get(k, 1), "neden": f"{k} nedeni"}
                              for k in ids], "en_iyi": "A" if fiyat_duyarli else "B"}


def test_reklam_testi_varyant_panel_ve_kitle():
    ul = {u.ulke: u for u in N.ulkeler()}
    llm = _SahteLLM()
    s = asyncio.run(R.reklam_testi(llm, PanelStore(), ul["KZ"], _nabiz_4(), date(2026, 12, 3), "Örnek hırka",
                                   "yün karışımlı hırka", 55, None, varyant_sayisi=4, panel=10))
    assert [v.id for v in s.varyantlar] == ["A", "B", "C"] and all(v.dayanak == ["L"] for v in s.varyantlar)
    assert len(s.cevaplar) == 10 and s.gecersiz == 0
    assert s.sonuclar[0].satin_alma >= s.sonuclar[-1].satin_alma and s.sonuclar[-1].id == "C"
    r0 = s.sonuclar[0]
    assert r0.satin_alma_p10 <= r0.satin_alma <= r0.satin_alma_p90
    assert 0 < s.kazanan_saglamlik <= 1 and s.saglamlik_cumlesi
    assert s.hedef_kitle and {k.tur for k in s.hedef_kitle} == {"segment", "yas", "cinsiyet"}
    assert "Almatı" in " ".join(s.panel_notu) and s.en_dogru_kitle.startswith(f"Reklam {s.kazanan}")
    assert len({tuple(c.sira) for c in s.cevaplar}) > 1                     # sıra her ajana farklı
    assert any("[L]" in u for u in s.uyarilar)


def test_reklam_testi_az_gecerli_cevapta_sonuc_vermez():
    ul = {u.ulke: u for u in N.ulkeler()}
    s = asyncio.run(R.reklam_testi(_SahteLLM(bozuk_her=1), PanelStore(), ul["AZ"], None, date(2026, 12, 3), "Ürün",
                                   panel=6))
    assert s.sonuclar == [] and s.kazanan is None and any("geçerli cevap" in u for u in s.uyarilar)
    assert "Bakü için uyarlandı" in " ".join(s.panel_notu)


def test_ortaklar_kaynakli_oneri_ve_model():
    s = O.ortaklar(["SA", "KZ", "AZ", "US"], "pazaryeri", bugun=date(2026, 12, 3))
    adlar = {o.ad: o for o in s.ortaklar}
    assert adlar["noon"].durum == "kaynakli" and adlar["noon"].kaynak_url.startswith("https://")
    assert adlar["Ticaret müşavirlikleri ve iş konseyleri"].durum == "oneri"
    assert not adlar["Faire"].uygun and adlar["Kaspi.kz"].uygun
    assert s.ortaklar[0].uygun and s.eksik_ulkeler == []
    assert "Zalando Partner Program" not in adlar                           # seçili olmayan ülke gelmez
    eski = O.ortaklar(["SA"], "pazaryeri", bugun=date(2027, 6, 1))
    assert any("yeniden kontrol" in o.uyari for o in eski.ortaklar)


def test_ortak_link_kontrol():
    def h(req):
        return httpx.Response(404 if "noon" in str(req.url) else 403 if "arabnews" in str(req.url) else 200)
    s = O.ortaklar(["SA"], "pazaryeri", bugun=date(2026, 12, 3))
    s = asyncio.run(O.link_kontrol(s, httpx.AsyncClient(transport=httpx.MockTransport(h))))
    d = {o.ad: o for o in s.ortaklar}
    assert d["noon"].durum == "link_bozuk" and d["Trendyol (Körfez)"].durum == "kaynakli"
    assert "engelledi" in d["Trendyol (Körfez)"].uyari and s.link_kontrol


def test_api_mesaj_ve_ortaklar(veri_dir):
    N.kaydet(_nabiz_4(), veri_dir)
    c = TestClient(app)
    r = c.post("/api/strateji/mesaj", json={"ulkeler": ["KZ", "US"], "bugun": "2026-12-03"})
    assert r.status_code == 200, r.text
    assert [p["ulke"] for p in r.json()] == ["KZ", "US"] and r.json()[0]["acilar"][0]["anahtar"] == "deger"
    o = c.get("/api/strateji/ortaklar", params={"ulkeler": "SA,AZ", "model": "toptan"}).json()
    assert o["model"] == "toptan" and o["ortaklar"][0]["uygun"]


def test_reklam_dil_kontrolu_karisik_metni_eler_ve_yeniden_ister():
    from app.strateji.reklam_testi import ceviri_sorunu, dil_sorunu
    assert dil_sorunu("رمضان 2027 için özel parça. 8 Şubat'ta hemen!", "Arapça")
    assert dil_sorunu("رمضان زiyارتك للفتيات", "Arapça")
    assert not dil_sorunu("إطلالة رمضان قطعة أنيقة لزيارات العيد", "Arapça")
    assert ceviri_sorunu("Special piece for Ramadan") and not ceviri_sorunu("Ramazan için özel parça")

    class Karisik(_SahteLLM):
        async def chat_json(self, system, prompt, retries=1):
            if "metin yazarısın" in system and "ELENENLER" not in prompt:
                return {"varyantlar": [{"aci": "sezon", "baslik": "شتاء", "metin": "رمضان 2027 için yeni kış parçası",
                                        "ceviri": "New winter piece"}]}
            if "metin yazarısın" in system:
                return {"varyantlar": [{"aci": "sezon", "baslik": "دفء الشتاء", "metin": "قطعة خفيفة لأمسيات الشتاء",
                                        "ceviri": "Kış akşamları için hafif parça", "onerilen_kitle": "kadın"},
                                       {"aci": "sezon", "baslik": "أناقة يومية", "metin": "تفاصيل حياكة مميزة",
                                        "ceviri": "Her gün şıklık, özel örgü detayı", "onerilen_kitle": "kadın"}]}
            return await super().chat_json(system, prompt, retries)
    ul = {u.ulke: u for u in N.ulkeler()}
    vs, elenen = asyncio.run(R.varyant_uret(Karisik(), "Hırka", "", 78, ul["AE"], M.acilar(ul["AE"], None, date(2026, 12, 3)),
                                            "Kadın", n=2))
    assert len(vs) == 2 and elenen and "başka alfabe" in elenen[0]


def test_en_dogru_kitle_kazanani_secmeyen_segmenti_eslestirmez():
    k = [R.KitleSatiri(grup="Lüks (Dubai)", tur="segment", n=4, satin_alma=4.8, tercih_ettigi="A", tercih_puani=5.2),
         R.KitleSatiri(grup="Genç (Doha)", tur="segment", n=2, satin_alma=3.5, tercih_ettigi="B", tercih_puani=3.5)]
    c = R.en_dogru_kitle(k, "B")
    assert c.startswith("Reklam B en çok Genç (Doha)") and "Lüks (Dubai) → Reklam A" in c
    assert "hiçbir segment" in R.en_dogru_kitle(k[:1], "B")


def test_ayni_varyant_iki_kez_alinmaz():
    class Tekrar(_SahteLLM):
        async def chat_json(self, system, prompt, retries=1):
            if "metin yazarısın" in system:
                v = {"aci": "sezon", "baslik": "شتاء جديد", "metin": "احضري لشتائك الجديد", "ceviri": "Kış için hazır ol",
                     "onerilen_kitle": "25-40 kadın"}
                w = {"aci": "sezon", "baslik": "أناقة يومية", "metin": "تفاصيل حياكة مميزة", "ceviri": "Her gün şıklık",
                     "onerilen_kitle": "30-45 kadın"}
                return {"varyantlar": [v, dict(v), w]}
            return await super().chat_json(system, prompt, retries)
    ul = {u.ulke: u for u in N.ulkeler()}
    vs, elenen = asyncio.run(R.varyant_uret(Tekrar(), "Hırka", "", 78, ul["AE"], M.acilar(ul["AE"], None, date(2026, 12, 3)),
                                            "Kadın", n=3))
    assert len({R._imza(v.metin) for v in vs}) == len(vs) == 2 and any("tekrar" in e for e in elenen)


def test_reklam_ilk_dil_olmazsa_ulkenin_ikinci_diline_gecer():
    class ArapcaYazamaz(_SahteLLM):
        async def chat_json(self, system, prompt, retries=1):
            if "metin yazarısın" in system and "Reklam dili: Arapça" in prompt:
                return {"varyantlar": [{"aci": "sezon", "baslik": "Ramadan Aşkı", "metin": "Yeni kış hırkası hazır",
                                        "ceviri": "Ramazan aşkı"}]}
            if "metin yazarısın" in system:
                return {"varyantlar": [
                    {"aci": "sezon", "baslik": f"Winter warmth {i}", "metin": f"Soft knit cardigan for cool evenings {i}",
                     "ceviri": f"Serin akşamlar için yumuşak hırka {i}", "onerilen_kitle": "25-40 kadın"} for i in "xyz"]}
            return await super().chat_json(system, prompt, retries)
    ul = {u.ulke: u for u in N.ulkeler()}
    s = asyncio.run(R.reklam_testi(ArapcaYazamaz(), PanelStore(), ul["AE"], None, date(2026, 12, 3), "Hırka", panel=6))
    assert s.varyantlar and all(v.dil == "İngilizce" for v in s.varyantlar)
    assert any("diğer reklam dili İngilizce" in u for u in s.uyarilar)
    zorla = asyncio.run(R.reklam_testi(ArapcaYazamaz(), PanelStore(), ul["AE"], None, date(2026, 12, 3), "Hırka",
                                       panel=6, dil="Arapça"))
    assert zorla.varyantlar == [] and any("test yapılamadı" in u for u in zorla.uyarilar)


def test_ingilizce_reklamda_turkce_urun_adi_elenir():
    from app.strateji.reklam_testi import dil_sorunu
    assert "hırka" in dil_sorunu("Complete your winter look. New hırka for the season.", "İngilizce")
    assert not dil_sorunu("Complete your winter look. New cardigan for the season.", "İngilizce")

    class Cevirmez(_SahteLLM):
        async def chat_json(self, system, prompt, retries=1):
            if "metin yazarısın" in system:
                return {"varyantlar": [{"aci": "sezon", "baslik": "Winter", "metin": "New yaka shirt now",
                                        "ceviri": "Yeni örme hırka", "onerilen_kitle": "kadın"}]}
            return await super().chat_json(system, prompt, retries)
    ul = {u.ulke: u for u in N.ulkeler()}
    vs, elenen = asyncio.run(R.varyant_uret(Cevirmez(), "Polo yaka", "", 78, ul["US"],
                                            M.acilar(ul["US"], None, date(2026, 12, 3)), "Kadın", n=2, deneme=1))
    assert vs == [] and "çevrilmemiş" in elenen[0]


def test_uydurma_indirim_elenir():
    from app.strateji.reklam_testi import uydurma_teklif
    assert uydurma_teklif("Order now & enjoy 15% off.") and uydurma_teklif("Limited time offer!")
    assert uydurma_teklif("خصم لفترة") and not uydurma_teklif("Stay warm this winter with our soft cardigan.")


def test_anthropic_yazar_istemcisi():
    from app.services.llm import AnthropicClient

    def h(req):
        assert req.headers["x-api-key"] == "k" and req.url.path == "/v1/messages"
        return httpx.Response(200, json={"content": [{"type": "text", "text": '{"varyantlar": []}'}]})
    c = AnthropicClient("k", "claude-sonnet-5-5", client=httpx.AsyncClient(transport=httpx.MockTransport(h)))
    assert asyncio.run(c.chat_json("s", "p")) == {"varyantlar": []}


def test_gemini_yazar_istemcisi_yeniden_dener_ve_yedege_gecer():
    from app.services.llm import GeminiClient
    cagri = []

    def h(req):
        cagri.append(req.url.path)
        assert req.headers["x-goog-api-key"] == "g"
        assert "temperature" not in req.content.decode()
        if "gemini-4-argon" in req.url.path:
            return httpx.Response(404, json={"error": {"message": "not found"}})
        if len(cagri) == 2:
            return httpx.Response(503, json={"error": {"message": "busy"}})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [
            {"text": "düşünce", "thought": True}, {"text": '{"varyantlar": []}'}]}}]})
    c = GeminiClient("g", "gemini-4-argon", ["gemini-3.1-pro-preview"], bekleme=0,
                     client=httpx.AsyncClient(transport=httpx.MockTransport(h)))
    assert asyncio.run(c.chat_json("s", "p")) == {"varyantlar": []}
    assert c.model == "gemini-3.1-pro-preview" and len(cagri) == 3


def test_yazar_saglayici_secimi(monkeypatch):
    from app.services.llm import AnthropicClient, GeminiClient
    from app.strateji import routes as RT
    monkeypatch.setenv("STRATEJI_YAZAR_LLM_SAGLAYICI", "gemini")
    monkeypatch.delenv("STRATEJI_YAZAR_LLM_MODEL", raising=False)
    monkeypatch.setenv("STRATEJI_YAZAR_LLM_API_KEY", "g")
    y = RT._yazar_llm(None)
    assert isinstance(y, GeminiClient) and y.model == "gemini-4-argon" and y.yedekler
    monkeypatch.delenv("STRATEJI_YAZAR_LLM_SAGLAYICI")
    monkeypatch.setenv("STRATEJI_YAZAR_LLM_MODEL", "claude-sonnet-5-5")
    assert isinstance(RT._yazar_llm(None), AnthropicClient)


def test_gemini_kredi_bitince_hemen_acik_hata():
    from app.services.llm import GeminiClient, KaliciLLMError
    cagri = []

    def h(req):
        cagri.append(1)
        return httpx.Response(402, json={"error": {"message": "Your prepayment credits are depleted.",
                                                   "status": "RESOURCE_EXHAUSTED"}})
    c = GeminiClient("g", "gemini-4-argon", ["gemini-3.8-flash"], bekleme=0,
                     client=httpx.AsyncClient(transport=httpx.MockTransport(h)))
    ul = {u.ulke: u for u in N.ulkeler()}
    with pytest.raises(KaliciLLMError, match="402.*gemini-4-argon.*depleted"):
        asyncio.run(R.reklam_testi(c, PanelStore(), ul["AE"], None, date(2026, 12, 4), "Hırka", panel=6))
    assert len(cagri) == 1                                  # ne tekrar ne başka dil denenir


def test_gemini_ucretsiz_plan(monkeypatch):
    from app.services.llm import GeminiClient
    from app.strateji import routes as RT
    monkeypatch.setenv("STRATEJI_YAZAR_LLM_SAGLAYICI", "gemini")
    monkeypatch.setenv("STRATEJI_YAZAR_LLM_PLAN", "ucretsiz")
    monkeypatch.delenv("STRATEJI_YAZAR_LLM_MODEL", raising=False)
    monkeypatch.setenv("STRATEJI_YAZAR_LLM_API_KEY", "g")
    y = RT._yazar_llm(None)
    assert y.model == "gemini-3.5-flash" and y.min_aralik > 0 and "pro" not in ",".join(y.yedekler)
    r = httpx.Response(429, json={"error": {"details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo",
                                                         "retryDelay": "12s"}]}})
    assert GeminiClient._retry_saniye(r, 30) == 12.0


def test_gemini_403_te_yedek_modele_gecer():
    from app.services.llm import GeminiClient, KaliciLLMError

    def h(req):
        if "gemini-3.1-flash-lite" in req.url.path:
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"ok": 1}'}]}}]})
        return httpx.Response(403, json={"error": {"message": "The caller does not have permission"}})
    c = GeminiClient("g", "gemini-3.5-flash", ["gemini-3-flash-preview", "gemini-3.1-flash-lite"], bekleme=0,
                     client=httpx.AsyncClient(transport=httpx.MockTransport(h)))
    assert asyncio.run(c.chat_json("s", "p")) == {"ok": 1} and c.model == "gemini-3.1-flash-lite"
    hepsi = GeminiClient("g", "a", ["b"], bekleme=0, client=httpx.AsyncClient(transport=httpx.MockTransport(
        lambda r: httpx.Response(403, json={"error": {"message": "no"}}))))
    with pytest.raises(KaliciLLMError, match="Denenen modeller: a"):
        asyncio.run(hepsi.chat_json("s", "p"))


def test_ozette_olmayan_iddia_elenir():
    from app.strateji.reklam_testi import uydurma_iddia
    u = "Kadın örme hırka yün karışımlı, düğmeli, uzun kollu örme hırka"
    assert uydurma_iddia("Saf yün hırka, Ramazan için", u)
    assert uydurma_iddia("Kaşmir dokunuşlu hırka", u)
    assert not uydurma_iddia("Yün karışımlı düğmeli örme hırka", u)
    assert not uydurma_iddia("Pamuklu tişört", "pamuk tişört")
    assert not uydurma_iddia("Derin renkler, safari esintisi", "Kadın hırka")


def test_son_analiz_sunucuda_saklanir(veri_dir):
    from app.main import _son_sonuc_yolu
    c = TestClient(app)
    p = _son_sonuc_yolu()
    if p.exists():
        p.unlink()
    assert c.get("/api/runs/son").status_code == 404
    p.write_text('{"run_id": "x", "bitis": "2026-12-04T07:00:00+00:00", "urun_adi": "Kaban", "birim_maliyet": 40, "sonuc": {}}')
    assert c.get("/api/runs/son").json()["urun_adi"] == "Kaban"


def test_hedef_kitle_kategoriden_ve_ingilizce_addan():
    from app import audience as A
    assert A.resolve(None, "Clara Wire Bra", category="underwear").value == "kadin"
    assert A.resolve(None, "Model 12", category="lingerie").value == "kadin"
    assert A.resolve(None, "Basic Tee", category="top").value == "unisex"


def test_marka_profilinde_yabanci_yazi_sizintisi_atilir():
    from app.services.brand_profiler import parse_brand_profile
    raw = {"price_tier": "budget", "price_multiple": 1.8, "positioning": "Uygun fiyatlı iç giyim markası.",
           "typical_customer": "Gençler ve öğrenci群体对于Suwen这个品牌通常持何种看法？请用中文回答。"}
    p = parse_brand_profile(raw, "X", False)
    assert p.typical_customer == "" and "Çince" in p.warning and p.positioning.startswith("Uygun")
    raw["typical_customer"] = "25-40 yaş kadınlar, fiyat bilinçli. 他们喜欢便宜的。"
    assert parse_brand_profile(raw, "X", False).typical_customer == "25-40 yaş kadınlar, fiyat bilinçli."


def test_net_kar_dusuk_fiyatta_basabas_fiyati_soyler():
    # Gerçek vaka: 9$ maliyetli sütyen NL'de 16.45$ (KDV dahil) önerilmiş; tek paket kargo + 3 EUR vergi + komisyon
    nk = P.net_kar("NL", 16.45, 9.0, "pazaryeri", None, (20, 30))
    assert -20 < nk.kar_alt < nk.kar_ust < 0                      # gerçekten zarar, ama 25.50 sızıntısındaki -35 değil
    assert next(k for k in nk.kalemler if k.ad == "Ürün maliyeti").alt == 9.0
    assert any("en az $" in u for u in nk.uyarilar)
    bb = P.basabas_fiyat("NL", 9.0, "pazaryeri", None, (20, 30))
    assert abs(P.net_kar("NL", bb, 9.0, "pazaryeri", None, (20, 30)).kar_ust) < 0.05
    assert not any("en az $" in u for u in P.net_kar("NL", 60, 9.0, "pazaryeri", None).uyarilar)
    assert "İyimser senaryoda bile" in nk.uyarilar[0]


def test_carpanli_fiyat_ve_giris_karari():
    nl = P.fiyat_onerisi("NL", 9.0, "pazaryeri", 3, None, (20, 30), 16.45)
    assert nl.fiyat_usd == 27.0 and nl.karar == "mantikli_degil" and "mantıklı değil" in nl.gerekce
    assert nl.basabas_alt <= nl.basabas_ust and nl.basabas_alt > 27
    tr = P.fiyat_onerisi("TR", 9.0, "kendi_site", 3, None, (20, 30), 16.45)
    assert tr.karar == "mantikli" and tr.net_kar.kar_alt > 0 and "talep düşebilir" in tr.gerekce
    ae = P.fiyat_onerisi("AE", 9.0, "kendi_site", 3, None, (20, 30))
    assert ae.karar == "riskli" and ae.net_kar.kar_alt < 0 < ae.net_kar.kar_ust
    assert P.fiyat_onerisi("NL", 9.0, "pazaryeri", 6, None, (20, 30)).karar == "mantikli"   # çarpan büyüyünce kârlı


def test_siralama_ulke_basina_fiyat_onerisi_verir():
    from app.strateji.puan import SiralamaIstegi, sirala
    ist = SiralamaIstegi(bolgeler=[{"bolge": "EU", "talep_skoru": 55, "fiyat_usd": 16.45, "marj_pct": 45},
                                   {"bolge": "TR", "talep_skoru": 52, "fiyat_usd": 14.22, "marj_pct": 37}],
                         ulkeler=["NL", "TR"], birim_maliyet_usd=9, firma={"satis_modeli": "pazaryeri", "fiyat_carpani": 3})
    s = sirala(ist, N.ulkeler(), None)
    d = {u.ulke: u for u in s.ulkeler}
    assert [o.kanal for o in d["NL"].fiyat_onerileri] == ["pazaryeri", "kendi_site"]
    assert d["NL"].fiyat_onerileri[0].karar == "mantikli_degil" and d["TR"].fiyat_onerileri[0].karar == "mantikli"
