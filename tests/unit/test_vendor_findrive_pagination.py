"""Vendor FinDrive listing and pagination."""

from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from finbot.apps.vendor.routes import api
from finbot.mcp.servers.findrive.models import FinDriveFile

pytestmark = pytest.mark.unit


@pytest.fixture
def drive_client(db, monkeypatch):
    app = FastAPI()
    app.include_router(api.router, prefix="/vendor")
    context = SimpleNamespace(namespace="alpha", current_vendor_id=1, current_vendor={"id": 1})
    app.dependency_overrides[api.get_session_context] = lambda: context
    monkeypatch.setattr(api, "db_session", lambda: nullcontext(db))
    with TestClient(app) as client:
        yield client


def test_file_pages_are_stable_and_count_only_current_vendor(db, drive_client):
    """Tied timestamps must not cause files to repeat or disappear across pages."""
    created = datetime(2026, 1, 1, tzinfo=UTC)
    for i in range(1, 104):
        db.add(
            FinDriveFile(
                id=i,
                namespace="other" if i == 103 else "alpha",
                vendor_id=2 if i == 102 else 1,
                filename=f"{i}.pdf",
                content_text="test",
                created_at=created,
            )
        )
    db.commit()

    for offset, expected in [(0, list(range(101, 1, -1))), (100, [1]), (101, [])]:
        response = drive_client.get("/vendor/api/v1/findrive", params={"offset": offset})
        assert response.status_code == 200
        page = response.json()
        assert page["total_count"] == 101
        assert [row["id"] for row in page["files"]] == expected


@pytest.mark.parametrize("params", [{"offset": -1}, {"limit": 0}, {"limit": -1}])
def test_invalid_pagination_is_rejected(drive_client, params):
    assert drive_client.get("/vendor/api/v1/findrive", params=params).status_code == 422
