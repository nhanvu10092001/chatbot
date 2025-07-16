# from dotenv import load_dotenv

# load_dotenv()
import os
from const import AUTO_QUOTATION_PORT, AUTO_QUOTATION_BUCKET_PATH, FS_BUCKET
from fastapi import FastAPI, Query
from fastapi.responses import FileResponse
from fastapi.exceptions import HTTPException
import tempfile
from contextlib import asynccontextmanager
from auto_quotation.router import router as auto_quotation_router
from file_upload.router import router as file_upload_router
from webhook.router import router as webhook_router
from logs import logger
from misc import s3_client

app = FastAPI()

# @asynccontextmanager
# async def lifespan(app: FastAPI):
#     print("START")
#     yield
#     print("END")


# Route to upload, process, and display images
app.include_router(auto_quotation_router)
app.include_router(file_upload_router)
app.include_router(webhook_router)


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


# Health check
@app.get("/healthcheck/")
async def healthcheck():
    return {"status": "Server is running"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(AUTO_QUOTATION_PORT))
