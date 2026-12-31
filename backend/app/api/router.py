"""Versioned API router."""
from fastapi import APIRouter

from app.api.routes import health

api_router = APIRouter()
api_router.include_router(health.router)

# Route modules are added here as the phases land:
#   auth, users, patients, screenings, dashboard, reports, files
