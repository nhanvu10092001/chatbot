from fastapi import APIRouter, File, UploadFile, Query, Request, Depends
from fastapi.responses import JSONResponse
import uuid
import os
from sqlalchemy.orm import Session

from misc import s3_client, mq_factory
from const import FS_BUCKET, S3_FILE_ROOT_PATH, UPLOAD_CONSUMER_QUEUE
from logs import logger
from database import get_db
from auth.utils import gettoken, get_user_from_token
from services.image_app.img_upload.models import UploadedFile

router = APIRouter(prefix="/io", tags=["IO"])


@router.post("/upload_file")
async def upload_image(
    request: Request,
    file: UploadFile = File(...),
    db_session: Session = Depends(get_db),
):
    """
    Uploads an image to S3, saves metadata (user_id, file_name, type) to PostgreSQL,
    and sends a message to the Kafka topic UPLOAD_CONSUMER_QUEUE.
    """
    # Authenticate user
    token = gettoken(request)
    current_user = get_user_from_token(token, db_session)
    user_id = str(current_user.id)

    image_id = str(uuid.uuid4())
    file_name = file.filename  # original file name from user
    metadata = {
        "Content-Type": file.content_type or "image/jpeg",
        "description": "Uploaded by user",
    }
    s3_path = os.path.join(S3_FILE_ROOT_PATH, image_id)
    s3_client.upload_fileobj(
        file.file, FS_BUCKET, s3_path, ExtraArgs={"Metadata": metadata}
    )
    logger.info(f"Image uploaded to S3: {s3_path}")

    # Save metadata to PostgreSQL
    record = UploadedFile(
        image_id=image_id,
        user_id=user_id,
        file_name=file_name,
        type="image",
        s3_path=s3_path,
    )
    db_session.add(record)
    db_session.commit()
    logger.info(f"Image metadata saved to DB: image_id={image_id}, user_id={user_id}, file_name={file_name}")

    # Send message to Kafka
    producer = mq_factory.create_producer(queue_name=UPLOAD_CONSUMER_QUEUE)
    producer.send(value={"s3_path": s3_path, "image_id": image_id})

    return JSONResponse(content={"image_id": image_id, "file_name": file_name}, status_code=200)


@router.get("/list_images")
async def list_images(
    request: Request,
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(20, ge=1, le=100, description="Max records to return"),
    db_session: Session = Depends(get_db),
):
    """
    List uploaded images for the authenticated user (filtered by user_id), with pagination.
    """
    # Authenticate user
    token = gettoken(request)
    current_user = get_user_from_token(token, db_session)
    user_id = str(current_user.id)

    total = db_session.query(UploadedFile).filter(UploadedFile.user_id == user_id).count()
    records = (
        db_session.query(UploadedFile)
        .filter(UploadedFile.user_id == user_id)
        .order_by(UploadedFile.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    images = [
        {
            "image_id": r.image_id,
            "file_name": r.file_name,
            "type": r.type,
            "s3_path": r.s3_path,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in records
    ]
    return JSONResponse(content={"total": total, "images": images}, status_code=200)
