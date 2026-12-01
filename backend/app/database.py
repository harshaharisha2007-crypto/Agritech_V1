"""SQLAlchemy database models and session lifecycle (zero fabricated seed data)."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Generator

from sqlalchemy import Boolean, DateTime, Float, Integer, String, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.config import get_settings


settings = get_settings()
db_url = settings.normalized_database_url

if db_url.startswith("sqlite:///"):
    sqlite_path = Path(db_url.replace("sqlite:///", "", 1))
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
else:
    engine = create_engine(db_url, pool_pre_ping=True)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


class EquipmentListing(Base):
    __tablename__ = "equipment_listings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    type: Mapped[str] = mapped_column(String(80), nullable=False)
    listing_type: Mapped[str] = mapped_column(String(20), default="Rent", nullable=False)
    provider_type: Mapped[str] = mapped_column(String(60), default="Individual Farmer", nullable=False)
    location: Mapped[str] = mapped_column(String(200), nullable=False)
    rate: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(40), nullable=False)
    operator_included: Mapped[bool] = mapped_column(Boolean, default=True)
    owner: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class BuyerLead(Base):
    __tablename__ = "buyer_leads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    buyer: Mapped[str] = mapped_column(String(200), nullable=False)
    buyer_type: Mapped[str] = mapped_column(String(80), nullable=False)
    crop: Mapped[str] = mapped_column(String(150), nullable=False)
    quantity: Mapped[str] = mapped_column(String(80), nullable=False)
    price_offer: Mapped[str] = mapped_column(String(80), nullable=False)
    location: Mapped[str] = mapped_column(String(200), nullable=False)
    contact: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class SoilCard(Base):
    __tablename__ = "soil_cards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    field_name: Mapped[str] = mapped_column(String(200), nullable=False)
    ph: Mapped[float] = mapped_column(Float, nullable=False)
    nitrogen: Mapped[float] = mapped_column(Float, nullable=False)
    phosphorus: Mapped[float] = mapped_column(Float, nullable=False)
    potassium: Mapped[float] = mapped_column(Float, nullable=False)
    organic_carbon: Mapped[float] = mapped_column(Float, nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class ScanHistory(Base):
    __tablename__ = "scan_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    diagnosis: Mapped[str] = mapped_column(String(200), nullable=False)
    confidence: Mapped[str] = mapped_column(String(40), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create tables and apply lightweight column additions without seeding fake data."""
    Base.metadata.create_all(bind=engine)
    # Add new columns if upgrading an existing SQLite/Postgres database
    with engine.begin() as conn:
        for col_sql in (
            "ALTER TABLE equipment_listings ADD COLUMN listing_type VARCHAR(20) NOT NULL DEFAULT 'Rent'",
            "ALTER TABLE equipment_listings ADD COLUMN provider_type VARCHAR(60) NOT NULL DEFAULT 'Individual Farmer'",
        ):
            try:
                conn.execute(text(col_sql))
            except Exception:
                pass
