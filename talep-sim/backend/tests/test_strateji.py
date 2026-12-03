"""Pazara giriş S1: kaynak ayrıştırıcıları, piyasa nabzı, eskime, tetikleyiciler, ülke puanı ve API.

Örnek yanıtlar 3 Aralık 2026'da canlı TCMB ve Eurostat yanıtlarından kısaltıldı (tests/fixtures/strateji).
"""
import json
from datetime import date, datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.strateji import kaynaklar as K
from app.strateji import nabiz as N
from app.strateji.puan import BolgeSonucu, SiralamaIstegi, sirala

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
