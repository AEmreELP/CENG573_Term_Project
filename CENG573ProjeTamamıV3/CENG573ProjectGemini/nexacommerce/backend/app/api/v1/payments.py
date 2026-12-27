from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.orm import Session

from app.api.deps import RequestContext, get_current_user, get_db, get_request_context
from app.models.iam import User
from app.schemas.orders import (
    PaymentCheckoutRequest,
    PaymentResponse,
    PaymentSimulateActionRequest,
)
from app.services import payment_service

router = APIRouter(prefix="/payments", tags=["Payments & Webhooks"])


@router.post("/checkout", response_model=PaymentResponse, status_code=status.HTTP_201_CREATED)
def initialize_checkout(
    payload: PaymentCheckoutRequest,
    user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> PaymentResponse:
    """Initialize a Stripe test-mode or Mock Sandbox payment checkout session for an order."""
    return payment_service.initialize_checkout_payment(db, user, payload, ctx)


@router.get("/{payment_id}", response_model=PaymentResponse)
def get_payment(
    payment_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaymentResponse:
    """Retrieve payment status and transaction log."""
    return payment_service.get_payment_detail(db, payment_id, user)


@router.post("/{payment_id}/simulate", response_model=PaymentResponse)
def simulate_sandbox_payment(
    payment_id: int,
    payload: PaymentSimulateActionRequest,
    user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> PaymentResponse:
    """Complete, fail, or cancel a sandbox payment session in local test/evaluation mode."""
    return payment_service.simulate_sandbox_payment_action(db, payment_id, user, payload, ctx)


@router.post("/webhook")
async def stripe_or_sandbox_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Process and deduplicate Stripe or sandbox payment webhook events."""
    raw_body = await request.body()
    return payment_service.process_webhook_event(db, raw_body, stripe_signature)
