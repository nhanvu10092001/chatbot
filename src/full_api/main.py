import os
import tempfile
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse
from fastapi.exceptions import HTTPException

# Chatbot app routers
from services.chatbot_app.auto_quotation.router import router as auto_quotation_router
from services.chatbot_app.file_upload.router import router as file_upload_router
from services.chatbot_app.webhook.router import router as chatbot_webhook_router
from services.chatbot_app.chat.router import router as chat_router
from services.chatbot_app.chat.agent import chat_agent

# Image app routers
from services.image_app.img_upload.router import router as upload_router
from services.image_app.img_blurring.router import router as blur_router
from services.image_app.img_ocr.router import router as ocr_router
from services.image_app.webhook.router import router as image_webhook_router

# Movies RCM app routers
# from services.movies_rcm_app.rcm_trending.router import router as trending_router
# from services.movies_rcm_app.user_input.router import router as user_input_router
# from services.movies_rcm_app.rcm_user_based.router import router as rcm_user_based_router

# Auth
from auth.router import router as auth_router

from logs import logger
from misc import s3_client
from const import AUTO_QUOTATION_BUCKET_PATH, FS_BUCKET, AUTO_QUOTATION_PORT, FASTAPI_HOST, FASTAPI_PORT

# CORS + JWT
from fastapi.middleware.cors import CORSMiddleware
from const import CORS_ORIGINS


@asynccontextmanager
async def lifespan(app):
    # Startup
    logger.info("Starting up chatbot agent")
    await chat_agent.setup()
    logger.info("Chatbot agent started successfully")
    yield
    # Shutdown
    logger.info("Shutting down chatbot agent")
    await chat_agent.shutdown()
    logger.info("Chatbot agent shutdown completed")


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==================== Auth Routes ====================
app.include_router(auth_router)


# ==================== Chatbot App Routes ====================
app.include_router(auto_quotation_router)
app.include_router(file_upload_router)
app.include_router(chatbot_webhook_router)
app.include_router(chat_router)

# ==================== Image App Routes ====================
app.include_router(upload_router)
app.include_router(blur_router)
app.include_router(ocr_router)
app.include_router(image_webhook_router)

# # ==================== Movies RCM App Routes ====================
# app.include_router(trending_router)
# app.include_router(user_input_router)
# app.include_router(rcm_user_based_router)


# ==================== Chatbot App Endpoints ====================
@app.get("/get_estimation_file")
async def get_estimation_file(
    url: str = Query(
        ..., description="Object key (path) in MinIO, e.g., Health_Reminder_Bot.xlsx"
    )
):
    """
    Get the estimation file from MinIO using the object key.
    """
    try:
        file_path = os.path.join(AUTO_QUOTATION_BUCKET_PATH, url)
        bucket_name = FS_BUCKET
        obj = s3_client.get_object(Bucket=bucket_name, Key=file_path)
        logger.info(f"Retrieved file from MinIO: {file_path}")
        file = obj["Body"].read()

        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx")
        temp_file.write(file)
        temp_file.close()

        return FileResponse(
            temp_file.name,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename=f"{os.path.splitext(url)[0]}.xlsx",
        )
    except s3_client.exceptions.NoSuchKey:
        logger.error(f"File not found in MinIO: {url}")
        raise HTTPException(status_code=404, detail="File not found")
    except Exception as e:
        logger.error(f"Error retrieving file: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error retrieving file: {str(e)}")


# ==================== Health Check ====================
@app.get("/healthcheck/")
async def healthcheck():
    return {"status": "Server is running"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host=FASTAPI_HOST, port=int(FASTAPI_PORT), reload=True)
