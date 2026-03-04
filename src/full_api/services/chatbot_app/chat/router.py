from fastapi import APIRouter, HTTPException, status, Request, Depends, File, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from .schemas import (
    ChatRequest,
    StreamChunk,
    CreateThreadRequest,
    ThreadResponse,
    ChatMessageHistory,
)
from .agent import chat_agent
from .models import ThreadFile
from .thread_manager import thread_manager
from database import get_db
from auth.utils import gettoken, get_user_from_token
from misc import s3_client
from const import FS_BUCKET, S3_FILE_ROOT_PATH
from logs import logger

import json
import uuid
import os
from typing import AsyncGenerator, List


router = APIRouter(prefix="/chatbot", tags=["CHATBOT"])

ALLOWED_FILE_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-excel",
    "text/plain",
    "text/csv",
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
}


@router.post("/chat/stream")
async def stream_chat(
    chat_request: ChatRequest,
    request: Request,
    db_session: Session = Depends(get_db),
):
    """Stream chat responses using LangGraph with SSE"""

    try:
        token = gettoken(request)
        current_user = get_user_from_token(token, db_session)
        user_id = str(current_user.id)

        logger.info(f"Stream chat request from user {user_id}")
        thread_id = chat_request.thread_id

        # If no thread_id provided, create a new thread
        if not thread_id:
            logger.info(f"Creating new thread for user {user_id}")
            thread_id = await thread_manager.create_thread(user_id, db_session)
            logger.info(f"New thread created: {thread_id}")

        # Store user message
        logger.debug(f"Storing user message in thread {thread_id}")
        await thread_manager.add_message(thread_id, "user", chat_request.message, db_session)

        async def generate_stream() -> AsyncGenerator[str, None]:
            assistant_response = ""
            try:
                config = {
                    "configurable": {
                        "thread_id": thread_id,
                        "user_id": user_id,
                    },
                    "run_name": f"chat_{thread_id}",
                }

                async for chunk in chat_agent.stream_chat(
                    message=chat_request.message,
                    thread_id=thread_id,
                    config=config,
                ):
                    logger.debug(f"Received chunk type: {chunk['type']}")
                    if chunk["type"] == "content":
                        assistant_response += chunk["content"]

                    chunk_data = StreamChunk(
                        type=chunk["type"],
                        content=chunk["content"],
                        thread_id=chunk["thread_id"],
                        metadata=chunk.get("metadata"),
                    )

                    sse_data = f"data: {chunk_data.model_dump_json()}\n\n"
                    yield sse_data

                # Store assistant response
                if assistant_response:
                    logger.debug(f"Storing assistant response in thread {thread_id}")
                    from database import SessionLocal
                    store_db = SessionLocal()
                    try:
                        await thread_manager.add_message(
                            thread_id, "assistant", assistant_response, store_db
                        )
                    finally:
                        store_db.close()
                    logger.info(f"Chat response completed for user {user_id}, thread {thread_id}")

                # Send end signal
                end_chunk = StreamChunk(
                    type="end", content="", thread_id=thread_id
                )
                yield f"data: {end_chunk.model_dump_json()}\n\n"

            except Exception as e:
                logger.error(f"Error in chat stream for user {user_id}: {e}")
                error_chunk = StreamChunk(
                    type="error",
                    content=f"An error occurred: {str(e)}",
                    thread_id=thread_id,
                )
                yield f"data: {error_chunk.model_dump_json()}\n\n"

        return StreamingResponse(
            generate_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Headers": "*",
            },
        )

    except Exception as e:
        logger.error(f"Chat service error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Chat service error: {str(e)}",
        )


@router.post("/threads", response_model=dict)
async def create_thread(
    req: CreateThreadRequest,
    request: Request,
    db_session: Session = Depends(get_db),
):
    """Create a new chat thread"""
    try:
        token = gettoken(request)
        current_user = get_user_from_token(token, db_session)
        user_id = str(current_user.id)

        thread_id = await thread_manager.create_thread(user_id, db_session, req.title)
        return {"thread_id": thread_id, "message": "Thread created successfully"}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create thread: {str(e)}",
        )


@router.get("/threads", response_model=List[ThreadResponse])
async def get_user_threads(
    request: Request,
    db_session: Session = Depends(get_db),
):
    """Get all threads for the current user"""
    try:
        token = gettoken(request)
        current_user = get_user_from_token(token, db_session)
        user_id = str(current_user.id)

        return await thread_manager.get_user_threads(user_id, db_session)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch threads: {str(e)}",
        )


@router.get("/threads/{thread_id}/messages", response_model=List[ChatMessageHistory])
async def get_thread_messages(
    thread_id: str,
    request: Request,
    db_session: Session = Depends(get_db),
):
    """Get all messages in a specific thread"""
    try:
        token = gettoken(request)
        current_user = get_user_from_token(token, db_session)
        user_id = str(current_user.id)

        return await thread_manager.get_thread_messages(thread_id, user_id, db_session)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch messages: {str(e)}",
        )


@router.delete("/threads/{thread_id}")
async def delete_thread(
    thread_id: str,
    request: Request,
    db_session: Session = Depends(get_db),
):
    """Delete a chat thread"""
    try:
        token = gettoken(request)
        current_user = get_user_from_token(token, db_session)
        user_id = str(current_user.id)

        success = await thread_manager.delete_thread(thread_id, user_id, db_session)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Thread not found or access denied",
            )
        return {"message": "Thread deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete thread: {str(e)}",
        )


# ==================== Thread File Upload ====================


@router.post("/threads/{thread_id}/files")
async def upload_thread_file(
    thread_id: str,
    request: Request,
    file: UploadFile = File(...),
    db_session: Session = Depends(get_db),
):
    """Upload a file to a specific thread. Saves to S3 and PostgreSQL."""
    token = gettoken(request)
    current_user = get_user_from_token(token, db_session)
    user_id = str(current_user.id)

    # Verify thread access
    if not await thread_manager.verify_thread_access(thread_id, user_id, db_session):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Thread not found or access denied",
        )

    if file.content_type not in ALLOWED_FILE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"File type '{file.content_type}' not allowed. Accepted: PDF, Excel, Text, CSV, Images.",
        )

    file_id = str(uuid.uuid4())
    s3_path = os.path.join(S3_FILE_ROOT_PATH, "chat_files", thread_id, file_id)

    try:
        # Upload to S3
        metadata = {
            "Content-Type": file.content_type or "application/octet-stream",
            "thread_id": thread_id,
            "user_id": user_id,
        }
        s3_client.upload_fileobj(
            file.file, FS_BUCKET, s3_path, ExtraArgs={"Metadata": metadata}
        )

        # Save to DB
        record = ThreadFile(
            thread_id=thread_id,
            user_id=user_id,
            file_id=file_id,
            file_name=file.filename,
            file_type=file.content_type,
            s3_path=s3_path,
        )
        db_session.add(record)
        db_session.commit()

        logger.info(f"File '{file.filename}' uploaded to thread {thread_id} by user {user_id}")

        return {
            "file_id": file_id,
            "file_name": file.filename,
            "file_type": file.content_type,
            "thread_id": thread_id,
            "message": "File uploaded successfully",
        }

    except Exception as e:
        db_session.rollback()
        logger.error(f"Failed to upload file to thread {thread_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to upload file: {str(e)}",
        )


@router.get("/threads/{thread_id}/files")
async def list_thread_files(
    thread_id: str,
    request: Request,
    db_session: Session = Depends(get_db),
):
    """List all files in a specific thread"""
    token = gettoken(request)
    current_user = get_user_from_token(token, db_session)
    user_id = str(current_user.id)

    # Verify thread access
    if not await thread_manager.verify_thread_access(thread_id, user_id, db_session):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Thread not found or access denied",
        )

    files = (
        db_session.query(ThreadFile)
        .filter(ThreadFile.thread_id == thread_id)
        .order_by(ThreadFile.created_at.desc())
        .all()
    )

    return [
        {
            "file_id": f.file_id,
            "file_name": f.file_name,
            "file_type": f.file_type,
            "created_at": f.created_at.isoformat() if f.created_at else None,
        }
        for f in files
    ]


@router.get("/chat/health")
async def chatbot_health():
    """Health check for chatbot service"""
    return {
        "status": "healthy",
        "service": " Chatbot",
        "features": ["streaming", "threads", "file_upload"],
    }
