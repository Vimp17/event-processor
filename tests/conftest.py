import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_session
from app.main import app


# Используем in-memory SQLite для скорости и изоляции тестов
SQLALCHEMY_DATABASE_URL = "sqlite://"


@pytest.fixture(scope="function")
def db_engine():
    """
    Создаёт in-memory SQLite движок для каждого теста.
    StaticPool сохраняет соединение между сессиями внутри теста.
    """
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    # Включаем поддержку внешних ключей в SQLite
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)

    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture(scope="function")
def db_session(db_engine):
    """Создаёт новую сессию БД для каждого теста."""
    TestingSessionLocal = sessionmaker(
        bind=db_engine,
        autoflush=False,
        autocommit=False,
    )

    session = TestingSessionLocal()

    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="function")
def client(db_engine):
    """
    FastAPI TestClient с переопределённой БД.
    Каждый тест получает изолированную in-memory базу.
    """
    TestingSessionLocal = sessionmaker(
        bind=db_engine,
        autoflush=False,
        autocommit=False,
    )

    def override_get_session():
        session = TestingSessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_session] = override_get_session

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def sample_click_payload():
    """Пример payload клика."""
    return {
        "clid": "test-click-1",
        "ad id": 123,
        "click spend": 10.5,
        "ts": "2026-06-01T12:00:00Z",
    }


@pytest.fixture
def sample_payment_payload():
    """Пример payload покупки."""
    return {
        "clid": "test-click-1",
        "payout": 100.0,
        "ts": "2026-06-01T12:05:00Z",
    }