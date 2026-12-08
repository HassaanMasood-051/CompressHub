import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, declarative_base

# .env file se variables load karein
load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

# PostgreSQL engine banayein
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Har API request ke liye database session dene wala helper
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Health endpoint ke liye check karein ke PostgreSQL chal raha hai ya nahi
def is_db_alive() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False