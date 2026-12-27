from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.errors import NotFound


def get_or_404(db: Session, model, ident, *, lock: bool = False):
    obj = db.get(model, ident, with_for_update=lock or None, populate_existing=lock)
    if obj is None:
        raise NotFound(f"{model.__name__} was not found.")
    return obj


def paginate(db: Session, stmt: Select, page: int, page_size: int, serialize) -> dict:
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.scalars(stmt.limit(page_size).offset((page - 1) * page_size)).unique().all()
    return {"items": [serialize(r) for r in rows], "total": total, "page": page, "page_size": page_size,
            "pages": (total + page_size - 1) // page_size}


def like(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
