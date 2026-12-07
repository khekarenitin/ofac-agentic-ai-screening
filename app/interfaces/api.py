
"""HTTP API for the OFAC sanctions screening application.

Run:
    uvicorn app.interfaces.api:app --reload

Swagger:
    http://127.0.0.1:8000/docs
"""

import logging
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.application.screening.review import ReviewError
from app.application.screening.service import ScreeningService
from app.domain.screening.models import CaseStatus, ReviewAction
from app.infrastructure.agent.llm_client import describe_mode, get_client
from app.interfaces.watchlist_tool import StudioWatchlistTool

logger = logging.getLogger(__name__)


class Party(BaseModel):
    role: str = "party"
    name: str = Field(min_length=1)
    country: str = ""
    type: str = "individual"


class PaymentIn(BaseModel):
    payment_id: str = Field(min_length=1)
    amount: float = Field(gt=0)
    currency: str = "USD"
    parties: List[Party] = Field(min_length=1)


class ReviewIn(BaseModel):
    action: ReviewAction
    reviewer: str = Field(min_length=1)
    reason: str = Field(min_length=1)


def dump_model(model) -> dict:
    """Support both Pydantic v1 and v2."""
    return (
        model.model_dump()
        if hasattr(model, "model_dump")
        else model.dict()
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize shared application dependencies."""

    logger.info("FastAPI application startup initiated")

    client, mode = get_client()

    app.state.client = client
    app.state.mode = mode
    app.state.service = ScreeningService(client=client)
    app.state.mcp_tool = StudioWatchlistTool()

    logger.info("%s", describe_mode(mode))
    logger.info("FastAPI application startup completed")

    try:
        yield
    finally:
        logger.info("FastAPI application shutdown initiated")

        # MCP connections are scoped to individual tool invocations.
        # The MCP server manages its own database pool lifecycle.

        logger.info("FastAPI application shutdown completed")


app = FastAPI(
    title="Sanctions Screening Agent",
    description="OFAC sanctions screening API",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "mode": app.state.mode,
    }


@app.post("/screen")
async def screen(payment: PaymentIn):
    """Screen all parties of a payment."""

    data = dump_model(payment)

    try:
        result = await app.state.service.submit_payment(
            data,
            app.state.mcp_tool,
        )

        return result

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        logger.exception("Payment screening API request failed")

        raise HTTPException(
            status_code=500,
            detail="Payment screening failed",
        ) from exc


@app.get("/cases")
async def list_cases(status: Optional[CaseStatus] = None):
    return app.state.service.list_cases(
        status.value if status else None
    )


@app.get("/cases/{case_id}")
async def get_case(case_id: str):
    case = app.state.service.get_case(case_id)

    if case is None:
        raise HTTPException(
            status_code=404,
            detail="Case not found",
        )

    return case


@app.post("/cases/{case_id}/review")
async def review_case(case_id: str, body: ReviewIn):
    try:
        return app.state.service.review(
            case_id,
            body.action,
            body.reviewer,
            body.reason,
        )

    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail="Case not found",
        ) from exc

    except ReviewError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        ) from exc


@app.get("/cases/{case_id}/audit")
async def case_audit(case_id: str):
    service = app.state.service

    if service.get_case(case_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Case not found",
        )

    return service.audit.read_case(case_id)
