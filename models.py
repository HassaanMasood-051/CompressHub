from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="user", nullable=False)  # "user" ya "admin"
    encrypted_phone = Column(String(500), nullable=False)       # Fernet encrypted phone number
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class SharedFile(Base):
    __tablename__ = "shared_files"

    id = Column(Integer, primary_key=True, index=True)
    original_filename = Column(String(255), nullable=False)
    stored_path = Column(String(500), nullable=False)
    file_category = Column(String(30), nullable=False)  # text, zip, image, pdf, video
    algorithm_used = Column(String(100), nullable=False)

    # Compression statistics
    original_size = Column(Integer, nullable=False)
    compressed_size = Column(Integer, nullable=False)
    space_saved_percent = Column(Float, nullable=False)
    time_taken_ms = Column(Float, nullable=False)

    # Kis ne bheja aur kis ko bheja
    sender_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    receiver_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))