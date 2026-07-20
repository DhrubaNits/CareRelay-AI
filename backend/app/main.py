from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.transfers import router as transfers_router
from app.api.agent import router as agent_router
from app.config import load_settings

app = FastAPI(
    title="CareRelay AI Backend",
    description="Synthetic hospital transfer coordination simulator.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(load_settings().frontend_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "healthy", "service": "carerelay-api"}


app.include_router(transfers_router)
app.include_router(agent_router)
