"""Test-only pre-084 historical-shape arrangement for the 084_001
companion retention rows.

The historical downgrade tests written before 084_001 exercise the
082/081/080/079 migration paths by running the full Alembic chain
from the current head in one transaction.  084_001's downgrade guard
(correctly) refuses on ANY retained row, and the real freezes in
those fixtures capture one companion row per snapshot with no
covered collection projection operation (captured-empty facts), so
the chain is refused at the 084 step before the historical path is
reached.

``arrange_pre084_companion_shape`` restores the historical fixture
shape for test-only setup: it asserts the companion rows' exact
captured-empty shape against the EXACTLY named snapshots (the
retained schema version, a zero fact count and the empty facts
array, bound to real review snapshot rows), then removes ONLY those
provably-empty rows and verifies the retention table is empty
afterwards, so the historical path under test is the one exercised.
The real review snapshots and operation manifests are preserved
untouched, and the production retention guard is unchanged.  This
module is test-only setup; it is never called from product code.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from pydantic import SecretStr
from slaif_agent_site.db.connections import owner_connection

_SCHEMA_VERSION = "retained-collection-projection-inputs/v1"


def _facts(value: Any) -> list[Any]:
    """The owner connection's default asyncpg codec delivers jsonb
    as its JSON text form."""
    if isinstance(value, str):
        parsed: list[Any] = json.loads(value)
        return parsed
    return list(value)


async def arrange_pre084_companion_shape(
    dsn: SecretStr,
    *,
    expected_database: str,
    snapshot_ids: Sequence[UUID],
) -> None:
    """Assert and remove the provably-empty 084 companion rows bound
    to exactly ``snapshot_ids`` (see module docstring).

    The named snapshots must be the only review snapshots whose
    companion rows exist at this point of the fixture: the shape
    assertions run per row, and the post-deletion emptiness check is
    the precondition the historical downgrade chain relies on.
    """
    unique = list(dict.fromkeys(snapshot_ids))
    async with owner_connection(dsn, expected_database=expected_database) as owner:
        companions = await owner.fetch(
            "SELECT r.snapshot_id, r.schema_version, r.fact_count,"
            " r.facts FROM control.collection_projection_review_retention"
            " AS r JOIN control.review_snapshot AS s"
            " ON s.id = r.snapshot_id"
            " WHERE r.snapshot_id = ANY($1::uuid[])"
            " ORDER BY r.snapshot_id",
            unique,
        )
    assert len(companions) == len(unique)
    seen: set[UUID] = set()
    for companion in companions:
        assert companion["schema_version"] == _SCHEMA_VERSION
        assert companion["fact_count"] == 0
        assert _facts(companion["facts"]) == []
        seen.add(companion["snapshot_id"])
    assert seen == set(unique)
    async with owner_connection(dsn, expected_database=expected_database) as owner:
        deleted = await owner.execute(
            "DELETE FROM control.collection_projection_review_retention"
            " WHERE snapshot_id = ANY($1::uuid[])"
            "   AND fact_count = 0 AND facts = '[]'::jsonb",
            unique,
        )
        remaining = await owner.fetchval(
            "SELECT count(*) FROM control.collection_projection_review_retention"
        )
    assert deleted == f"DELETE {len(unique)}"
    assert remaining == 0


__all__ = ["arrange_pre084_companion_shape"]
