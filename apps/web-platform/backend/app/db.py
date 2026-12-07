import os

from sqlalchemy import create_engine, event, make_url
from sqlalchemy.engine import Engine, URL
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .core.config import settings


def normalize_database_url(database_url: str) -> URL:
    url = make_url(database_url)
    if url.drivername in {"postgres", "postgresql"}:
        return url.set(drivername="postgresql+psycopg2")
    return url


def _set_sqlite_foreign_keys(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def _set_postgres_statement_timeout(dbapi_connection, _connection_record):
    try:
        timeout_ms = max(1000, int(os.getenv("DB_STATEMENT_TIMEOUT_MS", "15000")))
        cursor = dbapi_connection.cursor()
        cursor.execute(f"SET statement_timeout = {timeout_ms}")
        cursor.close()
    except Exception:
        pass


def create_database_engine(database_url: str) -> Engine:
    url = normalize_database_url(database_url)
    is_sqlite = url.get_backend_name() == "sqlite"
    if is_sqlite:
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
        )
        event.listen(engine, "connect", _set_sqlite_foreign_keys)
        return engine

    engine = create_engine(
        url,
        connect_args={"connect_timeout": int(os.getenv("DB_CONNECT_TIMEOUT", "10"))},
        pool_pre_ping=True,
        pool_recycle=int(os.getenv("DB_POOL_RECYCLE_SECONDS", "300")),
        pool_size=int(os.getenv("DB_POOL_SIZE", "5")),
        max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "10")),
        pool_timeout=int(os.getenv("DB_POOL_TIMEOUT", "15")),
    )
    event.listen(engine, "connect", _set_postgres_statement_timeout)
    return engine


engine = create_database_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db() -> None:
    if settings.app_env.lower() != "development":
        return
    from .models import core  # noqa: F401
    from .models import brain_soul  # noqa: F401
    from .models import creative_studio  # noqa: F401
    Base.metadata.create_all(bind=engine)
