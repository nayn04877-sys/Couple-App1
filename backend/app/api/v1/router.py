from fastapi import APIRouter

from app.api.v1 import (
    admin,
    auth,
    couples,
    devices,
    families,
    gallery,
    location,
    membership,
    monitoring,
    notifications,
    payments,
    reports,
    users,
    ws,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(membership.router)
api_router.include_router(payments.router)
api_router.include_router(devices.router)
api_router.include_router(monitoring.router)
api_router.include_router(couples.router)
api_router.include_router(families.router)
api_router.include_router(location.router)
api_router.include_router(gallery.router)
api_router.include_router(notifications.router)
api_router.include_router(reports.router)
api_router.include_router(admin.router)
api_router.include_router(ws.router)
