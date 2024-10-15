from fastapi import FastAPI
from app.img_upload.router import router as upload_router
# from img_display.router import router as display_router

app = FastAPI()

# Route to upload, process, and display images
app.include_router(upload_router)
# app.include_router(display_router)

# Health check
@app.get("/healthcheck/")
async def healthcheck():
    return {"status": "Server is running"}


