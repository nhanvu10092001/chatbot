from dotenv import load_dotenv
from fastapi import FastAPI

load_dotenv()
from contextlib import asynccontextmanager

from auto_quotation.router import router as auto_quotation_router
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

# Health check
@app.get("/healthcheck/")
async def healthcheck():
    return {"status": "Server is running"}
