"""
database.py – async SQLite via SQLAlchemy 2.0
"""
import json
from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, Integer
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

from backend.config import get_settings

settings = get_settings()

engine = create_async_engine(settings.database_url, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Conversation(Base):
    __tablename__ = "conversations"
    id = Column(String, primary_key=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    title = Column(String, default="New Chat")


class Message(Base):
    __tablename__ = "messages"
    id = Column(Integer, primary_key=True, autoincrement=True)
    conversation_id = Column(String, nullable=False, index=True)
    role = Column(String, nullable=False)          # user | assistant
    content = Column(Text, nullable=False)
    map_data = Column(Text, nullable=True)         # JSON blob
    places_data = Column(Text, nullable=True)      # JSON blob
    full_response = Column(Text, nullable=True)    # complete agent result JSON
    created_at = Column(DateTime, default=datetime.utcnow)


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Safe migration: add full_response column if upgrading from older schema
        try:
            await conn.execute(
                __import__("sqlalchemy").text(
                    "ALTER TABLE messages ADD COLUMN full_response TEXT"
                )
            )
        except Exception:
            pass  # Column already exists — fine


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
