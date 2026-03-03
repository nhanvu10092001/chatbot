from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from const import DATABASE_URL

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """Dependency để inject database session vào router."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
