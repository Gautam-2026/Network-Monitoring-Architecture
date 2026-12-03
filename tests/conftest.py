import logging

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL

from app.db import database
from app.db.models import Base
from app.logging_config import configure_logging


def pytest_terminal_summary(terminalreporter):
    passed = len(terminalreporter.stats.get("passed", []))
    failed = len(terminalreporter.stats.get("failed", []))
    errors = len(terminalreporter.stats.get("error", []))
    terminalreporter.write_line(
        f"Test totals: {passed} passed, {failed} failed, {errors} errors"
    )


@pytest.fixture(autouse=True)
def forbid_application_database():
    def reject_connection(*args, **kwargs):
        raise AssertionError("Tests must not connect to the application database")

    event.listen(database.engine, "do_connect", reject_connection)
    event.listen(database.engine, "checkout", reject_connection)
    try:
        yield
    finally:
        event.remove(database.engine, "do_connect", reject_connection)
        event.remove(database.engine, "checkout", reject_connection)


@pytest.fixture
def sqlite_url(tmp_path):
    return URL.create("sqlite", database=str(tmp_path / "test.db"))


@pytest.fixture
def empty_sqlite_engine(sqlite_url):
    engine = create_engine(sqlite_url, connect_args={"check_same_thread": False})
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def sqlite_engine(empty_sqlite_engine):
    Base.metadata.create_all(bind=empty_sqlite_engine)
    return empty_sqlite_engine


@pytest.fixture
def capture_app_logs(caplog, monkeypatch):
    logger = logging.getLogger("app")
    monkeypatch.setattr(logger, "handlers", [])
    monkeypatch.setattr(logger, "level", logger.level)
    monkeypatch.setattr(logger, "propagate", logger.propagate)
    configure_logging()
    logger.addHandler(caplog.handler)
    try:
        yield caplog
    finally:
        logger.removeHandler(caplog.handler)
        for handler in logger.handlers:
            handler.close()
