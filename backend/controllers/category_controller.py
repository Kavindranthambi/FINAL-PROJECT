from typing import List
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.database.session import get_db
from backend.models.criminal import CrimeCategory
from backend.schemas.criminal import CrimeCategoryCreate, CrimeCategoryResponse
from backend.middleware.auth_middleware import require_investigator, require_admin
from backend.models.user import User
from backend.utils.exceptions import ValidationError, NotFoundError

router = APIRouter(prefix="/categories", tags=["Crime Categories"])

@router.get("", response_model=List[CrimeCategoryResponse], summary="Get All Crime Categories")
def get_categories(
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db)
):
    categories = db.query(CrimeCategory).order_by(CrimeCategory.category_name.asc()).all()
    return [CrimeCategoryResponse.model_validate(c) for c in categories]

@router.post("", response_model=CrimeCategoryResponse, status_code=status.HTTP_201_CREATED, summary="Create Crime Category")
def create_category(
    data: CrimeCategoryCreate,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    existing = db.query(CrimeCategory).filter(CrimeCategory.category_name.ilike(data.category_name)).first()
    if existing:
        raise ValidationError(f"Category '{data.category_name}' already exists.")

    category = CrimeCategory(
        category_name=data.category_name,
        description=data.description
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return CrimeCategoryResponse.model_validate(category)

@router.delete("/{category_id}", summary="Delete Crime Category")
def delete_category(
    category_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    cat = db.query(CrimeCategory).filter(CrimeCategory.id == category_id).first()
    if not cat:
        raise NotFoundError(f"Category {category_id} not found.")

    db.delete(cat)
    db.commit()
    return {"success": True, "message": f"Category {category_id} deleted."}
