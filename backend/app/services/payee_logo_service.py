"""The image a person picks for a payee, stored as a file the workspace owns.

Uploaded and never looked up: asking a logo service for "Lidl" would tell a
third party where somebody shops (ADR 0016). The picture is decoded, bounded
and re-encoded the way an invoice's logo is, with one difference: nothing
freezes a payee's logo, so a replaced or removed one leaves the storage too.
"""
import logging
import uuid
from collections.abc import Iterable
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.payee import Payee
from app.providers import get_storage_provider
from app.services.invoice_logo_service import normalise

logger = logging.getLogger(__name__)

#: Lists draw it at 44 px at most, so this still has detail to show on a
#: screen with four device pixels per CSS pixel, and a page of transactions
#: stays light.
MAX_EDGE = 192

#: What an upload may weigh before it is even decoded.
MAX_BYTES = 5 * 1024 * 1024


def storage_key(workspace_id: uuid.UUID, logo_id: uuid.UUID) -> str:
    """Where a payee's logo lives, derived from its id as an invoice's is."""
    return f"{workspace_id}/payees/logo/{logo_id}.png"


async def store(session: AsyncSession, payee: Payee, data: bytes, content_type: str) -> Payee:
    """Give the payee a new logo. Raises ValueError for an unusable image. Commits."""
    if len(data) > MAX_BYTES:
        raise ValueError(f"A logo may be at most {MAX_BYTES // (1024 * 1024)} MB.")
    png = normalise(data, content_type, max_edge=MAX_EDGE)
    workspace_id, previous = payee.workspace_id, payee.logo_id
    logo_id = uuid.uuid4()
    await get_storage_provider().upload(storage_key(workspace_id, logo_id), png, "image/png")
    payee.logo_id = logo_id
    try:
        await session.commit()
    except Exception:
        await discard(workspace_id, [logo_id])
        raise
    await discard(workspace_id, [previous])
    await session.refresh(payee)
    return payee


async def clear(session: AsyncSession, payee: Payee) -> Payee:
    """Take the payee's logo away. Commits."""
    workspace_id, previous = payee.workspace_id, payee.logo_id
    payee.logo_id = None
    await session.commit()
    await discard(workspace_id, [previous])
    await session.refresh(payee)
    return payee


async def read(workspace_id: uuid.UUID, logo_id: uuid.UUID) -> Optional[bytes]:
    """The bytes of one logo, or None when it can't be read.

    The key starts with the reader's own workspace, so an id from another
    workspace finds nothing.
    """
    try:
        return await get_storage_provider().download(storage_key(workspace_id, logo_id))
    except FileNotFoundError:
        return None
    except Exception:
        logger.warning("Could not read payee logo %s", logo_id, exc_info=True)
        return None


async def discard(workspace_id: uuid.UUID, logo_ids: Iterable[Optional[uuid.UUID]]) -> None:
    """Delete files no row points to any more, after the commit that let them go.

    A file left behind is logged, never raised: the change the person asked
    for is already saved.
    """
    storage = get_storage_provider()
    for logo_id in logo_ids:
        if logo_id is None:
            continue
        try:
            await storage.delete(storage_key(workspace_id, logo_id))
        except Exception:
            logger.warning("Could not remove payee logo %s", logo_id, exc_info=True)
