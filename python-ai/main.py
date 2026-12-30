"""Small async AI boundary. Provider calls are intentionally opt-in via environment variables."""
from datetime import date
from typing import Any
from fastapi import FastAPI, File, UploadFile
from pydantic import BaseModel

app = FastAPI(title="Medisoft AI", version="0.1.0")

class SubstituteRequest(BaseModel):
    salt_composition: str
    exclude_brand: str | None = None

class AskRequest(BaseModel):
    question: str

@app.get("/health")
async def health() -> dict[str, Any]:
    return {"ok": True, "service": "medisoft-ai", "date": date.today().isoformat()}

@app.post("/ai/parse-invoice")
async def parse_invoice(file: UploadFile = File(...)) -> dict[str, Any]:
    data = await file.read(8 * 1024 * 1024)
    return {"status": "review_required", "filename": file.filename, "bytes_received": len(data), "items": [], "message": "Vision provider is not configured; no invoice data was inferred."}

@app.post("/ai/substitutes")
async def substitutes(request: SubstituteRequest) -> dict[str, Any]:
    return {"salt_composition": request.salt_composition, "matches": [], "message": "Connect the inventory database to enable exact-salt matching."}

@app.post("/ai/check-cart")
async def check_cart(payload: dict[str, Any]) -> dict[str, Any]:
    salts = [str(item.get("salt_composition", "")).strip().casefold() for item in payload.get("items", [])]
    duplicates = sorted({salt for salt in salts if salt and salts.count(salt) > 1})
    return {"duplicate_salts": duplicates, "severe_interactions": [], "requires_review": bool(duplicates)}

@app.post("/ai/ask")
async def ask(request: AskRequest) -> dict[str, Any]:
    return {"question": request.question, "sql": None, "read_only": True, "message": "Natural-language SQL provider is not configured."}
