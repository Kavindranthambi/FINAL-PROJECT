# Database seeding script for THIRD EYE system
import sys
import os
import datetime

# Ensure root workspace directory is in python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.database.session import SessionLocal, engine, Base
from backend.models.user import Role, Permission, User, ActivityLog
from backend.models.criminal import Criminal, CriminalImage, CrimeCategory
from backend.models.face_embedding import FaceEmbeddingRecord, EmbeddingMetadataRecord
from backend.models.processing_log import ProcessingLogRecord
import backend.models  # noqa: F401  (registers every ORM table with Base.metadata)
from backend.utils.security import hash_password
from backend.utils.logger import logger

def seed_database():
    logger.info("Initializing database tables...")
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        # 1. Seed Roles
        role_names = ["Super Admin", "Admin", "Investigator"]
        roles_dict = {}
        for r_name in role_names:
            role = db.query(Role).filter(Role.role_name == r_name).first()
            if not role:
                role = Role(role_name=r_name, description=f"System role for {r_name}")
                db.add(role)
                db.commit()
                db.refresh(role)
                logger.info(f"Created Role: {r_name}")
            roles_dict[r_name] = role

        # 2. Seed Permissions
        permissions_list = [
            ("view_dashboard", "View security dashboard & metrics"),
            ("manage_users", "Create, update, and manage user accounts"),
            ("view_cctv", "Access historical and live CCTV camera streams"),
            ("manage_cases", "Create and edit criminal investigation cases"),
            ("generate_reports", "Export analytics and security audit reports"),
        ]
        for p_name, p_desc in permissions_list:
            perm = db.query(Permission).filter(Permission.name == p_name).first()
            if not perm:
                perm = Permission(name=p_name, description=p_desc)
                db.add(perm)
                db.commit()
                logger.info(f"Created Permission: {p_name}")

        # 3. Seed Users
        default_users = [
            {
                "username": "superadmin",
                "email": "superadmin@thirdeye.gov",
                "password": "SuperAdmin#2026",
                "role_id": roles_dict["Super Admin"].id,
            },
            {
                "username": "admin",
                "email": "admin@thirdeye.gov",
                "password": "Admin#2026",
                "role_id": roles_dict["Admin"].id,
            },
            {
                "username": "investigator",
                "email": "investigator@thirdeye.gov",
                "password": "Investigator#2026",
                "role_id": roles_dict["Investigator"].id,
            },
        ]

        for u_data in default_users:
            user = db.query(User).filter(User.email == u_data["email"]).first()
            if not user:
                user = User(
                    username=u_data["username"],
                    email=u_data["email"],
                    password_hash=hash_password(u_data["password"]),
                    role_id=u_data["role_id"],
                    is_active=True,
                )
                db.add(user)
                db.commit()
                db.refresh(user)
                logger.info(f"Created User: {u_data['username']} ({u_data['email']})")

                # Initial activity log
                log = ActivityLog(
                    user_id=user.id,
                    action="ACCOUNT_INITIALIZED",
                    ip_address="127.0.0.1",
                    details=f"Account initialized with role {u_data['username']}",
                    timestamp=datetime.datetime.utcnow(),
                )
                db.add(log)
                db.commit()
            else:
                # Update password hash for existing user to ensure sync
                user.password_hash = hash_password(u_data["password"])
                user.is_active = True
                db.commit()
                logger.info(f"Updated password hash for User: {u_data['username']} ({u_data['email']})")

        # 4. Seed Crime Categories
        categories = [
            ("Armed Robbery", "Violent theft or robbery using lethal weapons or firearms."),
            ("Cybercrime", "Computer hacking, financial fraud, and malware distribution."),
            ("Homicide", "First-degree murder, manslaughter, and violent fatal assaults."),
            ("Narcotics", "Illegal drug manufacturing, international smuggling, and trafficking."),
            ("Financial Fraud", "Money laundering, embezzlement, and securities fraud."),
            ("Terrorism", "Organized political violence, explosive deployment, and extremism."),
        ]
        cats_dict = {}
        for c_name, c_desc in categories:
            cat = db.query(CrimeCategory).filter(CrimeCategory.category_name == c_name).first()
            if not cat:
                cat = CrimeCategory(category_name=c_name, description=c_desc)
                db.add(cat)
                db.commit()
                db.refresh(cat)
                logger.info(f"Created Crime Category: {c_name}")
            cats_dict[c_name] = cat

        # 5. Seed Sample Criminals
        sample_criminals = [
            {
                "criminal_code": "CRIM-2026-A101",
                "first_name": "Marcus",
                "last_name": "Vance",
                "alias": "The Shadow",
                "gender": "Male",
                "dob": "1985-03-12",
                "age": 41,
                "nationality": "United States",
                "city": "Chicago",
                "state": "Illinois",
                "country": "United States",
                "height": "6 ft 2 in",
                "weight": "205 lbs",
                "eye_color": "Blue",
                "hair_color": "Black",
                "facial_marks": "Scar over left eyebrow",
                "tattoo": "Eagle wings on upper chest",
                "danger_level": "Extreme",
                "crime_category_id": cats_dict["Armed Robbery"].id,
                "crime_description": "Suspect in multi-state armored truck heist and armed bank robbery series.",
                "arrest_status": "WANTED",
                "last_seen": "2026-08-02",
                "last_seen_location": "Midway Transit Hub, Chicago IL",
                "notes": "Armed and dangerous. Known to carry 9mm sidearm.",
            },
            {
                "criminal_code": "CRIM-2026-B204",
                "first_name": "Elena",
                "last_name": "Rostova",
                "alias": "Cyber Viper",
                "gender": "Female",
                "dob": "1992-09-24",
                "age": 33,
                "nationality": "Russia",
                "city": "New York",
                "state": "New York",
                "country": "United States",
                "height": "5 ft 8 in",
                "weight": "135 lbs",
                "eye_color": "Green",
                "hair_color": "Blonde",
                "facial_marks": "Small mole on right jawline",
                "tattoo": "Binary code sequence around left wrist",
                "danger_level": "High",
                "crime_category_id": cats_dict["Cybercrime"].id,
                "crime_description": "Mastermind of international ransomware ring targeting municipal infrastructure.",
                "arrest_status": "WANTED",
                "last_seen": "2026-07-28",
                "last_seen_location": "Financial District, NYC",
                "notes": "Expert in digital encryption and identity spoofing.",
            },
            {
                "criminal_code": "CRIM-2026-C309",
                "first_name": "Carlos",
                "last_name": "Mendoza",
                "alias": "El Toro",
                "gender": "Male",
                "dob": "1980-11-05",
                "age": 45,
                "nationality": "Mexico",
                "city": "Miami",
                "state": "Florida",
                "country": "United States",
                "height": "5 ft 11 in",
                "weight": "220 lbs",
                "eye_color": "Dark Brown",
                "hair_color": "Black",
                "facial_marks": "None",
                "tattoo": "Bull skull across back",
                "danger_level": "High",
                "crime_category_id": cats_dict["Narcotics"].id,
                "crime_description": "Distribution network director for cartel narcotics shipments.",
                "arrest_status": "IN_CUSTODY",
                "last_seen": "2026-06-15",
                "last_seen_location": "Miami Maritime Port",
                "notes": "Apprehended during joint federal taskforce raid.",
            }
        ]

        admin_user = db.query(User).filter(User.username == "admin").first()
        admin_id = admin_user.id if admin_user else 1

        for c_data in sample_criminals:
            c_rec = db.query(Criminal).filter(Criminal.criminal_code == c_data["criminal_code"]).first()
            if not c_rec:
                c_rec = Criminal(**c_data, created_by=admin_id)
                db.add(c_rec)
                db.commit()
                logger.info(f"Created Sample Criminal: {c_rec.full_name} ({c_rec.criminal_code})")

        logger.info("Database seeding completed successfully!")
    except Exception as e:
        db.rollback()
        logger.error(f"Error seeding database: {e}", exc_info=True)
    finally:
        db.close()

if __name__ == "__main__":
    seed_database()
