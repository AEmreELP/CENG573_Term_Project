from pathlib import Path
from typing import Iterable


def _escape_pdf_text(text: str) -> str:
    ascii_safe = text.encode("latin-1", errors="replace").decode("latin-1")
    return (
        ascii_safe.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )


def generate_invoice_pdf_bytes(
    *,
    invoice_number: str,
    order_reference: str,
    issued_at_str: str,
    customer_name: str,
    customer_email: str,
    shipping_address: dict,
    items: Iterable[dict],
    subtotal: str,
    discount: str,
    tax: str,
    shipping: str,
    total: str,
    currency: str,
) -> bytes:
    """Generates a valid standalone PDF 1.4 invoice document without external dependencies."""
    lines = [
        "NEXACOMMERCE COMMERCIAL INVOICE",
        f"Invoice Number: {invoice_number}    Order Reference: {order_reference}",
        f"Issued Date: {issued_at_str}",
        "-" * 72,
        f"Bill / Ship To: {customer_name} <{customer_email}>",
        f"Address: {shipping_address.get('line1', '')}, {shipping_address.get('city', '')}, "
        f"{shipping_address.get('postal_code', '')}, {shipping_address.get('country', '')}",
        "-" * 72,
        "Items:",
    ]

    for idx, item in enumerate(items, 1):
        lines.append(
            f"  {idx}. {item['name']} (SKU: {item['sku']})  "
            f"Qty: {item['quantity']} x {item['unit_price']} {currency} = {item['subtotal']} {currency}"
        )

    lines.extend(
        [
            "-" * 72,
            f"Subtotal:  {subtotal} {currency}",
            f"Discount: -{discount} {currency}",
            f"Tax:       {tax} {currency}",
            f"Shipping:  {shipping} {currency}",
            f"TOTAL:     {total} {currency}",
            "-" * 72,
            "Thank you for shopping with NexaCommerce (Sandbox Academic Evaluation).",
        ]
    )

    content_ops = ["BT", "/F1 11 Tf", "45 755 Td", "15 TL"]
    for i, ln in enumerate(lines):
        escaped = _escape_pdf_text(ln)
        if i == 0:
            content_ops.append(f"({escaped}) Tj")
        else:
            content_ops.append(f"T* ({escaped}) Tj")
    content_ops.append("ET")
    stream_bytes = "\n".join(content_ops).encode("latin-1")

    objects: list[bytes] = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
        + stream_bytes
        + b"\nendstream\nendobj\n",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    pdf.extend(
        (
            f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("latin-1")
    )
    return bytes(pdf)


def save_invoice_pdf(storage_dir: Path, invoice_number: str, pdf_bytes: bytes) -> Path:
    export_dir = (storage_dir / "private" / "exports").resolve()
    export_dir.mkdir(parents=True, exist_ok=True)
    safe_name = "".join(c for c in invoice_number if c.isalnum() or c in ("-", "_")) + ".pdf"
    target = (export_dir / safe_name).resolve()
    target.write_bytes(pdf_bytes)
    return target
