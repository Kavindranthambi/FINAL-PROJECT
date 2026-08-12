import datetime
import uuid
from typing import Tuple, List, Dict, Any, Optional
from sqlalchemy.orm import Session
from fastapi import UploadFile

from backend.repositories.criminal_repository import CriminalRepository
from backend.repositories.activity_repository import ActivityRepository
from backend.services.storage_service import get_storage_provider
from backend.schemas.criminal import (
    CriminalCreate, CriminalUpdate, CriminalResponse, CriminalPaginatedResponse,
    CriminalStatsResponse, BulkActionRequest
)
from backend.utils.exceptions import ValidationError, NotFoundError
from backend.models.user import User

class CriminalService:
    def __init__(self, db: Session):
        self.db = db
        self.criminal_repo = CriminalRepository(db)
        self.activity_repo = ActivityRepository(db)
        self.storage_provider = get_storage_provider()

    def generate_criminal_code(self) -> str:
        year = datetime.datetime.utcnow().year
        random_id = uuid.uuid4().hex[:6].upper()
        return f"CRIM-{year}-{random_id}"

    def create_criminal(self, data: CriminalCreate, creator: User) -> CriminalResponse:
        # Duplicate Validation
        duplicate = self.criminal_repo.check_duplicate(data.first_name, data.last_name, data.alias)
        if duplicate:
            raise ValidationError(
                f"Criminal record with name '{data.first_name} {data.last_name}' or alias '{data.alias}' already exists (ID: {duplicate.criminal_code})."
            )

        obj_in = data.model_dump()
        obj_in["criminal_code"] = self.generate_criminal_code()
        obj_in["created_by"] = creator.id

        criminal = self.criminal_repo.create(obj_in)

        # Audit Log
        self.activity_repo.log_activity(
            user_id=creator.id,
            action="CRIMINAL_REGISTERED",
            details=f"Registered criminal {criminal.full_name} ({criminal.criminal_code})"
        )

        return CriminalResponse.model_validate(criminal)

    def get_criminal_by_id(self, criminal_id: int) -> CriminalResponse:
        criminal = self.criminal_repo.get_criminal_with_details(criminal_id)
        if not criminal:
            raise NotFoundError(f"Criminal record with ID {criminal_id} not found.")
        return CriminalResponse.model_validate(criminal)

    def update_criminal(self, criminal_id: int, data: CriminalUpdate, user: User) -> CriminalResponse:
        criminal = self.criminal_repo.get_by_id(criminal_id)
        if not criminal:
            raise NotFoundError(f"Criminal record with ID {criminal_id} not found.")

        # Check Duplicate if updating name or alias
        if data.first_name or data.last_name or data.alias:
            fn = data.first_name or criminal.first_name
            ln = data.last_name or criminal.last_name
            alias = data.alias if data.alias is not None else criminal.alias
            duplicate = self.criminal_repo.check_duplicate(fn, ln, alias, exclude_id=criminal_id)
            if duplicate:
                raise ValidationError(f"Another criminal record matches name '{fn} {ln}' or alias '{alias}'.")

        updated_dict = data.model_dump(exclude_unset=True)
        updated_criminal = self.criminal_repo.update(criminal, updated_dict)

        # Audit Log
        self.activity_repo.log_activity(
            user_id=user.id,
            action="CRIMINAL_UPDATED",
            details=f"Updated details for {updated_criminal.full_name} ({updated_criminal.criminal_code})"
        )

        return CriminalResponse.model_validate(updated_criminal)

    def delete_criminal(self, criminal_id: int, user: User) -> bool:
        criminal = self.criminal_repo.get_criminal_with_details(criminal_id)
        if not criminal:
            raise NotFoundError(f"Criminal record with ID {criminal_id} not found.")

        code = criminal.criminal_code
        name = criminal.full_name

        # Delete image files from disk
        for img in criminal.images:
            self.storage_provider.delete_file(img.image_path)

        self.criminal_repo.delete(criminal_id)

        # Audit Log
        self.activity_repo.log_activity(
            user_id=user.id,
            action="CRIMINAL_DELETED",
            details=f"Deleted criminal record {name} ({code})"
        )
        return True

    def search_and_filter(
        self,
        query: Optional[str] = None,
        danger_level: Optional[str] = None,
        crime_category_id: Optional[int] = None,
        arrest_status: Optional[str] = None,
        gender: Optional[str] = None,
        city: Optional[str] = None,
        nationality: Optional[str] = None,
        min_age: Optional[int] = None,
        max_age: Optional[int] = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        page: int = 1,
        size: int = 10
    ) -> CriminalPaginatedResponse:
        skip = (page - 1) * size
        items, total = self.criminal_repo.search_and_filter(
            query_str=query,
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
            skip=skip,
            limit=size
        )

        pages = (total + size - 1) // size if size > 0 else 1
        serialized_items = [CriminalResponse.model_validate(c) for c in items]

        return CriminalPaginatedResponse(
            items=serialized_items,
            total=total,
            page=page,
            size=size,
            pages=pages
        )

    def upload_image(self, criminal_id: int, file: UploadFile, image_type: str, user: User) -> dict:
        criminal = self.criminal_repo.get_by_id(criminal_id)
        if not criminal:
            raise NotFoundError(f"Criminal record with ID {criminal_id} not found.")

        # File Validation
        allowed_types = ["image/jpeg", "image/png", "image/webp"]
        if file.content_type not in allowed_types:
            raise ValidationError(f"Unsupported file format '{file.content_type}'. Upload JPEG, PNG, or WEBP.")

        # Upload using storage provider
        disk_path, public_url = self.storage_provider.save_file(file, subfolder="criminals")

        db_img = self.criminal_repo.add_image(
            criminal_id=criminal_id,
            image_path=public_url,
            image_type=image_type
        )

        # Audit Log
        self.activity_repo.log_activity(
            user_id=user.id,
            action="CRIMINAL_IMAGE_UPLOADED",
            details=f"Uploaded {image_type} photo for {criminal.full_name} ({criminal.criminal_code})"
        )

        return {
            "id": db_img.id,
            "criminal_id": db_img.criminal_id,
            "image_path": db_img.image_path,
            "image_type": db_img.image_type,
            "uploaded_at": db_img.uploaded_at
        }

    def delete_image(self, image_id: int, user: User) -> bool:
        path = self.criminal_repo.delete_image(image_id)
        if not path:
            raise NotFoundError(f"Image record {image_id} not found.")

        self.storage_provider.delete_file(path)

        self.activity_repo.log_activity(
            user_id=user.id,
            action="CRIMINAL_IMAGE_DELETED",
            details=f"Deleted image asset {image_id}"
        )
        return True

    def get_statistics(self) -> CriminalStatsResponse:
        stats = self.criminal_repo.get_statistics()
        return CriminalStatsResponse(**stats)

    def handle_bulk_action(self, req: BulkActionRequest, user: User) -> dict:
        if req.action == "delete":
            deleted_count = self.criminal_repo.bulk_delete(req.ids)
            self.activity_repo.log_activity(
                user_id=user.id,
                action="BULK_CRIMINALS_DELETED",
                details=f"Bulk deleted {deleted_count} criminal records"
            )
            return {"success": True, "message": f"Successfully deleted {deleted_count} records."}

        elif req.action == "update_status":
            if not req.status_value:
                raise ValidationError("status_value is required for update_status action.")

            updated_count = self.criminal_repo.bulk_update_status(req.ids, req.status_value)
            self.activity_repo.log_activity(
                user_id=user.id,
                action="BULK_STATUS_UPDATED",
                details=f"Bulk updated {updated_count} records to {req.status_value}"
            )
            return {"success": True, "message": f"Successfully updated status for {updated_count} records."}

        else:
            raise ValidationError(f"Unknown bulk action '{req.action}'. Use 'delete' or 'update_status'.")
