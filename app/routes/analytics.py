"""Analytics endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.db.dependencies import get_analytics_repository
from app.models import DeviceAnalyticsResponse
from app.repositories.sqlalchemy_analytics_repository import (
    SQLAlchemyAnalyticsRepository,
)

router = APIRouter()
AnalyticsRepositoryDependency = Annotated[
    SQLAlchemyAnalyticsRepository, Depends(get_analytics_repository)
]


@router.get("/analytics/devices", response_model=DeviceAnalyticsResponse)
def get_device_analytics(
    repository: AnalyticsRepositoryDependency,
) -> DeviceAnalyticsResponse:
    return repository.get_device_analytics()
