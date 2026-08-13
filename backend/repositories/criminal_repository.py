import datetime
from typing import Optional, List, Tuple, Dict, Any
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_, func, desc, asc

from backend.models.criminal import Criminal, CriminalImage, CrimeCategory
from backend.repositories.base import BaseRepository

class CriminalRepository(BaseRepository[Criminal]):
    def __init__(self, db: Session):
        super().__init__(Criminal, db)

    def get_by_code(self, code: str) -> Optional[Criminal]:
        return (
            self.db.query(Criminal)
            .options(joinedload(Criminal.images), joinedload(Criminal.crime_category_rel))
            .filter(Criminal.criminal_code == code)
            .first()
        )

    def get_criminal_with_details(self, criminal_id: int) -> Optional[Criminal]:
        return (
            self.db.query(Criminal)
            .options(joinedload(Criminal.images), joinedload(Criminal.crime_category_rel))
            .filter(Criminal.id == criminal_id)
            .first()
        )

    def check_duplicate(self, first_name: str, last_name: str, alias: Optional[str] = None, exclude_id: Optional[int] = None) -> Optional[Criminal]:
        query = self.db.query(Criminal).filter(
            func.lower(Criminal.first_name) == first_name.lower().strip(),
            func.lower(Criminal.last_name) == last_name.lower().strip()
        )
        if alias and alias.strip():
            query = self.db.query(Criminal).filter(
                or_(
                    (func.lower(Criminal.first_name) == first_name.lower().strip()) & 
                    (func.lower(Criminal.last_name) == last_name.lower().strip()),
                    func.lower(Criminal.alias) == alias.lower().strip()
                )
            )
        if exclude_id:
            query = query.filter(Criminal.id != exclude_id)
        return query.first()

    def search_and_filter(
        self,
        query_str: Optional[str] = None,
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
        skip: int = 0,
        limit: int = 10
    ) -> Tuple[List[Criminal], int]:
        q = self.db.query(Criminal).options(
            joinedload(Criminal.images), joinedload(Criminal.crime_category_rel)
        )

        # General Search across Name, Alias, Criminal Code, City, Crime Category
        if query_str and query_str.strip():
            search = f"%{query_str.strip()}%"
            q = q.outerjoin(CrimeCategory).filter(
                or_(
                    Criminal.first_name.ilike(search),
                    Criminal.last_name.ilike(search),
                    Criminal.alias.ilike(search),
                    Criminal.criminal_code.ilike(search),
                    Criminal.city.ilike(search),
                    Criminal.crime_description.ilike(search),
                    CrimeCategory.category_name.ilike(search)
                )
            )

        # Filters
        if danger_level and danger_level != "all":
            q = q.filter(Criminal.danger_level.ilike(danger_level))
        if crime_category_id:
            q = q.filter(Criminal.crime_category_id == crime_category_id)
        if arrest_status and arrest_status != "all":
            q = q.filter(Criminal.arrest_status.ilike(arrest_status))
        if gender and gender != "all":
            q = q.filter(Criminal.gender.ilike(gender))
        if city:
            q = q.filter(Criminal.city.ilike(f"%{city}%"))
        if nationality:
            q = q.filter(Criminal.nationality.ilike(f"%{nationality}%"))
        if min_age is not None:
            q = q.filter(Criminal.age >= min_age)
        if max_age is not None:
            q = q.filter(Criminal.age <= max_age)

        # Count total matching
        total = q.count()

        # Sorting
        sort_column = getattr(Criminal, sort_by, Criminal.created_at)
        if sort_order.lower() == "asc":
            q = q.order_by(asc(sort_column))
        else:
            q = q.order_by(desc(sort_column))

        # Pagination
        items = q.offset(skip).limit(limit).all()

        return items, total

    def add_image(self, criminal_id: int, image_path: str, image_type: str = "additional") -> CriminalImage:
        db_img = CriminalImage(
            criminal_id=criminal_id,
            image_path=image_path,
            image_type=image_type,
            uploaded_at=datetime.datetime.utcnow()
        )
        self.db.add(db_img)
        self.db.commit()
        self.db.refresh(db_img)
        return db_img

    def get_image_by_id(self, image_id: int) -> Optional[CriminalImage]:
        return self.db.query(CriminalImage).filter(CriminalImage.id == image_id).first()

    def delete_image(self, image_id: int) -> Optional[str]:
        db_img = self.get_image_by_id(image_id)
        if db_img:
            path = db_img.image_path
            self.db.delete(db_img)
            self.db.commit()
            return path
        return None

    def get_statistics(self) -> Dict[str, Any]:
        total_criminals = self.db.query(func.count(Criminal.id)).scalar() or 0
        
        most_wanted = self.db.query(func.count(Criminal.id)).filter(
            Criminal.danger_level.in_(["High", "Extreme"]),
            Criminal.arrest_status == "WANTED"
        ).scalar() or 0

        arrested = self.db.query(func.count(Criminal.id)).filter(
            Criminal.arrest_status.in_(["ARRESTED", "IN_CUSTODY"])
        ).scalar() or 0

        active_cases = self.db.query(func.count(Criminal.id)).filter(
            Criminal.arrest_status == "WANTED"
        ).scalar() or 0

        thirty_days_ago = datetime.datetime.utcnow() - datetime.timedelta(days=30)
        recently_added = self.db.query(func.count(Criminal.id)).filter(
            Criminal.created_at >= thirty_days_ago
        ).scalar() or 0

        # Group by category
        cat_counts = (
            self.db.query(CrimeCategory.category_name, func.count(Criminal.id))
            .join(Criminal, Criminal.crime_category_id == CrimeCategory.id)
            .group_by(CrimeCategory.category_name)
            .all()
        )

        crimes_by_category = [
            {"category_name": cat_name, "count": cnt} for cat_name, cnt in cat_counts
        ]

        return {
            "total_criminals": total_criminals,
            "most_wanted": most_wanted,
            "arrested": arrested,
            "active_cases": active_cases,
            "recently_added": recently_added,
            "crimes_by_category": crimes_by_category
        }

    def bulk_delete(self, ids: List[int]) -> int:
        count = self.db.query(Criminal).filter(Criminal.id.in_(ids)).delete(synchronize_session=False)
        self.db.commit()
        return count

    def bulk_update_status(self, ids: List[int], new_status: str) -> int:
        count = self.db.query(Criminal).filter(Criminal.id.in_(ids)).update(
            {"arrest_status": new_status, "updated_at": datetime.datetime.utcnow()},
            synchronize_session=False
        )
        self.db.commit()
        return count
