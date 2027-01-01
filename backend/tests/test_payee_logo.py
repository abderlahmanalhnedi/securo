"""A payee's logo: uploaded, shown with its transactions, and gone with it (#2772)."""
import io
import uuid
import zipfile

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.payee import Payee
from app.models.workspace import Workspace
from app.providers import get_storage_provider
from app.services import account_closing_service, backup_service, payee_logo_service


def _image(size: tuple[int, int] = (400, 200), fmt: str = "PNG") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, "red").save(out, format=fmt)
    return out.getvalue()


async def _payee(client: AsyncClient, headers: dict, name: str) -> str:
    response = await client.post("/api/payees", headers=headers, json={"name": name})
    assert response.status_code == 201
    return response.json()["id"]


async def _upload(client: AsyncClient, headers: dict, payee_id: str, data: bytes | None = None):
    return await client.post(
        f"/api/payees/{payee_id}/logo",
        headers=headers,
        files={"file": ("logo.png", data if data is not None else _image(), "image/png")},
    )


async def _is_stored(workspace_id: uuid.UUID, logo_id: str) -> bool:
    return await payee_logo_service.read(workspace_id, uuid.UUID(logo_id)) is not None


@pytest.mark.asyncio
async def test_upload_read_and_remove(client: AsyncClient, auth_headers, test_workspace: Workspace):
    payee_id = await _payee(client, auth_headers, "Corner shop")

    uploaded = await _upload(client, auth_headers, payee_id)
    assert uploaded.status_code == 200
    logo_id = uploaded.json()["logo_id"]

    image = await client.get(f"/api/payees/logo/{logo_id}", headers=auth_headers)
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"
    assert "immutable" in image.headers["cache-control"]
    # Bounded, with its shape kept.
    assert Image.open(io.BytesIO(image.content)).size == (192, 96)

    removed = await client.delete(f"/api/payees/{payee_id}/logo", headers=auth_headers)
    assert removed.status_code == 200
    assert removed.json()["logo_id"] is None
    assert not await _is_stored(test_workspace.id, logo_id)
    gone = await client.get(f"/api/payees/logo/{logo_id}", headers=auth_headers)
    assert gone.status_code == 404


@pytest.mark.asyncio
async def test_replacing_leaves_no_file_behind(
    client: AsyncClient, auth_headers, test_workspace: Workspace
):
    payee_id = await _payee(client, auth_headers, "Corner shop")
    first = (await _upload(client, auth_headers, payee_id)).json()["logo_id"]
    second = (await _upload(client, auth_headers, payee_id)).json()["logo_id"]

    assert first != second
    assert not await _is_stored(test_workspace.id, first)
    assert await _is_stored(test_workspace.id, second)


@pytest.mark.asyncio
async def test_refuses_what_is_not_a_usable_image(
    client: AsyncClient, auth_headers, monkeypatch
):
    payee_id = await _payee(client, auth_headers, "Corner shop")
    assert (await _upload(client, auth_headers, payee_id, b"not an image")).status_code == 400

    monkeypatch.setattr(payee_logo_service, "MAX_BYTES", 10)
    assert (await _upload(client, auth_headers, payee_id)).status_code == 400

    payee = (await client.get(f"/api/payees/{payee_id}", headers=auth_headers)).json()
    assert payee["logo_id"] is None
    assert (await _upload(client, auth_headers, str(uuid.uuid4()))).status_code == 404


@pytest.mark.asyncio
async def test_viewer_sees_but_does_not_change(
    client: AsyncClient, auth_headers, viewer_auth_headers
):
    payee_id = await _payee(client, auth_headers, "Corner shop")
    logo_id = (await _upload(client, auth_headers, payee_id)).json()["logo_id"]

    seen = await client.get(f"/api/payees/logo/{logo_id}", headers=viewer_auth_headers)
    assert seen.status_code == 200
    assert (await _upload(client, viewer_auth_headers, payee_id)).status_code == 403
    removed = await client.delete(f"/api/payees/{payee_id}/logo", headers=viewer_auth_headers)
    assert removed.status_code == 403


@pytest.mark.asyncio
async def test_another_workspaces_logo_is_not_found(test_workspace: Workspace):
    other, logo_id = uuid.uuid4(), uuid.uuid4()
    await get_storage_provider().upload(
        payee_logo_service.storage_key(other, logo_id), _image(), "image/png"
    )
    assert await payee_logo_service.read(test_workspace.id, logo_id) is None


@pytest.mark.asyncio
async def test_transactions_carry_their_payees_logo(
    client: AsyncClient, auth_headers, session: AsyncSession, test_transactions
):
    payee_id = await _payee(client, auth_headers, "Corner shop")
    logo_id = (await _upload(client, auth_headers, payee_id)).json()["logo_id"]
    row = test_transactions[0]
    row.payee_id = uuid.UUID(payee_id)
    await session.commit()

    listed = (await client.get("/api/transactions", headers=auth_headers)).json()["items"]
    shown = {item["id"]: item["payee_logo_id"] for item in listed}
    assert shown[str(row.id)] == logo_id
    assert {logo for tx_id, logo in shown.items() if tx_id != str(row.id)} == {None}

    one = (await client.get(f"/api/transactions/{row.id}", headers=auth_headers)).json()
    assert one["payee_logo_id"] == logo_id


@pytest.mark.asyncio
async def test_deleting_payees_deletes_their_files(
    client: AsyncClient, auth_headers, test_workspace: Workspace
):
    one, two = [await _payee(client, auth_headers, name) for name in ("One", "Two")]
    logos = [(await _upload(client, auth_headers, each)).json()["logo_id"] for each in (one, two)]

    await client.delete(f"/api/payees/{one}", headers=auth_headers)
    await client.post("/api/payees/bulk-delete", headers=auth_headers, json={"ids": [two]})

    assert [await _is_stored(test_workspace.id, logo) for logo in logos] == [False, False]


@pytest.mark.asyncio
@pytest.mark.parametrize("target_has_logo", [True, False])
async def test_merging_keeps_one_logo(
    client: AsyncClient, auth_headers, test_workspace: Workspace, target_has_logo: bool
):
    target, source = [await _payee(client, auth_headers, name) for name in ("Shop", "SHOP 12")]
    source_logo = (await _upload(client, auth_headers, source)).json()["logo_id"]
    own = (await _upload(client, auth_headers, target)).json()["logo_id"] if target_has_logo else None

    merged = await client.post(
        "/api/payees/merge",
        headers=auth_headers,
        json={"target_id": target, "source_ids": [source]},
    )
    assert merged.status_code == 200

    payee = (await client.get(f"/api/payees/{target}", headers=auth_headers)).json()
    assert payee["logo_id"] == (own or source_logo)
    assert await _is_stored(test_workspace.id, payee["logo_id"])
    assert await _is_stored(test_workspace.id, source_logo) is not target_has_logo


@pytest.mark.asyncio
async def test_backup_carries_the_logo(
    client: AsyncClient, auth_headers, session: AsyncSession, test_user, test_workspace: Workspace
):
    payee_id = await _payee(client, auth_headers, "Corner shop")
    logo_id = (await _upload(client, auth_headers, payee_id)).json()["logo_id"]
    original = await payee_logo_service.read(test_workspace.id, uuid.UUID(logo_id))

    data = await backup_service.build_backup_zip(session, test_workspace)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        assert f"payee_logos/{logo_id}.png" in zf.namelist()

    result = await backup_service.restore_backup_bytes(
        session,
        data=data,
        target_user_id=test_user.id,
        current_workspace=test_workspace,
        content=backup_service.BackupContent.both,
        mode=backup_service.BackupRestoreMode.new_workspace,
    )
    restored = await session.scalar(
        select(Payee).where(Payee.workspace_id == result.workspace_id, Payee.name == "Corner shop")
    )
    assert restored is not None
    assert restored.logo_id == uuid.UUID(logo_id)
    assert await payee_logo_service.read(result.workspace_id, uuid.UUID(logo_id)) == original


@pytest.mark.asyncio
async def test_closing_an_account_finds_the_logo_files(
    client: AsyncClient, auth_headers, session: AsyncSession, test_workspace: Workspace
):
    payee_id = await _payee(client, auth_headers, "Corner shop")
    logo_id = (await _upload(client, auth_headers, payee_id)).json()["logo_id"]

    keys = await account_closing_service.stored_files(session, [test_workspace.id])
    assert keys == [payee_logo_service.storage_key(test_workspace.id, uuid.UUID(logo_id))]
