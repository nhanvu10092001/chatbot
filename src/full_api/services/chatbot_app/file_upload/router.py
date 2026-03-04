from uuid import uuid4
from fastapi import File, UploadFile, Request, Depends
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from .api_models import ALLOWED_FILE_TYPES
from .models import ChatUploadedFile
from misc import s3_client
from misc import mq_factory
from database import get_db
from auth.utils import gettoken, get_user_from_token
from const import (
    FILE_UPLOAD_CONSUMER_QUEUE,
    FS_BUCKET,
    S3_FILE_ROOT_PATH,
    HLG_VECTOR_DB_ID,
)
from logs import logger

router = APIRouter(prefix="/file_upload", tags=["AUTO_QUOTATION_CONTEXT"])
# Constants
producer = mq_factory.create_producer(queue_name=FILE_UPLOAD_CONSUMER_QUEUE)


@router.post("/gen/")
async def upload_file(
    request: Request,
    file: UploadFile = File(...),
    db_session: Session = Depends(get_db),
):
    """
    Upload a file to S3 and save metadata to PostgreSQL.

    Args:
    - file (UploadFile): The uploaded file

    Returns:
    - JSONResponse: The response with file_id and metadata

    Raises:
    - HTTPException: If the file type is not allowed
    """
    # Authenticate user
    token = gettoken(request)
    current_user = get_user_from_token(token, db_session)
    user_id = str(current_user.id)

    if file.content_type not in ALLOWED_FILE_TYPES:
        raise HTTPException(
            status_code=400, detail="Only PDF and Excel files are allowed."
        )
    file_id = str(uuid4())
    metadata = {
        "vector_db_id": HLG_VECTOR_DB_ID,
        "description": "This is a file uploaded for context of creating quotation",
    }

    s3_path = S3_FILE_ROOT_PATH + f"/{file_id}"
    s3_client.upload_fileobj(
        file.file, FS_BUCKET, s3_path, ExtraArgs={"Metadata": metadata}
    )
    file_type = file.content_type

    # Save file metadata to PostgreSQL
    record = ChatUploadedFile(
        file_id=file_id,
        user_id=user_id,
        file_name=file.filename,
        file_type=file_type,
        s3_path=s3_path,
    )
    db_session.add(record)
    db_session.commit()

    logger.info(
        f"upload file_id: {file_id} to s3 by user {user_id}\n"
        f" metadata: {metadata}\n name: {file.filename}\n s3_path: {s3_path}"
    )

    # Send to Kafka for processing
    producer.send(
        value={
            "s3_path": s3_path,
            "file_id": file_id,
            "file_type": file_type,
        }
    )

    return JSONResponse(
        content={
            "file_id": file_id,
            "file_name": file.filename,
            "message": "File uploaded and sent for processing",
        },
        status_code=200,
    )
