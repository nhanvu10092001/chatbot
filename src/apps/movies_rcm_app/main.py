from fastapi import FastAPI
from contextlib import asynccontextmanager
from rcm_trending.router import router as trending_router
from user_input.router import router as user_input_router
from rcm_user_based.router import router as rcm_user_based_router

app = FastAPI()
# Route to upload, process, and display images
app.include_router(trending_router)
app.include_router(user_input_router)
app.include_router(rcm_user_based_router)


# Health check
@app.get("/healthcheck/")
async def healthcheck():
    return {"status": "Server is running"}
