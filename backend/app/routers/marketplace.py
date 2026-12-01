"""Equipment rentals & sales, buyer leads, and soil health card endpoints."""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import BuyerLead, EquipmentListing, SoilCard, get_db

router = APIRouter(prefix="/marketplace", tags=["Marketplace & Soil"])


class EquipmentIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    type: str = Field(..., min_length=2, max_length=80)
    listing_type: str = Field(default="Rent", max_length=20)
    provider_type: str = Field(default="Individual Farmer", max_length=60)
    location: str = Field(..., min_length=2, max_length=200)
    rate: float = Field(..., gt=0)
    unit: str = Field(..., min_length=1, max_length=40)
    operator_included: bool = True
    owner: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=5, max_length=40)


class BuyerLeadIn(BaseModel):
    buyer: str = Field(..., min_length=2, max_length=200)
    buyer_type: str = Field(..., min_length=2, max_length=80)
    crop: str = Field(..., min_length=2, max_length=150)
    quantity: str = Field(..., min_length=1, max_length=80)
    price_offer: str = Field(..., min_length=1, max_length=80)
    location: str = Field(..., min_length=2, max_length=200)
    contact: str = Field(..., min_length=5, max_length=40)


class SoilCardIn(BaseModel):
    field_name: str = Field(..., min_length=1, max_length=200)
    ph: float = Field(..., ge=0, le=14)
    nitrogen: float = Field(..., ge=0)
    phosphorus: float = Field(..., ge=0)
    potassium: float = Field(..., ge=0)
    organic_carbon: float = Field(..., ge=0)
    lat: float
    lng: float


@router.get("/equipment")
def list_equipment(
    type: str | None = Query(default=None),
    listing_type: str | None = Query(default=None),
    provider_type: str | None = Query(default=None),
    location: str | None = Query(default=None),
    search: str | None = Query(default=None),
    max_rate: float | None = Query(default=None, gt=0),
    operator_included: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    query = db.query(EquipmentListing)
    if type:
        query = query.filter(EquipmentListing.type.ilike(f"%{type.strip()}%"))
    if listing_type:
        query = query.filter(EquipmentListing.listing_type.ilike(listing_type.strip()))
    if provider_type:
        query = query.filter(EquipmentListing.provider_type.ilike(f"%{provider_type.strip()}%"))
    if location:
        query = query.filter(EquipmentListing.location.ilike(f"%{location.strip()}%"))
    if max_rate is not None:
        query = query.filter(EquipmentListing.rate <= max_rate)
    if operator_included is not None:
        query = query.filter(EquipmentListing.operator_included == operator_included)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                EquipmentListing.name.ilike(term),
                EquipmentListing.type.ilike(term),
                EquipmentListing.location.ilike(term),
                EquipmentListing.owner.ilike(term),
            )
        )

    rows = (
        query.order_by(EquipmentListing.created_at.desc(), EquipmentListing.id.desc())
        .limit(limit)
        .all()
    )
    return {
        "data": [
            {
                "id": r.id,
                "name": r.name,
                "type": r.type,
                "listing_type": r.listing_type,
                "provider_type": r.provider_type,
                "location": r.location,
                "rate": int(r.rate) if r.rate.is_integer() else r.rate,
                "unit": r.unit,
                "operator_included": r.operator_included,
                "owner": r.owner,
                "phone": r.phone,
            }
            for r in rows
        ]
    }


@router.post("/equipment", status_code=201)
def create_equipment(payload: EquipmentIn, db: Session = Depends(get_db)):
    item = EquipmentListing(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"status": "ok", "id": item.id}


@router.get("/buyer-leads")
def list_buyer_leads(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(BuyerLead)
        .order_by(BuyerLead.created_at.desc(), BuyerLead.id.desc())
        .limit(limit)
        .all()
    )
    return {
        "data": [
            {
                "id": r.id,
                "buyer": r.buyer,
                "buyer_type": r.buyer_type,
                "crop": r.crop,
                "quantity": r.quantity,
                "price_offer": r.price_offer,
                "location": r.location,
                "contact": r.contact,
            }
            for r in rows
        ]
    }


@router.post("/buyer-leads", status_code=201)
def create_buyer_lead(payload: BuyerLeadIn, db: Session = Depends(get_db)):
    lead = BuyerLead(**payload.model_dump())
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return {"status": "ok", "id": lead.id}


@router.get("/soil-cards")
def list_soil_cards(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(SoilCard)
        .order_by(SoilCard.created_at.desc(), SoilCard.id.desc())
        .limit(limit)
        .all()
    )
    return {
        "data": [
            {
                "id": r.id,
                "field_name": r.field_name,
                "ph": r.ph,
                "nitrogen": r.nitrogen,
                "phosphorus": r.phosphorus,
                "potassium": r.potassium,
                "organic_carbon": r.organic_carbon,
                "lat": r.lat,
                "lng": r.lng,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/soil-cards", status_code=201)
def create_soil_card(payload: SoilCardIn, db: Session = Depends(get_db)):
    card = SoilCard(**payload.model_dump())
    db.add(card)
    db.commit()
    db.refresh(card)
    return {"status": "ok", "id": card.id}
