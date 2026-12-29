"""Version 1 API router aggregation."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    analytics,
    auth,
    categories,
    government,
    issues,
    ml,
    notifications,
    uploads,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(categories.router)
api_router.include_router(issues.router)
api_router.include_router(government.router)
api_router.include_router(analytics.router)
api_router.include_router(ml.router)
api_router.include_router(notifications.router)
api_router.include_router(uploads.router)
