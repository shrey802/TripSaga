from collections.abc import Generator

from sqlalchemy.orm import Session

from app.database import SessionLocal

# yield because it lets us create sessions during interactions and request and not keep session open unnecessarily

def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()