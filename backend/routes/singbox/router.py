from fastapi import APIRouter
from backend.routes.singbox.config import router as config_router
from backend.routes.singbox.control import router as control_router
from backend.routes.singbox.keys import router as keys_router
from backend.routes.singbox.version import router as version_router

router = APIRouter()
router.include_router(config_router)
router.include_router(control_router)
router.include_router(keys_router)
router.include_router(version_router)
