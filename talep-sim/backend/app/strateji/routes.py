"""Pazara giriş stratejisi API'si (S1: piyasa nabzı + ülke sıralaması)."""
import asyncio
import os
from datetime import date
from typing import List, Optional

from ..services.llm import KaliciLLMError
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import mesaj as M
from . import nabiz as N
from . import ortak as O
from . import reklam_testi as R
from .puan import SiralamaIstegi, SiralamaSonucu, sirala

router = APIRouter(prefix="/api/strateji", tags=["strateji"])


@router.get("/ulkeler", response_model=List[N.Ulke])
async def ulke_listesi() -> List[N.Ulke]:
    return N.ulkeler()


@router.get("/nabiz", response_model=N.Nabiz)
async def nabiz_son() -> N.Nabiz:
    """Son piyasa nabzı (eskime durumu bugüne göre hesaplanır). Hiç yoksa ilk kez tazelenir."""
    n = N.son()
    if n is None:
        n = await N.tazele()
    return N.eskime_uygula(n)


@router.post("/nabiz/tazele", response_model=N.Nabiz)
async def nabiz_tazele() -> N.Nabiz:
    """Kaynakları şimdi okur ve yeni bir anlık görüntü yazar. Ulaşılamayan kaynak hata listesinde görünür."""
    return N.eskime_uygula(await N.tazele())


@router.post("/siralama", response_model=SiralamaSonucu)
async def ulke_siralamasi(ist: SiralamaIstegi) -> SiralamaSonucu:
    """Ülke sıralaması. `nabiz_id` verilirse o (kayıtlı stratejinin) görüntüsüyle hesaplanır ve o günden bu yana
    güncel görüntüde değişenler `degisiklikler`e yazılır; eşik aşıldıysa `guncellenmeli` true olur."""
    if not ist.bolgeler:
        raise HTTPException(status_code=422, detail="Analiz sonucu (bölge talep/marj) gerekli")
    guncel = N.son()
    kullanilan = N.oku(ist.nabiz_id) if ist.nabiz_id else guncel
    if ist.nabiz_id and kullanilan is None:
        raise HTTPException(status_code=404, detail="Bu piyasa nabzı görüntüsü bulunamadı")
    kullanilan = N.eskime_uygula(kullanilan) if kullanilan else None
    sonuc = sirala(ist, N.ulkeler(), kullanilan)
    # Strateji eski bir görüntüyle hesaplandıysa: o günden bu yana neler değişti?
    if kullanilan and guncel and kullanilan.id != guncel.id:
        ad = {u.ulke: u.ad for u in N.ulkeler()}
        secili = {u.ulke for u in sonuc.ulkeler}
        d = [x for x in N.degisiklikler(kullanilan, guncel, ad) if x.ulke in secili]
        sonuc.degisiklikler = [x.model_dump() for x in d]
        sonuc.guncellenmeli = any(x.tetik for x in d)
    return sonuc


class MesajIstegi(BaseModel):
    ulkeler: List[str] = Field(..., min_length=1, max_length=16)
    urun_ozeti: str = ""
    nabiz_id: Optional[str] = None
    bugun: Optional[date] = None


def _nabiz(nabiz_id: Optional[str]):
    n = N.oku(nabiz_id) if nabiz_id else N.son()
    return N.eskime_uygula(n) if n else None


@router.post("/mesaj", response_model=List[M.MesajPlani])
async def mesaj(ist: MesajIstegi) -> List[M.MesajPlani]:
    """Ülke başına mesaj açıları: bugünkü piyasa verisinden ve perakende takviminden [K], gerekçe ve kaynakla."""
    n = _nabiz(ist.nabiz_id)
    ul = {u.ulke: u for u in N.ulkeler()}
    return [M.mesaj_plani(ul[k], n, ist.bugun or date.today(), ist.urun_ozeti) for k in ist.ulkeler if k in ul]


class ReklamTestiIstegi(BaseModel):
    ulke: str
    urun_adi: str = Field(..., min_length=1)
    urun_ozeti: str = ""
    fiyat_usd: Optional[float] = Field(None, gt=0)
    hedef_kitle: Optional[dict] = None
    nabiz_id: Optional[str] = None
    varyant_sayisi: int = Field(4, ge=2, le=6)
    panel: Optional[int] = Field(None, ge=4, le=30)
    bugun: Optional[date] = None
    dil: Optional[str] = None   # boşsa ülkenin dilleri sırayla denenir


def _test_llm():
    """Panel ajanları ve metin yazarı için LLM (PANEL_LLM_* boşsa LLM_*). Yoksa None."""
    from ..config import settings
    from ..services.llm import LLMClient
    base = settings.panel_llm_base_url or settings.llm_base_url
    if not (settings.llm_enabled or settings.panel_llm_base_url or settings.sim_engine == "panel"):
        return None, settings
    return LLMClient(settings.llm_api_key or "local", base, settings.panel_llm_model or settings.llm_model), settings


def _yazar_llm(cfg):
    """Reklam metni için ayrı (daha güçlü) model, isteğe bağlı; ajanlar yerel modelde kalır.
    STRATEJI_YAZAR_LLM_SAGLAYICI: gemini | claude | openai (boşsa model adından: gemini-*, claude-*, diğerleri openai).
    Anahtar: STRATEJI_YAZAR_LLM_API_KEY (ya da GEMINI_API_KEY / ANTHROPIC_API_KEY)."""
    model = os.environ.get("STRATEJI_YAZAR_LLM_MODEL", "").strip()
    saglayici = os.environ.get("STRATEJI_YAZAR_LLM_SAGLAYICI", "").strip().lower()
    if not model and saglayici == "gemini":
        ucretsiz = os.environ.get("STRATEJI_YAZAR_LLM_PLAN", "").strip().lower() in ("ucretsiz", "ücretsiz", "free")
        model = GEMINI_UCRETSIZ if ucretsiz else VARSAYILAN_GEMINI
    if not model:
        return None
    if not saglayici:
        saglayici = "gemini" if model.startswith("gemini") else "claude" if model.startswith("claude") else "openai"
    from ..services.llm import AnthropicClient, GeminiClient, LLMClient
    anahtar = os.environ.get("STRATEJI_YAZAR_LLM_API_KEY", "").strip()
    if saglayici in ("gemini", "claude"):
        anahtar = anahtar or os.environ.get("GEMINI_API_KEY" if saglayici == "gemini" else "ANTHROPIC_API_KEY", "")
        if not anahtar:
            raise HTTPException(status_code=503, detail=f"{saglayici} yazar modeli için API anahtarı yok "
                                                        "(STRATEJI_YAZAR_LLM_API_KEY)")
        if saglayici == "claude":
            return AnthropicClient(anahtar, model)
        ucretsiz = os.environ.get("STRATEJI_YAZAR_LLM_PLAN", "").strip().lower() in ("ucretsiz", "ücretsiz", "free")
        varsayilan_yedek = GEMINI_UCRETSIZ_YEDEK if ucretsiz else GEMINI_YEDEK
        yedek = [m.strip() for m in os.environ.get("STRATEJI_YAZAR_LLM_YEDEK", varsayilan_yedek).split(",")]
        # Ücretsiz katman: istekler arası en az 7 sn (dakikada ~8 istek), 429'da daha uzun bekleme
        return GeminiClient(anahtar, model, yedek, min_aralik=7.0 if ucretsiz else 0.0, deneme=5 if ucretsiz else 4)
    return LLMClient(anahtar or cfg.llm_api_key or "local",
                     os.environ.get("STRATEJI_YAZAR_LLM_BASE_URL") or cfg.llm_base_url, model)


# Google'ın model sayfası (ai.google.dev/gemini-api/docs/models, Ekim 2026): gemini-4-argon en güçlü model, yalnızca
# ücretli planda. Hesapta yoksa sırayla yedeklere geçilir.
VARSAYILAN_GEMINI = "gemini-4-argon"
GEMINI_YEDEK = "gemini-3.1-pro-preview,gemini-3.8-flash"
# Ücretsiz katman (STRATEJI_YAZAR_LLM_PLAN=ucretsiz): fiyat sayfasında "Free of charge" olan modeller; Pro modeller
# ücretsiz katmanda yok.
GEMINI_UCRETSIZ = "gemini-3.5-flash"
GEMINI_UCRETSIZ_YEDEK = "gemini-3.6-flash,gemini-3-flash-preview,gemini-3.1-flash-lite,gemini-2.5-flash"


@router.post("/reklam-testi", response_model=R.ReklamTestiSonucu)
async def reklam_testi(ist: ReklamTestiIstegi) -> R.ReklamTestiSonucu:
    """Reklam varyantlarını yazar [L], ülke panelindeki ajanlara gösterip puanlatır [S], en iyi reklamı ve kitleyi
    seçer. Yerel modelde ülke başına birkaç dakika sürebilir."""
    ul = {u.ulke: u for u in N.ulkeler()}
    if ist.ulke not in ul:
        raise HTTPException(status_code=404, detail="Bilinmeyen ülke")
    llm, cfg = _test_llm()
    if llm is None:
        raise HTTPException(status_code=503, detail="Reklam testi için LLM ayarlı değil (LLM_BASE_URL / LLM_MODEL_NAME)")
    from ..main import panel_store
    yazar = None
    yazar = _yazar_llm(cfg)
    try:
        return await R.reklam_testi(llm, panel_store(cfg), ul[ist.ulke], _nabiz(ist.nabiz_id), ist.bugun or date.today(),
                                    ist.urun_adi, ist.urun_ozeti, ist.fiyat_usd, ist.hedef_kitle, ist.varyant_sayisi,
                                    ist.panel or min(cfg.panel_size, 12), cfg.panel_concurrency, yazar,
                                    ist.dil)
    except KaliciLLMError as e:
        raise HTTPException(status_code=502, detail=f"Reklam metni yazılamadı. {e}") from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Reklam testi yapılamadı: {str(e)[:300]}") from e


@router.get("/ortaklar", response_model=O.OrtakSonucu)
async def ortaklar(ulkeler: str, model: str = "pazaryeri") -> O.OrtakSonucu:
    """Kaynaklı iş birliği adayları (pazaryeri, fuar, toptan platformu, destek). Liste veri dosyasından gelir."""
    return O.ortaklar([k for k in ulkeler.split(",") if k], model)


@router.post("/ortaklar/link-kontrol", response_model=O.OrtakSonucu)
async def ortak_link_kontrol(ulkeler: str, model: str = "pazaryeri") -> O.OrtakSonucu:
    """Listelenen bağlantıları şimdi açmayı dener; açılmayanlar 'link bozuk' olarak işaretlenir."""
    return await O.link_kontrol(O.ortaklar([k for k in ulkeler.split(",") if k], model))
