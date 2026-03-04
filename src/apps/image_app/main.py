
from fastapi import FastAPI
from contextlib import asynccontextmanager
from img_upload.router import router as upload_router
from img_blurring.router import router as blur_router
from img_ocr.router import router as ocr_router
from webhook.router import router as webhook_router
from hybrid_ocr.router import router as hybrid_router
from hybrid_ocr.section_kie_router import router as section_kie_router
from hybrid_ocr.ocr_only_router import router as ocr_only_router
from pipeline.router import router as pipeline_router


app = FastAPI()

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("START")
    yield
    print("END")


# Route to upload, process, and display images
app.include_router(upload_router)
app.include_router(blur_router)
app.include_router(ocr_router)
app.include_router(webhook_router)
app.include_router(hybrid_router)
app.include_router(section_kie_router)
app.include_router(ocr_only_router)
app.include_router(pipeline_router)

# Health check
@app.get("/healthcheck/")
async def healthcheck():
    return {"status": "Server is running"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)