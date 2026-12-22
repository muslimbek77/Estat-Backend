from fastapi import APIRouter

from .routers import auth, users

# config/apps.py har app'dan bitta `router` oladi: auth va users yo'llari shu yerda birlashtiriladi
router = APIRouter()
router.include_router(auth.router)
router.include_router(users.router)
