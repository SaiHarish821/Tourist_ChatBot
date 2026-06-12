"""
agents/memory_agent.py – manages conversation history in SQLite
"""
import json
import logging
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import Conversation, Message

logger = logging.getLogger(__name__)


async def get_or_create_conversation(
    db: AsyncSession,
    conversation_id: Optional[str],
    first_message: str,
) -> str:
    """Return existing or new conversation id."""
    if conversation_id:
        result = await db.execute(
            select(Conversation).where(Conversation.id == conversation_id)
        )
        existing = result.scalar_one_or_none()
        if existing:
            return conversation_id

    new_id = str(uuid.uuid4())
    title = first_message[:60] + ("…" if len(first_message) > 60 else "")
    conv = Conversation(id=new_id, title=title, created_at=datetime.utcnow())
    db.add(conv)
    await db.commit()
    return new_id


async def save_message(
    db: AsyncSession,
    conversation_id: str,
    role: str,
    content: str,
    map_data: Optional[Dict] = None,
    places_data: Optional[List] = None,
    full_response: Optional[Dict] = None,
):
    msg = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
        map_data=json.dumps(map_data) if map_data else None,
        places_data=json.dumps(places_data) if places_data else None,
        full_response=json.dumps(full_response) if full_response else None,
        created_at=datetime.utcnow(),
    )
    db.add(msg)
    await db.commit()


async def get_conversation_history(
    db: AsyncSession,
    conversation_id: str,
    limit: int = 20,
) -> List[Dict[str, str]]:
    """Return last N messages as role/content dicts (for LLM context).
    For assistant messages, also includes full_response so downstream agents
    can extract structured data (e.g. destination, trip length) from prior turns."""
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
    )
    messages = result.scalars().all()
    tail = messages[-limit:]
    out = []
    for m in tail:
        entry: Dict[str, Any] = {"role": m.role, "content": m.content}
        if m.role == "assistant" and m.full_response:
            try:
                entry["full_response"] = json.loads(m.full_response)
            except Exception:
                pass
        out.append(entry)
    return out


async def get_conversation_messages(
    db: AsyncSession,
    conversation_id: str,
) -> List[Dict[str, Any]]:
    """Return all messages with full stored response data for UI replay."""
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
    )
    messages = result.scalars().all()
    out = []
    for m in messages:
        entry: Dict[str, Any] = {
            "role": m.role,
            "content": m.content,
            "created_at": m.created_at.isoformat() if m.created_at else "",
        }
        if m.full_response:
            try:
                entry["full_response"] = json.loads(m.full_response)
            except Exception:
                entry["full_response"] = None
        else:
            # Reconstruct partial response from legacy columns for old rows
            partial: Dict[str, Any] = {"message": m.content}
            if m.map_data:
                try:
                    partial["map_preview"] = json.loads(m.map_data)
                except Exception:
                    pass
            if m.places_data:
                try:
                    partial["places"] = json.loads(m.places_data)
                except Exception:
                    pass
            entry["full_response"] = partial if m.role == "assistant" else None
        out.append(entry)
    return out


async def delete_conversation(db: AsyncSession, conversation_id: str) -> bool:
    """Delete a conversation and all its messages. Returns True if found and deleted."""
    from sqlalchemy import delete as sql_delete

    result = await db.execute(
        select(Conversation).where(Conversation.id == conversation_id)
    )
    conv = result.scalar_one_or_none()
    if not conv:
        return False

    await db.execute(sql_delete(Message).where(Message.conversation_id == conversation_id))
    await db.execute(sql_delete(Conversation).where(Conversation.id == conversation_id))
    await db.commit()
    return True


async def list_conversations(db: AsyncSession) -> List[Dict[str, Any]]:
    result = await db.execute(
        select(Conversation).order_by(Conversation.created_at.desc()).limit(30)
    )
    convs = result.scalars().all()
    return [
        {
            "id": c.id,
            "title": c.title,
            "created_at": c.created_at.isoformat() if c.created_at else "",
        }
        for c in convs
    ]