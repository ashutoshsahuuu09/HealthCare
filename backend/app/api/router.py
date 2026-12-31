"""Versioned API router."""
from fastapi import APIRouter

from app.api.routes import audit, auth, health, patients, users

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(patients.router)
api_router.include_router(audit.router)

# Route modules are added here as the phases land:
#   screenings, dashboard, reports, files
