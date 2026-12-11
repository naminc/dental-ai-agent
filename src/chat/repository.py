"""Persistence operations for chat sessions and messages."""

import json

from sqlalchemy.orm import Session

from src.database import models
from src.database.database import SessionLocal


def save_message(
    db: Session,
    session_id: str,
    user_id: int,
    role: str,
    content: str,
    sources: list | None = None,
    rewritten_query: str | None = None,
) -> None:
    try:
        chat_session = db.query(models.ChatSession).filter(models.ChatSession.id == session_id).first()
        if chat_session is None:
            db.add(models.ChatSession(
                id=session_id,
                user_id=user_id,
                title=content[:50] + "..." if len(content) > 50 else content,
            ))
            db.flush()
        elif chat_session.user_id != user_id:
            raise PermissionError("Session does not belong to the current user")

        db.add(models.Message(
            session_id=session_id,
            role=role,
            content=content,
            sources=json.dumps(sources, ensure_ascii=False) if sources else None,
            rewritten_query=rewritten_query,
        ))
        db.commit()
    except Exception:
        db.rollback()
        raise


def save_message_in_new_session(
    session_id: str,
    user_id: int,
    role: str,
    content: str,
    sources: list | None = None,
    rewritten_query: str | None = None,
) -> None:
    """Use a short lived DB session instead of holding one during LLM streaming."""
    db = SessionLocal()
    try:
        save_message(db, session_id, user_id, role, content, sources, rewritten_query)
    finally:
        db.close()


def list_sessions(db: Session, user_id: int):
    return (
        db.query(models.ChatSession)
        .filter(models.ChatSession.user_id == user_id)
        .order_by(models.ChatSession.updated_at.desc())
        .all()
    )


def list_messages(db: Session, session_id: str, user_id: int) -> list[dict] | None:
    chat_session = (
        db.query(models.ChatSession)
        .filter(models.ChatSession.id == session_id, models.ChatSession.user_id == user_id)
        .first()
    )
    if chat_session is None:
        return None
    messages = (
        db.query(models.Message)
        .filter(models.Message.session_id == session_id)
        .order_by(models.Message.created_at.asc())
        .all()
    )
    return [
        {
            "role": message.role,
            "content": message.content,
            "sources": json.loads(message.sources) if message.sources else None,
        }
        for message in messages
    ]


def delete_session(db: Session, session_id: str, user_id: int) -> bool:
    chat_session = (
        db.query(models.ChatSession)
        .filter(models.ChatSession.id == session_id, models.ChatSession.user_id == user_id)
        .first()
    )
    if chat_session is None:
        return False
    try:
        db.query(models.Message).filter(models.Message.session_id == session_id).delete()
        db.delete(chat_session)
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise


def clear_sessions(db: Session, user_id: int) -> None:
    try:
        session_ids = [
            row[0] for row in db.query(models.ChatSession.id)
            .filter(models.ChatSession.user_id == user_id).all()
        ]
        db.query(models.Message).filter(models.Message.session_id.in_(session_ids)).delete(synchronize_session=False)
        db.query(models.ChatSession).filter(models.ChatSession.user_id == user_id).delete(synchronize_session=False)
        db.commit()
    except Exception:
        db.rollback()
        raise
