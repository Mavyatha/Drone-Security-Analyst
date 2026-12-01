"""Database engine management, schema initialization, and SQLite FTS5 migration."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from config.settings import get_settings
from src.database.models import Base

FTS5_DDL = """
CREATE VIRTUAL TABLE IF NOT EXISTS frames_fts USING fts5(
    frame_db_id UNINDEXED,
    session_id UNINDEXED,
    frame_id,
    timestamp UNINDEXED,
    location,
    description,
    objects_text,
    colors_text,
    activities_text,
    events_text,
    tokenize='porter unicode61'
);
"""


class DatabaseManager:
    """Manages SQLAlchemy engine, session lifecycle, and FTS5 index table."""

    def __init__(self, database_url: Optional[str] = None) -> None:
        settings = get_settings()
        self.database_url = database_url or settings.database_url
        self.is_sqlite = self.database_url.startswith("sqlite")

        if self.is_sqlite and ":///" in self.database_url and ":memory:" not in self.database_url:
            db_path = Path(self.database_url.split(":///", 1)[1])
            db_path.parent.mkdir(parents=True, exist_ok=True)

        connect_args = {"check_same_thread": False} if self.is_sqlite else {}
        self.engine: Engine = create_engine(
            self.database_url,
            connect_args=connect_args,
            future=True,
            pool_pre_ping=True,
        )

        if self.is_sqlite:
            @event.listens_for(self.engine, "connect")
            def _enable_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON;")
                cursor.execute("PRAGMA journal_mode=WAL;")
                cursor.close()

        self.SessionLocal = sessionmaker(
            bind=self.engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
        self.init_db()

    def init_db(self) -> None:
        """Create relational tables and SQLite FTS5 virtual table if applicable."""
        Base.metadata.create_all(bind=self.engine)
        if self.is_sqlite:
            with self.engine.begin() as conn:
                conn.execute(text(FTS5_DDL))

    @contextmanager
    def session_scope(self) -> Iterator[Session]:
        """Provide a transactional SQLAlchemy session scope."""
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()


_DEFAULT_DB_MANAGER: Optional[DatabaseManager] = None


def get_db_manager(database_url: Optional[str] = None) -> DatabaseManager:
    """Get or initialize the shared DatabaseManager (or a new one for custom URL)."""
    global _DEFAULT_DB_MANAGER
    if database_url is not None:
        return DatabaseManager(database_url=database_url)
    if _DEFAULT_DB_MANAGER is None:
        _DEFAULT_DB_MANAGER = DatabaseManager()
    return _DEFAULT_DB_MANAGER


def reset_db_manager() -> None:
    """Reset the cached DatabaseManager (primarily for test isolation)."""
    global _DEFAULT_DB_MANAGER
    if _DEFAULT_DB_MANAGER is not None:
        _DEFAULT_DB_MANAGER.engine.dispose()
        _DEFAULT_DB_MANAGER = None
