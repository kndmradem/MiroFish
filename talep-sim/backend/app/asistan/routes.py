"""Asistan uç noktaları (/api/asistan/...). Salt okunur: hiçbir kaydı değiştirmez, koşu başlatmaz."""
from dataclasses import asdict

from fastapi import APIRouter

from ..config import settings
from .servis import Asistan, SoruIstegi

router = APIRouter(prefix="/api/asistan", tags=["asistan"])


def _koleksiyon(cid: str) -> dict:
    from fastapi import HTTPException

    from ..collection.routes import _result, get_store
    try:
        return _result(cid, get_store(), None).model_dump(mode="json")
    except HTTPException as e:
        raise KeyError(cid) from e


asistan = Asistan(settings, koleksiyon_okuyucu=_koleksiyon)


@router.get("/durum")
async def durum() -> dict:
    return asistan.durum()


@router.post("/sor")
async def sor(ist: SoruIstegi) -> dict:
    return asdict(await asistan.sor(ist))
