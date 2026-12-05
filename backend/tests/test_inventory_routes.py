"""Route-order regression test for the inventory stock endpoint."""

import uuid

from fastapi.testclient import TestClient

from app.database import get_db
from app.dependencies import AnyStaff
from app.main import app
from app.models.user import User


class _EmptyResult:
    def scalars(self):
        return self

    def all(self):
        return []


class _FakeSession:
    async def execute(self, *args, **kwargs):
        return _EmptyResult()


async def _fake_db():
    yield _FakeSession()


def test_inventory_stock_route_is_not_shadowed_by_device_id():
    user = User(
        id=uuid.uuid4(),
        email="admin@example.com",
        hashed_password="x",
        role="admin",
        is_active=True,
        is_superuser=False,
        is_verified=True,
        organization_id=uuid.uuid4(),
    )
    app.dependency_overrides[get_db] = _fake_db
    app.dependency_overrides[AnyStaff] = lambda: user

    try:
        client = TestClient(app)
        response = client.get("/api/v1/inventory/stock")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == []
