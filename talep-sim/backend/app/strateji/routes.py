"""Pazara giriş stratejisi API'si (S1: piyasa nabzı + ülke sıralaması)."""
from typing import List

from fastapi import APIRouter, HTTPException

from . import nabiz as N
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
