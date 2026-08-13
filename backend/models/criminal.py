import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Text, Float
from sqlalchemy.orm import relationship
from backend.database.session import Base

class CrimeCategory(Base):
    __tablename__ = "crime_categories"

    id = Column(Integer, primary_key=True, index=True)
    category_name = Column(String(100), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    criminals = relationship("Criminal", back_populates="crime_category_rel")


class Criminal(Base):
    __tablename__ = "criminals"

    id = Column(Integer, primary_key=True, index=True)
    criminal_code = Column(String(50), unique=True, nullable=False, index=True) # e.g. CRIM-2026-0001
    first_name = Column(String(100), nullable=False, index=True)
    last_name = Column(String(100), nullable=False, index=True)
    alias = Column(String(100), nullable=True, index=True)
    gender = Column(String(20), nullable=False) # 'Male', 'Female', 'Other'
    dob = Column(String(20), nullable=True) # YYYY-MM-DD
    age = Column(Integer, nullable=True)
    nationality = Column(String(100), nullable=False, default="Unknown", index=True)
    phone = Column(String(50), nullable=True)
    email = Column(String(120), nullable=True)
    address = Column(Text, nullable=True)
    city = Column(String(100), nullable=True, index=True)
    state = Column(String(100), nullable=True)
    country = Column(String(100), nullable=True, default="United States")
    
    # Physical Traits
    height = Column(String(20), nullable=True) # e.g. "6 ft 1 in" or "185 cm"
    weight = Column(String(20), nullable=True) # e.g. "190 lbs" or "86 kg"
    eye_color = Column(String(50), nullable=True)
    hair_color = Column(String(50), nullable=True)
    facial_marks = Column(Text, nullable=True)
    tattoo = Column(Text, nullable=True)

    # Crime & Legal Details
    danger_level = Column(String(20), nullable=False, default="Low", index=True) # 'Low', 'Medium', 'High', 'Extreme'
    crime_category_id = Column(Integer, ForeignKey("crime_categories.id"), nullable=True)
    crime_description = Column(Text, nullable=True)
    arrest_status = Column(String(50), nullable=False, default="WANTED", index=True) # 'WANTED', 'ARRESTED', 'IN_CUSTODY', 'ON_BAIL', 'DECEASED'
    last_seen = Column(String(50), nullable=True) # Date string or timestamp description
    last_seen_location = Column(String(255), nullable=True)
    notes = Column(Text, nullable=True)

    # Metadata
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow, nullable=False)

    # Relationships
    crime_category_rel = relationship("CrimeCategory", back_populates="criminals")
    images = relationship("CriminalImage", back_populates="criminal_rel", cascade="all, delete-orphan")
    creator_rel = relationship("User", foreign_keys=[created_by])

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    @property
    def category_name(self) -> str:
        return self.crime_category_rel.category_name if self.crime_category_rel else "Uncategorized"


class CriminalImage(Base):
    __tablename__ = "criminal_images"

    id = Column(Integer, primary_key=True, index=True)
    criminal_id = Column(Integer, ForeignKey("criminals.id", ondelete="CASCADE"), nullable=False)
    image_path = Column(String(500), nullable=False) # URL path e.g. /uploads/criminals/uuid.jpg
    image_type = Column(String(50), nullable=False, default="additional") # 'front', 'left_profile', 'right_profile', 'additional'
    uploaded_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    criminal_rel = relationship("Criminal", back_populates="images")
