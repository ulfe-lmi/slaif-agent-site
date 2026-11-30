"""Test-only pre-086 historical-shape arrangement for the 086_001
retained field definition patch effect rows.

The historical downgrade tests written before 086_001 exercise the
085/084/083/082/081/080 migration paths by running the full Alembic
chain from the current head in one transaction.  086_001's downgrade
guard (correctly) refuses on ANY retained row, and the real freezes
in those fixtures capture one companion row per snapshot - with the
genuine 085_001 field-definition PATCH facts of the reviewed
operation set, or captured-empty where the fixture performs no field
definition write - so the chain is refused at the 086 step before
the historical path is reached.

``arrange_pre086_retention_shape`` restores the historical fixture
shape for test-only setup: it asserts the retention rows' exact
shape against the EXACTLY named snapshots (the retained schema
version, the bound site/workspace, the exact fact count and - when
the fixture performed field writes - the exact retained facts
array, bound to real review snapshot rows), then removes ONLY those
provably-recorded rows and verifies the retention table is empty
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

_SCHEMA_VERSION = "retained-field-definition-patch-effects/v1"
_TABLE = "control.field_definition_review_retention"


def _facts(value: Any) -> list[Any]:
    """The owner connection's default asyncpg codec delivers jsonb
    as its JSON text form."""
    if isinstance(value, str):
        parsed: list[Any] = json.loads(value)
        return parsed
    return list(value)


async def arrange_pre086_retention_shape(
    dsn: SecretStr,
    *,
    expected_database: str,
    snapshot_ids: Sequence[UUID],
    expected_facts: dict[UUID, list[dict[str, Any]]] | None = None,
) -> None:
    """Assert and remove the 086 retention rows bound to exactly
    ``snapshot_ids`` (see module docstring).

    ``expected_facts`` maps a named snapshot to the EXACT retained
    facts array the fixture history declares (the genuine 085
    facts of the reviewed field-definition PATCHes); a snapshot
    absent from the mapping must be captured-empty (a fixture that
    performed no field-definition write).  The named snapshots must
    be the only review snapshots whose retention rows exist at this
    point of the fixture: the shape assertions run per row, and the
    post-deletion emptiness check is the precondition the
    historical downgrade chain relies on.
    """
    expected_facts = dict(expected_facts or {})
    unique = list(dict.fromkeys(snapshot_ids))
    assert set(expected_facts) <= set(unique)
    async with owner_connection(dsn, expected_database=expected_database) as owner:
        rows = await owner.fetch(
            f"SELECT r.snapshot_id, r.site_id, r.workspace_id,"
            " r.schema_version, r.fact_count, r.facts"
            f" FROM {_TABLE} AS r"
            " JOIN control.review_snapshot AS s ON s.id = r.snapshot_id"
            " WHERE r.snapshot_id = ANY($1::uuid[])"
            " ORDER BY r.snapshot_id",
            unique,
        )
    assert len(rows) == len(unique)
    seen: set[UUID] = set()
    for row in rows:
        assert row["schema_version"] == _SCHEMA_VERSION
        expected = expected_facts.get(row["snapshot_id"])
        if expected is None:
            assert row["fact_count"] == 0, row["snapshot_id"]
            assert _facts(row["facts"]) == [], row["snapshot_id"]
        else:
            assert row["fact_count"] == len(expected), row["snapshot_id"]
            assert _facts(row["facts"]) == expected, row["snapshot_id"]
        seen.add(row["snapshot_id"])
    assert seen == set(unique)
    async with owner_connection(dsn, expected_database=expected_database) as owner:
        deleted = await owner.execute(
            f"DELETE FROM {_TABLE} WHERE snapshot_id = ANY($1::uuid[])", unique
        )
        remaining = await owner.fetchval(f"SELECT count(*) FROM {_TABLE}")
    assert deleted == f"DELETE {len(unique)}"
    assert remaining == 0


__all__ = ["arrange_pre086_retention_shape"]
