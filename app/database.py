from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.vendor_service.config import settings


if not settings.DATABASE_URL:
    raise RuntimeError("DATABASE_URL is missing from .env")


database_url = settings.DATABASE_URL

if database_url.startswith("postgresql://"):
    database_url = database_url.replace(
        "postgresql://",
        "postgresql+psycopg://",
        1
    )

# Manages database sessions 
engine = create_engine(
    database_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=5
)

# creates sessions
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False
)

# An engine manages connections; a session manages database interactions and transactions.


#Individual connections
class Base(DeclarativeBase):
    pass