from sqlalchemy import Column, String, Integer, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, index=True)  # UUID as string
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=True)  # Nullable for Google-only users
    role = Column(Integer, nullable=False)  # 0: Student, 1: Teacher, 2: Admin
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    class_name = Column(String, nullable=True)#11/30追記
    full_name = Column(String, nullable=True) #11/30追加

    # Relationships
    google_account = relationship("UserGoogleAccount", back_populates="user", uselist=False)
    audit_logs = relationship("AuditLog", back_populates="user")


class UserGoogleAccount(Base):
    __tablename__ = "user_google_accounts"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(String(36), ForeignKey("users.id"), unique=True, nullable=False)
    google_sub = Column(String, unique=True, nullable=False, index=True)  # Google's subject ID
    google_email = Column(String, nullable=False)
    google_name = Column(String, nullable=True)
    profile_picture_url = Column(String, nullable=True)
    linked_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    user = relationship("User", back_populates="google_account")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    action = Column(String, nullable=False)  # e.g., "login", "logout", "login_failed"
    ip_address = Column(String, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    class_name = Column(String, nullable=True)#11/30追記

    # Relationships
    user = relationship("User", back_populates="audit_logs")