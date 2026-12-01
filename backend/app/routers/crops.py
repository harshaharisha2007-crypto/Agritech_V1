"""Crops directory endpoint."""

from fastapi import APIRouter
from app.data.crops import INDIAN_CROPS

router = APIRouter(tags=["Crops"])


@router.get("/crops")
def list_crops():
    return {"data": INDIAN_CROPS}
