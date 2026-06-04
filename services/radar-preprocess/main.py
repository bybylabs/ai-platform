import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routers import preprocess, process_types

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="Radar Preprocess Service", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(preprocess.router)
app.include_router(process_types.router)


@app.get("/api/health")
async def health():
    return {"code": 0, "message": "success", "data": {"status": "ok", "service": "radar-preprocess"}}
