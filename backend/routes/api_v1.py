from fastapi import APIRouter
from backend.controllers.auth_controller import router as auth_router
from backend.controllers.dashboard_controller import router as dashboard_router
from backend.controllers.criminal_controller import router as criminal_router
from backend.controllers.category_controller import router as category_router
from backend.controllers.face_controller import router as face_router
from backend.controllers.cctv_controller import router as cctv_router
from backend.controllers.live_controller import router as live_router
from backend.controllers.live_controller import alerts_router

api_router = APIRouter()

api_router.include_router(auth_router)
api_router.include_router(dashboard_router)
api_router.include_router(criminal_router)
api_router.include_router(category_router)
api_router.include_router(face_router)
api_router.include_router(cctv_router)
api_router.include_router(live_router)
api_router.include_router(alerts_router)
