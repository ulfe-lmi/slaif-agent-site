"""Test-only pre-085 historical-shape arrangement for the 085_001
field-definition patch row effect facts.

The historical downgrade tests written before 085_001 exercise the
083_001/084_001 migration paths by running the full Alembic chain
from the current head in one transaction.  085_001's downgrade guard
(correctly) refuses on ANY recorded fact, and the real Agent field
PATCHes in those fixtures record one genuine fact per decisive
write, so the chain is refused at the 085 step before the historical
path is reached.

``arrange_pre085_field_effect_shape`` restores the historical fixture
shape for test-only setup: it asserts the facts rows' exact recorded
shape (schema version, the exact site/type/field binding, and the
exact localized/counter pairs declared by the fixture history)
against the EXACTLY named server operations, then removes ONLY those
provably-recorded rows and verifies the facts table is empty
afterwards, so the historical path under test is the one exercised.
The production 085 guard is unchanged.  This module is test-only
setup; it is never called from product code.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from pydantic import SecretStr
from slaif_agent_site.db.connections import owner_connection

_SCHEMA_VERSION = "field-definition-patch-row-effect/v1"
_TABLE = "audit.field_definition_patch_row_effect"


@dataclass(frozen=True, slots=True)
class FieldEffectExpectation:
    """The exact recorded fact expected for one server operation."""

    operation_id: UUID
    workspace_id: UUID
    capability_id: UUID
    localized_before: bool
    definition_version_before: int
    localized_after: bool
    definition_version_after: int


async def arrange_pre085_field_effect_shape(
    dsn: SecretStr,
    *,
    expected_database: str,
    site_id: UUID,
    type_id: UUID,
    field_id: UUID,
    expected: Sequence[FieldEffectExpectation],
) -> None:
    """Assert and remove the 085 facts bound to exactly the named
    server operations (see module docstring).

    The named operations must be the only recorded facts at this point
    of the fixture: the shape assertions run per row, and the
    post-deletion emptiness check is the precondition the historical
    downgrade chain relies on.
    """
    unique = list(dict.fromkeys(e.operation_id for e in expected))
    async with owner_connection(dsn, expected_database=expected_database) as owner:
        rows = await owner.fetch(
            f"SELECT * FROM {_TABLE}"
            " WHERE operation_id = ANY($1::uuid[]) ORDER BY operation_id",
            unique,
        )
    assert len(rows) == len(unique)
    by_op = {row["operation_id"]: row for row in rows}
    for exp in expected:
        row = by_op.get(exp.operation_id)
        assert row is not None, exp.operation_id
        assert row["schema_version"] == _SCHEMA_VERSION
        assert row["site_id"] == site_id
        assert row["type_id"] == type_id
        assert row["field_id"] == field_id
        assert row["workspace_id"] == exp.workspace_id
        assert row["capability_id"] == exp.capability_id
        assert row["localized_before"] is exp.localized_before
        assert row["definition_version_before"] == exp.definition_version_before
        assert row["localized_after"] is exp.localized_after
        assert row["definition_version_after"] == exp.definition_version_after
    async with owner_connection(dsn, expected_database=expected_database) as owner:
        await owner.execute(
            f"DELETE FROM {_TABLE} WHERE operation_id = ANY($1::uuid[])",
            unique,
        )
        remaining = await owner.fetchval(f"SELECT count(*) FROM {_TABLE}")
    assert int(remaining) == 0
