from fastapi import FastAPI
from dotenv import load_dotenv
load_dotenv()
from contextlib import asynccontextmanager
from auto_quotation.router import router as auto_quotation_router
from file_upload.router import router as file_upload_router
from webhook.router import router as webhook_router
app = FastAPI()

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("START")
    yield
    print("END")


# Route to upload, process, and display images
app.include_router(auto_quotation_router)
app.include_router(webhook_router)
app.include_router(file_upload_router)
# Health check
@app.get("/healthcheck/")
async def healthcheck():
    return {"status": "Server is running"}
