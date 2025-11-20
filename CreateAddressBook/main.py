from math import radians, sin, cos, asin, sqrt
from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from pydantic.config import ConfigDict
from sqlalchemy import Column, Float, Integer, String, create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

DATABASE_URL = "sqlite:///./addresses.db"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# --------------------- DB MODEL --------------------- #
class Address(Base):
    __tablename__ = "addresses"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    street = Column(String(255), nullable=True)
    city = Column(String(255), nullable=True)
    state = Column(String(255), nullable=True)
    country = Column(String(255), nullable=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)


# --------------------- SCHEMAS ---------------------- #
class AddressBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    street: Optional[str] = Field(None, max_length=255)
    city: Optional[str] = Field(None, max_length=255)
    state: Optional[str] = Field(None, max_length=255)
    country: Optional[str] = Field(None, max_length=255)
    latitude: float
    longitude: float

    # Pydantic v2 validators
    @field_validator("latitude")
    @classmethod
    def validate_latitude(cls, v: float):
        if not -90 <= v <= 90:
            raise ValueError("latitude must be between -90 and 90")
        return v

    @field_validator("longitude")
    @classmethod
    def validate_longitude(cls, v: float):
        if not -180 <= v <= 180:
            raise ValueError("longitude must be between -180 and 180")
        return v


class AddressCreate(AddressBase):
    pass


class AddressRead(AddressBase):
    id: int

    model_config = ConfigDict(from_attributes=True)


# ------------------ DB DEPENDENCY ------------------- #
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ------------------ UTIL FUNCTIONS ------------------ #
def haversine_distance_km(lat1, lon1, lat2, lon2):
    rlat1, rlon1, rlat2, rlon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = rlat2 - rlat1
    dlon = rlon2 - rlon1
    a = sin(dlat / 2) ** 2 + cos(rlat1) * cos(rlat2) * sin(dlon / 2) ** 2
    c = 2 * asin(sqrt(a))
    R = 6371
    return R * c


# --------------------- FASTAPI APP ------------------ #
app = FastAPI(title="Address Book API")


@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)


# --------------------- ENDPOINTS -------------------- #
@app.post("/addresses", response_model=AddressRead, status_code=201)
def create_address(address: AddressCreate, db: Session = Depends(get_db)):
    db_address = Address(**address.dict())
    db.add(db_address)
    db.commit()
    db.refresh(db_address)
    return db_address


@app.get("/addresses/{address_id}", response_model=AddressRead)
def get_address(address_id: int, db: Session = Depends(get_db)):
    db_address = db.query(Address).filter(Address.id == address_id).first()
    if not db_address:
        raise HTTPException(status_code=404, detail="Address not found")
    return db_address


@app.get("/addresses", response_model=List[AddressRead])
def list_addresses(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    return db.query(Address).offset(skip).limit(limit).all()


@app.put("/addresses/{address_id}", response_model=AddressRead)
def update_address(
    address_id: int, address: AddressCreate, db: Session = Depends(get_db)
):
    db_address = db.query(Address).filter(Address.id == address_id).first()
    if not db_address:
        raise HTTPException(status_code=404, detail="Address not found")

    for field, value in address.dict().items():
        setattr(db_address, field, value)

    db.commit()
    db.refresh(db_address)
    return db_address


@app.delete("/addresses/{address_id}", status_code=204)
def delete_address(address_id: int, db: Session = Depends(get_db)):
    db_address = db.query(Address).filter(Address.id == address_id).first()
    if not db_address:
        raise HTTPException(status_code=404, detail="Address not found")

    db.delete(db_address)
    db.commit()
    return None


@app.get("/addresses/nearby", response_model=List[AddressRead])
def get_nearby_addresses(
    lat: float,
    lon: float,
    radius_km: float = Query(..., gt=0),
    db: Session = Depends(get_db),
):
    all_addresses = db.query(Address).all()
    matches = []

    for addr in all_addresses:
        d = haversine_distance_km(lat, lon, addr.latitude, addr.longitude)
        if d <= radius_km:
            matches.append(addr)

    return matches