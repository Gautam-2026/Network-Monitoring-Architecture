"""Request-scoped device repository and service dependencies."""

from typing import Annotated

from fastapi import BackgroundTasks, Depends
from sqlalchemy.orm import Session

from app.db.database import get_session
from app.repositories.contracts import DeviceRepository
from app.repositories.sqlalchemy_analytics_repository import (
    SQLAlchemyAnalyticsRepository,
)
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService


def get_analytics_repository(
    session: Annotated[Session, Depends(get_session, scope="function")],
) -> SQLAlchemyAnalyticsRepository:
    return SQLAlchemyAnalyticsRepository(session)


def get_device_repository(
    session: Annotated[Session, Depends(get_session, scope="function")],
) -> DeviceRepository:
    return SQLAlchemyDeviceRepository(session)


def get_device_service(
    repository: Annotated[DeviceRepository, Depends(get_device_repository)],
    background_tasks: BackgroundTasks,
) -> DeviceService:
    return DeviceService(repository, schedule_log=background_tasks.add_task)
