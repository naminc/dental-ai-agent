import json
import asyncio
import logging
from typing import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import iterate_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from src.agent.chatbot import DentalChatbot
from src.database.database import get_db
from src.auth.utils import get_current_user

from src.chat.schemas import ChatRequest
from src.chat import repository
from src.chat.dependencies import get_chatbot

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("")
async def chat(
    request: ChatRequest,
    current_user=Depends(get_current_user),
    chatbot: DentalChatbot = Depends(get_chatbot),
):
    user_id = current_user.id
    session_id = request.session_id
    user_question = request.user_question
    history = [m.model_dump() for m in request.chat_history]

    logger.info(
        "[CHAT] user_id=%s | session=%s | question=%s",
        user_id, session_id, user_question[:120],
    )

    # Lưu user message vào database
    try:
        await asyncio.to_thread(
            repository.save_message_in_new_session,
            session_id, user_id, "user", user_question,
        )
    except PermissionError:
        raise HTTPException(status_code=403, detail="Không có quyền truy cập cuộc hội thoại")
    except Exception:
        logger.exception("Lỗi lưu câu hỏi (session=%s)", session_id)
        raise HTTPException(status_code=503, detail="Không thể lưu câu hỏi")

    async def stream() -> AsyncIterator[bytes]:
        full_answer = ""
        sources: list = []
        rewritten_query = ""

        try:
            sync_gen = chatbot.answer_stream(
                user_question=user_question,
                chat_history=history,
            )

            # Lặp qua từng item trong sync generator và stream ra
            async for item in iterate_in_threadpool(sync_gen):
                if isinstance(item, str):
                    full_answer += item
                    yield f"data: {json.dumps({'token': item}, ensure_ascii=False)}\n\n".encode("utf-8")
                    await asyncio.sleep(0.01)
                elif isinstance(item, dict):
                    sources = item.get("sources", [])
                    rewritten_query = item.get("rewritten_query", "")

            try:
                await asyncio.to_thread(
                    repository.save_message_in_new_session,
                    session_id, user_id, "assistant", full_answer, sources, rewritten_query,
                )
            except Exception:
                logger.exception("Lỗi lưu câu trả lời (session=%s)", session_id)
                yield f"data: {json.dumps({'error': 'Không thể lưu câu trả lời. Vui lòng thử lại.'}, ensure_ascii=False)}\n\n".encode("utf-8")
                return

            yield f"data: {json.dumps({'done': True, 'sources': sources, 'rewritten_query': rewritten_query}, ensure_ascii=False)}\n\n".encode("utf-8")

        except asyncio.CancelledError:
            logger.info("Client đã ngắt kết nối stream (session=%s)", session_id)
            raise
        except Exception as e:
            logger.exception("Lỗi stream: %s", e)
            yield f"data: {json.dumps({'error': 'Lỗi trong quá trình tạo câu trả lời'}, ensure_ascii=False)}\n\n".encode("utf-8")

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# Lấy danh sách sessions
@router.get("/sessions")
def get_sessions(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return repository.list_sessions(db, current_user.id)


@router.get("/sessions/{session_id}/messages")
def get_messages(
    session_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    messages = repository.list_messages(db, session_id, current_user.id)
    if messages is None:
        raise HTTPException(status_code=404)
    return messages


@router.delete("/sessions/{session_id}")
def delete_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    try:
        deleted = repository.delete_session(db, session_id, current_user.id)
    except Exception as exc:
        logger.exception("Lỗi xóa cuộc hội thoại")
        raise HTTPException(status_code=500, detail=f"Lỗi khi xóa: {exc}")
    if not deleted:
        raise HTTPException(status_code=404, detail="Không tìm thấy cuộc hội thoại để xóa")
    return {"message": "Đã xóa cuộc hội thoại thành công"}


@router.delete("/sessions")
def clear_all_sessions(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    try:
        repository.clear_sessions(db, current_user.id)
    except Exception as exc:
        logger.exception("Lỗi dọn dẹp lịch sử")
        raise HTTPException(status_code=500, detail=f"Lỗi khi dọn dẹp lịch sử: {exc}")
    return {"message": "Đã xóa toàn bộ lịch sử thành công"}
