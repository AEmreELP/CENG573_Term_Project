from decimal import Decimal
import math
from typing import Annotated, Generic, Optional, TypeVar
from email_validator import EmailNotValidError, validate_email
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

T = TypeVar("T")


def _validate_email_str(value: str) -> str:
    cleaned = (value or "").strip()
    probe = cleaned[:-6] + ".test" if cleaned.lower().endswith(".local") else cleaned
    try:
        info = validate_email(
            probe,
            check_deliverability=False,
            test_environment=True,
            globally_deliverable=False,
        )
        if cleaned.lower().endswith(".local"):
            return f"{info.local_part}@{cleaned.split('@', 1)[1].lower()}"
        return info.normalized
    except EmailNotValidError as exc:
        raise ValueError(str(exc)) from exc


ValidEmailStr = Annotated[str, AfterValidator(_validate_email_str)]


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MessageResponse(BaseModel):
    message: str
    detail: Optional[str] = None


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)


def build_paginated(items: list[T], total: int, page: int, page_size: int) -> PaginatedResponse[T]:
    total_pages = math.ceil(total / page_size) if page_size > 0 and total > 0 else 0
    return PaginatedResponse[T](
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def quantize_money(val: Decimal | float | int | str) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"))
