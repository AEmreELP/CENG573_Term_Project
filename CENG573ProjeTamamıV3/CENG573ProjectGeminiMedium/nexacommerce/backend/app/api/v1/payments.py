from typing import Optional
from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_current_user, get_request_meta
from app.core.exceptions import AppError
from app.integrations.stripe_gateway import payment_gateway
from app.models.finance import Payment
from app.models.iam import User
from app.schemas.commerce import (
    PaymentCheckoutRequest,
    PaymentOut,
    PaymentSimulationActionRequest,
)
from app.services.payment_service import (
    initiate_payment_checkout,
    process_stripe_webhook,
    record_payment_failure,
    serialize_payment,
    settle_verified_payment,
)

router = APIRouter(prefix="/payments", tags=["Payments"])


def _get_accessible_payment(db: Session, payment_id: int, user: User) -> Payment:
    payment = db.query(Payment).filter(Payment.id == payment_id).first()
    if payment is None:
        raise AppError(404, "payment_not_found", "Payment record not found.")
    is_staff = bool({"admin", "super_admin"}.intersection(user.role_names))
    if not is_staff and payment.user_id != user.id:
        raise AppError(403, "forbidden_payment_access", "You do not have permission to view this payment.")
    return payment


def _assert_interactive_mock_allowed(payment: Payment) -> None:
    settings = get_settings()
    if (settings.APP_ENV or "").lower() not in {"development", "testing"} or payment_gateway.is_live_stripe_test_mode:
        raise AppError(
            403,
            "sandbox_simulation_disabled",
            "Interactive sandbox payment simulation is disabled outside local mock mode.",
        )
    if payment.provider != "stripe_mock_sandbox":
        raise AppError(
            403,
            "provider_requires_webhook",
            "Non-mock payment providers can only be updated via verified provider webhooks.",
        )


@router.post("/checkout", response_model=PaymentOut, status_code=status.HTTP_201_CREATED)
def checkout_payment_endpoint(
    payload: PaymentCheckoutRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    return initiate_payment_checkout(db, user=current_user, payload=payload, request_id=req_id, ip_address=ip)


@router.get("/{payment_id}", response_model=PaymentOut)
def get_payment_status_endpoint(
    payment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    payment = _get_accessible_payment(db, payment_id, current_user)
    return serialize_payment(db, payment)


@router.post("/{payment_id}/confirm", response_model=PaymentOut)
def confirm_sandbox_payment_endpoint(
    payment_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    payment = _get_accessible_payment(db, payment_id, current_user)
    _assert_interactive_mock_allowed(payment)
    return settle_verified_payment(
        db,
        payment=payment,
        actor=current_user,
        verification_source="sandbox_interactive",
        request_id=req_id,
        ip_address=ip,
    )


@router.post("/{payment_id}/fail", response_model=PaymentOut)
def fail_sandbox_payment_endpoint(
    payment_id: int,
    request: Request,
    payload: Optional[PaymentSimulationActionRequest] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    payment = _get_accessible_payment(db, payment_id, current_user)
    _assert_interactive_mock_allowed(payment)
    reason = (payload.reason if payload and payload.reason else None) or "Sandbox simulated card decline"
    return record_payment_failure(
        db,
        payment=payment,
        reason=reason,
        actor=current_user,
        request_id=req_id,
        ip_address=ip,
    )


@router.post("/webhook")
async def stripe_webhook_endpoint(
    request: Request,
    stripe_signature: Optional[str] = Header(default=None, alias="Stripe-Signature"),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    raw_body = await request.body()
    return process_stripe_webhook(
        db,
        payload_bytes=raw_body,
        signature_header=stripe_signature,
        request_id=req_id,
        ip_address=ip,
    )
