from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field

# --- Crime Category Schemas ---
class CrimeCategoryBase(BaseModel):
    category_name: str = Field(..., example="Armed Robbery")
    description: Optional[str] = None

class CrimeCategoryCreate(CrimeCategoryBase):
    pass

class CrimeCategoryResponse(CrimeCategoryBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


# --- Criminal Image Schemas ---
class CriminalImageBase(BaseModel):
    image_type: str = Field(default="additional", example="front") # 'front', 'left_profile', 'right_profile', 'additional'

class CriminalImageCreate(CriminalImageBase):
    criminal_id: int
    image_path: str

class CriminalImageResponse(CriminalImageBase):
    id: int
    criminal_id: int
    image_path: str
    uploaded_at: datetime

    class Config:
        from_attributes = True


# --- Criminal Schemas ---
class CriminalBase(BaseModel):
    first_name: str = Field(..., min_length=1, example="John")
    last_name: str = Field(..., min_length=1, example="Doe")
    alias: Optional[str] = Field(None, example="The Ghost")
    gender: str = Field(default="Male", example="Male")
    dob: Optional[str] = Field(None, example="1988-05-14")
    age: Optional[int] = Field(None, ge=0, le=120)
    nationality: str = Field(default="United States", example="United States")
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = Field(None, example="New York")
    state: Optional[str] = None
    country: Optional[str] = Field(default="United States")
    
    # Physical Traits
    height: Optional[str] = Field(None, example="6 ft 1 in")
    weight: Optional[str] = Field(None, example="190 lbs")
    eye_color: Optional[str] = Field(None, example="Brown")
    hair_color: Optional[str] = Field(None, example="Black")
    facial_marks: Optional[str] = Field(None, example="Scar on left cheek")
    tattoo: Optional[str] = Field(None, example="Dragon tattoo on right forearm")

    # Crime & Legal Details
    danger_level: str = Field(default="Low", example="High") # 'Low', 'Medium', 'High', 'Extreme'
    crime_category_id: Optional[int] = None
    crime_description: Optional[str] = None
    arrest_status: str = Field(default="WANTED", example="WANTED") # 'WANTED', 'ARRESTED', 'IN_CUSTODY', 'ON_BAIL', 'DECEASED'
    last_seen: Optional[str] = Field(None, example="2026-08-01")
    last_seen_location: Optional[str] = Field(None, example="Downtown Subway Station")
    notes: Optional[str] = None

class CriminalCreate(CriminalBase):
    pass

class CriminalUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    alias: Optional[str] = None
    gender: Optional[str] = None
    dob: Optional[str] = None
    age: Optional[int] = None
    nationality: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    height: Optional[str] = None
    weight: Optional[str] = None
    eye_color: Optional[str] = None
    hair_color: Optional[str] = None
    facial_marks: Optional[str] = None
    tattoo: Optional[str] = None
    danger_level: Optional[str] = None
    crime_category_id: Optional[int] = None
    crime_description: Optional[str] = None
    arrest_status: Optional[str] = None
    last_seen: Optional[str] = None
    last_seen_location: Optional[str] = None
    notes: Optional[str] = None

class CriminalResponse(CriminalBase):
    id: int
    criminal_code: str
    full_name: str
    category_name: str
    created_by: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    images: List[CriminalImageResponse] = []

    class Config:
        from_attributes = True


class CriminalPaginatedResponse(BaseModel):
    items: List[CriminalResponse]
    total: int
    page: int
    size: int
    pages: int


# --- Bulk Actions & Stats ---
class BulkActionRequest(BaseModel):
    ids: List[int]
    action: str = Field(..., example="delete") # 'delete' or 'update_status'
    status_value: Optional[str] = Field(None, example="ARRESTED")

class CategoryStat(BaseModel):
    category_name: str
    count: int

class CriminalStatsResponse(BaseModel):
    total_criminals: int
    most_wanted: int
    arrested: int
    active_cases: int
    recently_added: int
    crimes_by_category: List[CategoryStat]
