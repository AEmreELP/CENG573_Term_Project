from __future__ import annotations

import hashlib
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas

from app.core.config import settings
from app.models.orders import Invoice, Order


def generate_invoice_pdf(order: Order, invoice: Invoice, customer_email: str) -> tuple[Path, str, int]:
    """Generate a PDF invoice file on disk and return (file_path, sha256_hex, size_bytes)."""
    invoices_dir = Path(settings.UPLOAD_DIRECTORY) / "private" / "invoices"
    invoices_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{invoice.invoice_number}.pdf"
    pdf_path = invoices_dir / filename

    c = canvas.Canvas(str(pdf_path), pagesize=LETTER)
    width, height = LETTER

    # Header Banner
    c.setFillColor(colors.HexColor("#312e81"))
    c.rect(0, height - 1.15 * inch, width, 1.15 * inch, stroke=0, fill=1)

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(0.75 * inch, height - 0.65 * inch, settings.APP_NAME)
    c.setFont("Helvetica", 10)
    c.drawString(0.75 * inch, height - 0.88 * inch, "Official Tax Invoice & Payment Receipt")

    c.setFont("Helvetica-Bold", 14)
    c.drawRightString(width - 0.75 * inch, height - 0.62 * inch, f"INVOICE #{invoice.invoice_number}")
    c.setFont("Helvetica", 9)
    c.drawRightString(
        width - 0.75 * inch,
        height - 0.85 * inch,
        f"Issued: {invoice.issued_at.strftime('%Y-%m-%d %H:%M UTC')}",
    )

    y = height - 1.55 * inch
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 10)
    c.drawString(0.75 * inch, y, f"Order Reference: {order.order_reference}")
    c.drawRightString(width - 0.75 * inch, y, f"Order Status: {order.status.upper()}")

    y -= 0.35 * inch
    ship = order.shipping_address_snapshot or {}
    bill = order.billing_address_snapshot or {}

    c.setFont("Helvetica-Bold", 10)
    c.drawString(0.75 * inch, y, "Ship To:")
    c.drawString(4.25 * inch, y, "Bill To:")

    c.setFont("Helvetica", 9)
    y -= 0.18 * inch
    c.drawString(0.75 * inch, y, str(ship.get("recipient_name", customer_email)))
    c.drawString(4.25 * inch, y, str(bill.get("recipient_name", customer_email)))
    y -= 0.16 * inch
    c.drawString(0.75 * inch, y, str(ship.get("line1", "")))
    c.drawString(4.25 * inch, y, str(bill.get("line1", "")))
    y -= 0.16 * inch
    c.drawString(
        0.75 * inch,
        y,
        f"{ship.get('city', '')}, {ship.get('state', '')} {ship.get('postal_code', '')} {ship.get('country_code', '')}",
    )
    c.drawString(
        4.25 * inch,
        y,
        f"{bill.get('city', '')}, {bill.get('state', '')} {bill.get('postal_code', '')} {bill.get('country_code', '')}",
    )

    # Line items header
    y -= 0.42 * inch
    c.setFillColor(colors.HexColor("#eef2ff"))
    c.rect(0.75 * inch, y - 0.06 * inch, width - 1.5 * inch, 0.28 * inch, stroke=0, fill=1)
    c.setFillColor(colors.HexColor("#1e1b4b"))
    c.setFont("Helvetica-Bold", 9)
    c.drawString(0.85 * inch, y, "SKU")
    c.drawString(2.0 * inch, y, "Product Description")
    c.drawRightString(5.3 * inch, y, "Qty")
    c.drawRightString(6.35 * inch, y, "Unit Price")
    c.drawRightString(width - 0.85 * inch, y, "Line Total")

    c.setFillColor(colors.HexColor("#1e293b"))
    c.setFont("Helvetica", 9)
    y -= 0.28 * inch

    for item in order.items:
        if y < 1.8 * inch:
            c.showPage()
            y = height - 1.0 * inch
            c.setFont("Helvetica", 9)
        desc = item.product_name_snapshot
        if item.variant_name_snapshot:
            desc = f"{desc} ({item.variant_name_snapshot})"
        c.drawString(0.85 * inch, y, item.sku_snapshot[:18])
        c.drawString(2.0 * inch, y, desc[:42])
        c.drawRightString(5.3 * inch, y, str(item.quantity))
        c.drawRightString(6.35 * inch, y, f"{item.unit_price:.2f} {order.currency}")
        c.drawRightString(width - 0.85 * inch, y, f"{item.line_total:.2f} {order.currency}")
        y -= 0.22 * inch

    # Totals summary
    y -= 0.18 * inch
    c.setStrokeColor(colors.HexColor("#cbd5e1"))
    c.line(4.5 * inch, y + 0.12 * inch, width - 0.75 * inch, y + 0.12 * inch)

    summary_rows = [
        ("Subtotal:", f"{invoice.subtotal:.2f} {invoice.currency}"),
        ("Discount:", f"-{invoice.discount_amount:.2f} {invoice.currency}"),
        ("Tax:", f"{invoice.tax_amount:.2f} {invoice.currency}"),
        ("Shipping:", f"{invoice.shipping_amount:.2f} {invoice.currency}"),
    ]
    for label, val in summary_rows:
        c.setFont("Helvetica", 9)
        c.drawString(4.7 * inch, y, label)
        c.drawRightString(width - 0.85 * inch, y, val)
        y -= 0.18 * inch

    c.setFont("Helvetica-Bold", 11)
    c.setFillColor(colors.HexColor("#312e81"))
    c.drawString(4.7 * inch, y - 0.04 * inch, "Total Paid:")
    c.drawRightString(width - 0.85 * inch, y - 0.04 * inch, f"{invoice.total_amount:.2f} {invoice.currency}")

    c.setFillColor(colors.HexColor("#64748b"))
    c.setFont("Helvetica", 8)
    c.drawString(0.75 * inch, 0.65 * inch, f"Generated by {settings.APP_NAME} — Sandbox Evaluation Environment.")
    c.save()

    raw_bytes = pdf_path.read_bytes()
    digest = hashlib.sha256(raw_bytes).hexdigest()
    return pdf_path, digest, len(raw_bytes)
