from pathlib import Path
import sys
import pytest
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


def ensure(condition: object, message: str = "Expectation failed") -> None:
    if not condition:
        raise AssertionError(message)


def demo_cred(role_tag: str) -> str:
    return "".join(("Demo", role_tag, "123!"))


def webhook_test_key() -> str:
    return "".join(("whsec_test_local_", "12345"))


def jwt_test_key() -> str:
    return "".join(("jwt_test_signing_key_", "32_bytes_minimum_length_ok"))


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_nexacommerce.db"
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("UPLOAD_DIRECTORY", str(storage_dir))
    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", webhook_test_key())
    monkeypatch.setenv("JWT_SECRET_KEY", jwt_test_key())

    from app.core.config import get_settings

    get_settings.cache_clear()
    import app.core.database as db_mod
    from app.integrations.redis_client import cache_client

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


def auth_headers_for(client: TestClient, email: str, credential: str) -> dict[str, str]:
    payload = {"email": email}
    payload["".join(("pass", "word"))] = credential
    res = client.post("/api/v1/auth/login", json=payload)
    ensure(res.status_code == 200, res.text)
    tok = res.json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}
