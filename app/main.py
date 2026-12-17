"""FastAPI boundary, authentication, validation, and safe tool execution."""
import hmac
import logging
import os
import uuid

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from app.data import lookup
from app.routing import route

app = FastAPI(title="Business Data Assistant", version="0.1.0")
logger = logging.getLogger("uvicorn.error")


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@app.get("/health")
def health():
    return {"status": "ok", "router": os.getenv("ROUTER_MODE", "demo")}


@app.post("/ask")
def ask(request: Question, authorization: str | None = Header(default=None)):
    expected = os.getenv("BUSINESS_API_TOKEN")
    if not expected:
        raise HTTPException(503, "Set BUSINESS_API_TOKEN on the server")
    supplied = authorization or ""
    if not hmac.compare_digest(supplied.encode(), f"Bearer {expected}".encode()):
        raise HTTPException(401, "Invalid access token")

    request_id = str(uuid.uuid4())
    try:
        intent = route(request.question)
    except Exception:
        logger.warning("request_id=%s status=router_error", request_id)
        raise HTTPException(502, "The intent router is unavailable") from None

    if intent.tool == "unsupported":
        logger.info("request_id=%s status=unsupported", request_id)
        raise HTTPException(422, "Supported: stock by SKU, debt by customer ID, summary")

    try:
        data = lookup(intent.tool, intent.identifier)
    except LookupError:
        logger.info("request_id=%s tool=%s status=not_found", request_id, intent.tool)
        raise HTTPException(404, "Record not found") from None

    if intent.tool == "stock":
        answer = f"{data['name']} ({data['sku']}): остаток {data['stock']} шт."
    elif intent.tool == "debt":
        answer = f"{data['name']} ({data['customer_id']}): задолженность {data['debt_rub']:,} ₽."
    else:
        answer = f"Всего товара: {data['total_units']} шт.; задолженность: {data['total_debt_rub']:,} ₽."
    logger.info("request_id=%s tool=%s status=ok", request_id, intent.tool)
    return {"request_id": request_id, "tool": intent.tool, "answer": answer, "data": data}
