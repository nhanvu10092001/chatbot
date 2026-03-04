import uuid
import json
from typing import List, Optional, Dict, Any
from datetime import datetime
from sqlalchemy import text
from sqlalchemy.orm import Session

from .models import ChatThread, ChatMessage
from .schemas import ThreadResponse, ChatMessageHistory
from logs import logger


class ChatThreadManager:
    @staticmethod
    async def create_thread(user_id: str, db: Session, title: Optional[str] = None) -> str:
        """Create a new chat thread for a user"""
        thread_id = str(uuid.uuid4())
        thread_title = title or f"Chat {datetime.now().strftime('%Y-%m-%d %H:%M')}"

        logger.info(f"Creating new thread for user {user_id} with title '{thread_title}'")

        thread = ChatThread(
            thread_id=thread_id,
            user_id=user_id,
            title=thread_title,
            is_active=True,
        )

        try:
            db.add(thread)
            db.commit()
            logger.info(f"Successfully created thread {thread_id} for user {user_id}")
            return thread_id
        except Exception as e:
            db.rollback()
            logger.error(f"Failed to create thread for user {user_id}: {str(e)}")
            raise

    @staticmethod
    async def get_user_threads(user_id: str, db: Session) -> List[ThreadResponse]:
        """Get all active threads for a user"""
        logger.debug(f"Fetching threads for user {user_id}")

        query = text("""
        SELECT
            ct.thread_id,
            ct.title,
            ct.created_at,
            ct.updated_at,
            COUNT(cm.id) as message_count
        FROM chat_threads ct
        LEFT JOIN chat_messages cm ON ct.thread_id = cm.thread_id
        WHERE ct.user_id = :user_id AND ct.is_active = true
        GROUP BY ct.thread_id, ct.title, ct.created_at, ct.updated_at
        ORDER BY ct.updated_at DESC
        """)

        try:
            rows = db.execute(query, {"user_id": user_id}).fetchall()
            logger.info(f"Found {len(rows)} active threads for user {user_id}")

            return [
                ThreadResponse(
                    thread_id=row.thread_id,
                    title=row.title,
                    created_at=row.created_at,
                    message_count=row.message_count,
                )
                for row in rows
            ]
        except Exception as e:
            logger.error(f"Failed to fetch threads for user {user_id}: {str(e)}")
            raise

    @staticmethod
    async def get_thread_messages(
        thread_id: str, user_id: str, db: Session
    ) -> List[ChatMessageHistory]:
        """Get all messages in a thread for a specific user"""
        # Verify thread belongs to the user
        thread = (
            db.query(ChatThread)
            .filter(
                ChatThread.thread_id == thread_id,
                ChatThread.user_id == user_id,
                ChatThread.is_active == True,
            )
            .first()
        )

        if not thread:
            raise ValueError("Thread not found or access denied")

        messages = (
            db.query(ChatMessage)
            .filter(ChatMessage.thread_id == thread_id)
            .order_by(ChatMessage.created_at.asc())
            .all()
        )

        return [
            ChatMessageHistory(
                id=msg.id,
                role=msg.role,
                content=msg.content,
                created_at=msg.created_at,
                metadata=json.loads(msg.message_metadata)
                if msg.message_metadata
                else None,
            )
            for msg in messages
        ]

    @staticmethod
    async def add_message(
        thread_id: str,
        role: str,
        content: str,
        db: Session,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Add a message to a thread"""
        logger.debug(
            f"Adding {role} message to thread {thread_id}, content length: {len(content)}"
        )

        try:
            message = ChatMessage(
                thread_id=thread_id,
                role=role,
                content=content,
                message_metadata=json.dumps(metadata) if metadata else None,
            )

            db.add(message)

            # Update thread's updated_at timestamp
            thread = (
                db.query(ChatThread)
                .filter(ChatThread.thread_id == thread_id)
                .first()
            )
            if thread:
                thread.updated_at = datetime.now()
                db.commit()
                logger.debug(f"Successfully added {role} message to thread {thread_id}")
            else:
                db.rollback()
                logger.error(f"Thread {thread_id} not found when adding message")
                raise ValueError(f"Thread {thread_id} not found")
        except Exception as e:
            db.rollback()
            logger.error(f"Failed to add message to thread {thread_id}: {str(e)}")
            raise

    @staticmethod
    async def verify_thread_access(thread_id: str, user_id: str, db: Session) -> bool:
        """Verify if a user has access to a specific thread"""
        thread = (
            db.query(ChatThread)
            .filter(
                ChatThread.thread_id == thread_id,
                ChatThread.user_id == user_id,
                ChatThread.is_active == True,
            )
            .first()
        )
        return thread is not None

    @staticmethod
    async def delete_thread(thread_id: str, user_id: str, db: Session) -> bool:
        """Soft delete a thread (mark as inactive)"""
        if not await ChatThreadManager.verify_thread_access(thread_id, user_id, db):
            return False

        try:
            thread = (
                db.query(ChatThread)
                .filter(ChatThread.thread_id == thread_id)
                .first()
            )
            if thread:
                thread.is_active = False
                db.commit()
                return True
            return False
        except Exception:
            db.rollback()
            raise


thread_manager = ChatThreadManager()
