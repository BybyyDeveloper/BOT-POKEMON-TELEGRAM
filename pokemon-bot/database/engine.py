from __future__ import annotations
import logging
from contextlib import contextmanager
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from database.models import Base, BotSettings
from config import DATABASE_URL

logger = logging.getLogger(__name__)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {},
    pool_pre_ping=True,
    echo=False,
)

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    logger.info("✅ Database initialized.")


@contextmanager
def get_session():
    session: Session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_setting(key: str, default: str = "") -> str:
    with get_session() as session:
        s = session.get(BotSettings, key)
        return s.value if s else default


def set_setting(key: str, value: str) -> None:
    with get_session() as session:
        s = session.get(BotSettings, key)
        if s:
            s.value = value
        else:
            s = BotSettings(key=key, value=value)
            session.add(s)


def get_or_create_user(session: Session, user_id: int, username: str = "", first_name: str = ""):
    from database.models import User
    user = session.get(User, user_id)
    if not user:
        user = User(
            id=user_id,
            username=username,
            first_name=first_name,
        )
        session.add(user)
        session.flush()
        logger.info(f"New user registered: {user_id} ({username})")
    else:
        if username:
            user.username = username
        if first_name:
            user.first_name = first_name
    return user
