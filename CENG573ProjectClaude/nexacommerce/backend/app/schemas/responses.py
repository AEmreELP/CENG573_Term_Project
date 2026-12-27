"""Response schemas published in OpenAPI. Money is serialized as a decimal string."""
from app.schemas.common import Out


class UserOut(Out):
    id: int
    email: str
    first_name: str
    last_name: str
    phone: str | None
    is_active: bool
    email_verified: bool
    roles: list[str]
    permissions: list[str]


class TokenOut(Out):
    access_token: str
    token_type: str
    refresh_token: str | None = None
    user: UserOut


class ProductOut(Out):
    id: int
    sku: str
    name: str
    slug: str
    price: str
    regular_price: str
    currency: str
    status: str
    stock: int
    rating_avg: float
    review_count: int


class CartItemOut(Out):
    id: int
    product_id: int
    name: str
    quantity: int
    unit_price: str


class CartOut(Out):
    items: list[CartItemOut]
    subtotal: str
    discount: str
    tax: str
    shipping: str
    total: str
    currency: str


class OrderOut(Out):
    id: int
    reference: str
    customer_id: int
    status: str
    total: str
    currency: str


class PaymentOut(Out):
    id: int
    order_id: int
    provider: str
    status: str
    amount: str
    refunded_amount: str
    currency: str


class RefundOut(Out):
    id: int
    order_id: int
    amount: str
    status: str


class FileOut(Out):
    id: int
    name: str
    content_type: str
    size: int
    url: str
