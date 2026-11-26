import json
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StringConstraints
from redis.exceptions import RedisError
from typing import Annotated

from utils.mock_llm import ask as llm_ask
from .auth import verify_api_key
from .config import settings
from .cost_guard import INPUT_PRICE, NANO_USD, OUTPUT_PRICE, check_budget, record_cost, tokens
from .rate_limiter import check_rate_limit
from .redis_client import r, redis_healthy

logger = logging.getLogger("day14.agent")
logger.setLevel(settings.log_level)
logger.addHandler(logging.StreamHandler())
logger.propagate = False


def log(event: str, **fields) -> None:
    logger.info(json.dumps({"ts": datetime.now(timezone.utc).isoformat(),
                            "event": event, "environment": settings.environment, **fields}))


@asynccontextmanager
async def lifespan(app: FastAPI):
    log("startup")
    try:
        yield
    finally:
        r.close()
        log("shutdown")


app = FastAPI(title="Production AI Agent", lifespan=lifespan)


class AskRequest(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


@app.middleware("http")
async def log_request(request: Request, call_next):
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = request.scope.get("route")
        log("request", method=request.method, route=route.path if route else "unmatched",
            status=status, ms=round((time.perf_counter() - start) * 1000, 1))


@app.exception_handler(RedisError)
async def redis_unavailable(request: Request, exc: RedisError):
    return JSONResponse({"detail": "State store unavailable"}, status_code=503)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    if not redis_healthy() or not settings.agent_api_key:
        raise HTTPException(503, "Agent is not ready")
    return {"ready": True}


@app.post("/ask")
def ask(body: AskRequest, key: str = Depends(verify_api_key)):
    check_rate_limit(key)
    reservation = check_budget(body.question)
    try:
        answer = llm_ask(body.question)
    except Exception:
        record_cost(reservation, 0)
        raise
    actual = tokens(body.question) * INPUT_PRICE + tokens(answer) * OUTPUT_PRICE
    record_cost(reservation, actual)
    return {"question": body.question, "answer": answer, "cost_usd": actual / NANO_USD}
