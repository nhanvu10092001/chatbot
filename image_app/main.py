from fastapi import FastAPI
from contextlib import asynccontextmanager
from img_upload.router import router as upload_router
from img_blurring.router import router as blur_router
from img_ocr.router import router as ocr_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("START")
    yield
    print("END")


app = FastAPI()

# Route to upload, process, and display images
app.include_router(upload_router)
app.include_router(blur_router)
app.include_router(ocr_router)

# Health check
@app.get("/healthcheck/")
async def healthcheck():
    return {"status": "Server is running"}
