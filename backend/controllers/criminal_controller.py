from typing import Optional, List
from fastapi import APIRouter, Depends, Query, UploadFile, File, Form, status
from sqlalchemy.orm import Session

from backend.database.session import get_db
from backend.services.criminal_service import CriminalService
from backend.middleware.auth_middleware import require_investigator, require_admin
from backend.models.user import User
from backend.schemas.criminal import (
    CriminalCreate, CriminalUpdate, CriminalResponse, CriminalPaginatedResponse,
    CriminalStatsResponse, BulkActionRequest
)

router = APIRouter(prefix="/criminals", tags=["Criminal Database"])

@router.post("", response_model=CriminalResponse, status_code=status.HTTP_201_CREATED, summary="Register New Criminal")
def create_criminal(
    data: CriminalCreate,
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db)
):
    service = CriminalService(db)
    return service.create_criminal(data, creator=current_user)

@router.get("/statistics", response_model=CriminalStatsResponse, summary="Get Criminal Statistics Overview")
def get_statistics(
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db)
):
    service = CriminalService(db)
    return service.get_statistics()

@router.get("/search", response_model=CriminalPaginatedResponse, summary="Search Criminal Records")
def search_criminals(
    q: Optional[str] = Query(None, description="Search query across name, alias, code, city, crime"),
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db)
):
    service = CriminalService(db)
    return service.search_and_filter(query=q, page=page, size=size)

@router.get("/filter", response_model=CriminalPaginatedResponse, summary="Filter Criminal Records")
def filter_criminals(
    danger_level: Optional[str] = Query(None),
    crime_category_id: Optional[int] = Query(None),
    arrest_status: Optional[str] = Query(None),
    gender: Optional[str] = Query(None),
    city: Optional[str] = Query(None),
    nationality: Optional[str] = Query(None),
    min_age: Optional[int] = Query(None),
    max_age: Optional[int] = Query(None),
    sort_by: str = Query("created_at"),
    sort_order: str = Query("desc"),
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db)
):
    service = CriminalService(db)
    return service.search_and_filter(
        danger_level=danger_level,
        crime_category_id=crime_category_id,
        arrest_status=arrest_status,
        gender=gender,
        city=city,
        nationality=nationality,
        min_age=min_age,
        max_age=max_age,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        size=size
    )

@router.get("", response_model=CriminalPaginatedResponse, summary="Get Paginated Criminal Records")
def get_criminals(
    query: Optional[str] = Query(None),
    danger_level: Optional[str] = Query(None),
    crime_category_id: Optional[int] = Query(None),
    arrest_status: Optional[str] = Query(None),
    gender: Optional[str] = Query(None),
    city: Optional[str] = Query(None),
    nationality: Optional[str] = Query(None),
    min_age: Optional[int] = Query(None),
    max_age: Optional[int] = Query(None),
    sort_by: str = Query("created_at"),
    sort_order: str = Query("desc"),
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db)
):
    service = CriminalService(db)
    return service.search_and_filter(
        query=query,
        danger_level=danger_level,
        crime_category_id=crime_category_id,
        arrest_status=arrest_status,
        gender=gender,
        city=city,
        nationality=nationality,
        min_age=min_age,
        max_age=max_age,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        size=size
    )

@router.get("/{criminal_id}", response_model=CriminalResponse, summary="Get Criminal Details by ID")
def get_criminal_by_id(
    criminal_id: int,
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db)
):
    service = CriminalService(db)
    return service.get_criminal_by_id(criminal_id)

@router.put("/{criminal_id}", response_model=CriminalResponse, summary="Update Criminal Record")
def update_criminal(
    criminal_id: int,
    data: CriminalUpdate,
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db)
):
    service = CriminalService(db)
    return service.update_criminal(criminal_id, data, user=current_user)

@router.delete("/{criminal_id}", summary="Delete Criminal Record")
def delete_criminal(
    criminal_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    service = CriminalService(db)
    service.delete_criminal(criminal_id, user=current_user)
    return {"success": True, "message": f"Criminal record {criminal_id} deleted."}

@router.post("/upload", summary="Upload Criminal Mugshot Image")
def upload_criminal_image(
    criminal_id: int = Form(...),
    image_type: str = Form("additional"),
    file: UploadFile = File(...),
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db)
):
    service = CriminalService(db)
    return service.upload_image(criminal_id, file, image_type, user=current_user)

@router.delete("/image/{image_id}", summary="Delete Criminal Image")
def delete_criminal_image(
    image_id: int,
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db)
):
    service = CriminalService(db)
    service.delete_image(image_id, user=current_user)
    return {"success": True, "message": f"Image {image_id} deleted successfully."}

@router.post("/bulk", summary="Perform Bulk Delete or Status Update")
def bulk_action(
    req: BulkActionRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    service = CriminalService(db)
    return service.handle_bulk_action(req, user=current_user)
