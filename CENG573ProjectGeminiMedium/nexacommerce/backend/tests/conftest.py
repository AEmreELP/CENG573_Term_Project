import os
from pathlib import Path
import sys
import pytest
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_nexacommerce.db"
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("UPLOAD_DIRECTORY", str(storage_dir))
    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test_local_secret_12345")

    from app.core.config import get_settings

    get_settings.cache_clear()
    import app.core.database as db_mod
    from app.integrations.redis_client import cache_client
    from app.integrations.stripe_gateway import payment_gateway

    payment_gateway.settings = get_settings()
    cache_client._fallback_store.clear()

    db_mod.reset_engine(f"sqlite:///{db_file}")
    import app.models  # noqa: F401

    db_mod.Base.metadata.create_all(bind=db_mod.engine)

    from scripts.seed_data import seed_database

    with db_mod.SessionLocal() as session:
        seed_database(session)

    def _override_get_db():
        db = db_mod.SessionLocal()
        try:
            yield db
        finally:
            db.close()

    from app.main import create_app

    app = create_app()
    app.dependency_overrides[db_mod.get_db] = _override_get_db

    with TestClient(app) as client:
        yield client, db_mod.SessionLocal

    db_mod.engine.dispose()
    get_settings.cache_clear()


def auth_headers_for(client: TestClient, email: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
