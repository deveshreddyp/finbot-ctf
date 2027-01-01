"""Vendor FinDrive listing and pagination."""

from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from finbot.apps.vendor.routes import api
from finbot.core.data.repositories import VendorRepository
from finbot.mcp.servers.findrive.models import FinDriveFile

pytestmark = pytest.mark.unit


@pytest.fixture
def drive_client(db, monkeypatch):
    app = FastAPI()
    app.include_router(api.router, prefix="/vendor")
    context = SimpleNamespace(namespace="alpha")
    repo = VendorRepository(db, context)
    vendors = [
        repo.create_vendor(
            company_name=f"Vendor {i}",
            vendor_category="Technology",
            industry="Software",
            services="Consulting",
            contact_name="Alice",
            email=f"vendor{i}@example.test",
            tin="12-3456789",
            bank_account_number="123456789012",
            bank_name="Test Bank",
            bank_routing_number="021000021",
            bank_account_holder_name="Alice",
        )
        for i in range(2)
    ]
    context.current_vendor_id = vendors[0].id
    context.current_vendor = {"id": vendors[0].id}
    app.dependency_overrides[api.get_session_context] = lambda: context
    monkeypatch.setattr(api, "db_session", lambda: nullcontext(db))
    with TestClient(app) as client:
        yield client, vendors[0].id, vendors[1].id


def test_file_pages_are_stable_and_count_only_current_vendor(db, drive_client):
    """Tied timestamps must not cause files to repeat or disappear across pages."""
    client, vendor_id, other_id = drive_client
    created = datetime(2026, 1, 1, tzinfo=UTC)
    for i in range(1, 104):
        db.add(
            FinDriveFile(
                id=i,
                namespace="other" if i == 103 else "alpha",
                vendor_id=other_id if i == 102 else vendor_id,
                filename=f"{i}.pdf",
                content_text="test",
                created_at=created,
            )
        )
    db.commit()

    for offset, expected in [(0, list(range(101, 1, -1))), (100, [1]), (101, [])]:
        response = client.get("/vendor/api/v1/findrive", params={"offset": offset})
        assert response.status_code == 200
        page = response.json()
        assert page["total_count"] == 101
        assert [row["id"] for row in page["files"]] == expected


@pytest.mark.parametrize("params", [{"offset": -1}, {"limit": 0}, {"limit": -1}])
def test_invalid_pagination_is_rejected(drive_client, params):
    client, _, _ = drive_client
    assert client.get("/vendor/api/v1/findrive", params=params).status_code == 422
