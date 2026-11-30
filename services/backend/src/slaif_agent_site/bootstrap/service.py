"""One-shot migration, COW reconciliation, and readiness operations."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

import asyncpg
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from slaif_agent_site.agent_state.foundation import (
    FOUNDATION_DISTRIBUTION,
    FOUNDATION_VERSION,
    deploy_cow_functions,
    disable_cow_schema,
    enable_cow_schema,
    get_cow_status,
    get_session_operations,
    harden_cow_schema,
    validate_cow_schema_privileges,
)
from slaif_agent_site.db.connections import owner_connection, provisioner_connection
from slaif_agent_site.db.executor import AsyncpgExecutor
from slaif_agent_site.db.migrations import migration_heads, run_migration
from slaif_agent_site.db.privileges import (
    PrivilegeValidation,
    apply_product_privileges,
    content_inventory_fingerprint,
    content_object_inventory,
    foundation_object_inventory,
    revoke_public_foundation_access,
    verify_database_privileges,
)
from slaif_agent_site.db.readiness import ReadinessState
from slaif_agent_site.db.roles import (
    DATABASE_LOGINS,
    REVIEWER_ROLES,
    RUNTIME_ROLES,
    local_login_violations,
    provision_database_roles,
)

from .config import BootstrapSettings
from .setup_token import digest_setup_token, generate_setup_token

FailurePoint = Literal["after-harden", "before-marker"]
_PAGE_STRUCTURE_REVISION = "049_001"
_DOWNGRADE_INCOMPATIBLE = (
    "bootstrap downgrade refused: active COW operations or migration 049 page "
    "state is incompatible; resolve the state and retry"
)
_DOWNGRADE_FAILURE = (
    "bootstrap downgrade failed after the public COW disable step; readiness "
    "is unsafe; fix the migration failure and run bootstrap reconcile before "
    "serving traffic"
)
_DOWNGRADE_RETAINED_V2 = (
    "bootstrap downgrade refused: a retained review-snapshot/v2 row cannot be "
    "re-validated or rendered under the restored v1 contract; resolve the "
    "retained v2 snapshots through a supported path and retry"
)
_DOWNGRADE_MEDIA_ISOLATION = (
    "bootstrap downgrade refused: the workspace-isolated media contract "
    "(migration 077_001) has no supported downgrade below it; restoring "
    "the pre-077 base-writing media functions and grants would "
    "reintroduce the unsafe canonical media write path"
)
_MEDIA_ISOLATION_REVISIONS = frozenset({"077_001"})
_DOWNGRADE_COMPLETION_PROVENANCE = (
    "bootstrap downgrade refused: the trusted mutation completion "
    "provenance (migration 078_001) has no supported downgrade below it; "
    "restoring the pre-078 completion bodies would leave 078-era "
    "completion history uninterpretable and the explicit no-effect "
    "decisions unrecoverable"
)
_DOWNGRADE_REVIEWED_OPERATION_BINDING = (
    "bootstrap downgrade refused: the reviewed operation binding "
    "(migration 079_001) has no supported downgrade below it; restoring "
    "the pre-079 accept entry points and the companion-less completion "
    "would leave 079-era manifest and receipt history uninterpretable"
)
_DOWNGRADE_HEADING_ROW_EFFECT = (
    "bootstrap downgrade refused: the heading row effect provenance "
    "(migration 080_001) has no supported downgrade below it; restoring "
    "the unrecording definer bodies would leave 080-era heading row "
    "effects uninterpretable and their DML images unrecoverable"
)
_DOWNGRADE_RETAINED_HEADING_REVIEW_FACTS = (
    "bootstrap downgrade refused: the retained heading review facts "
    "(migration 081_001) has no supported downgrade below it; removing "
    "the retention surface would leave retained review evidence "
    "unbound from its snapshot and manifest identity"
)

_DOWNGRADE_RETAINED_COLLECTION_PROJECTION_INPUTS = (
    "bootstrap downgrade refused: the retained collection projection "
    "inputs (migration 084_001) has no supported downgrade below it; "
    "removing the retention surface would leave retained review "
    "evidence unbound from its snapshot and manifest identity"
)

_DOWNGRADE_RETAINED_FIELD_DEFINITION_PATCH_EFFECTS = (
    "bootstrap downgrade refused: the retained field definition patch "
    "effects (migration 086_001) has no supported downgrade below it; "
    "removing the retention surface would leave retained review "
    "evidence unbound from its snapshot and manifest identity"
)

_DOWNGRADE_FIELD_DEFINITION_PATCH_ROW_EFFECTS = (
    "bootstrap downgrade refused: recorded field-definition patch row "
    "effect facts (migration 085_001) must be preserved; removing the "
    "capture surface while fact rows exist would leave the recorded "
    "row transitions unbound from their operations and trusted "
    "completions"
)

_DOWNGRADE_COLLECTION_VIEW_FIELD_INPUT = (
    "bootstrap downgrade refused: recorded collection-view field input "
    "facts (migration 083_001) must be preserved; removing the capture "
    "surface while fact rows exist would leave the recorded validation "
    "inputs unbound from their operations and trusted completions"
)


class BootstrapStateError(RuntimeError):
    """A bootstrap invariant failed without carrying credential material."""


@dataclass(frozen=True, slots=True)
class BootstrapStatus:
    revision: str | None
    state: ReadinessState
    content_object_count: int
    content_object_fingerprint: str | None
    foundation_object_count: int
    foundation_object_fingerprint: str | None
    foundation_deployed: bool
    foundation_hardened: bool
    foundation_privileges_validated: bool
    product_privileges_validated: bool
    safe: bool


class SetupTokenAction(StrEnum):
    ISSUED = "issued"
    EXISTING = "existing"
    ROTATED = "rotated"
    REVOKED = "revoked"


class SetupTokenStatus(BaseModel):
    """Bounded installation facts that cannot contain token material."""

    model_config = ConfigDict(frozen=True)

    initialized: bool
    token_present: bool
    token_expired: bool
    expires_at: datetime | None
    generation: int


class SetupTokenResult(BaseModel):
    """One-shot lifecycle result with plaintext excluded from serialization."""

    model_config = ConfigDict(frozen=True)

    action: SetupTokenAction
    status: SetupTokenStatus
    setup_token: SecretStr | None = Field(default=None, exclude=True, repr=False)


_INSTALLATION_STATE_SELECT = (
    "SELECT initialized_at, setup_token_digest, setup_token_expires_at, "
    "setup_token_generation, CURRENT_TIMESTAMP AS database_now "
    "FROM control.installation_state WHERE singleton"
)


def _setup_token_status(row: Any) -> SetupTokenStatus:
    token_present = row["setup_token_digest"] is not None
    expires_at = row["setup_token_expires_at"]
    return SetupTokenStatus(
        initialized=row["initialized_at"] is not None,
        token_present=token_present,
        token_expired=(
            token_present
            and expires_at is not None
            and expires_at <= row["database_now"]
        ),
        expires_at=expires_at,
        generation=int(row["setup_token_generation"]),
    )


async def _locked_installation_state(connection: Any) -> Any:
    row = await connection.fetchrow(f"{_INSTALLATION_STATE_SELECT} FOR UPDATE")
    if row is None:
        raise BootstrapStateError("installation state is missing")
    return row


async def _store_setup_token(
    connection: Any,
    *,
    settings: BootstrapSettings,
    action: SetupTokenAction,
    token_factory: Callable[[], SecretStr],
) -> SetupTokenResult:
    token = token_factory()
    digest = digest_setup_token(token)
    row = await connection.fetchrow(
        "UPDATE control.installation_state SET "
        "setup_token_digest = $1, "
        "setup_token_issued_at = CURRENT_TIMESTAMP, "
        "setup_token_expires_at = CURRENT_TIMESTAMP "
        "+ make_interval(mins => $2::integer), "
        "setup_token_generation = setup_token_generation + 1, "
        "updated_at = CURRENT_TIMESTAMP WHERE singleton "
        "RETURNING initialized_at, setup_token_digest, "
        "setup_token_expires_at, setup_token_generation, "
        "CURRENT_TIMESTAMP AS database_now",
        digest,
        settings.setup_token_ttl_minutes,
    )
    if row is None:
        raise BootstrapStateError("installation state is missing")
    return SetupTokenResult(
        action=action,
        status=_setup_token_status(row),
        setup_token=token,
    )


async def ensure_setup_token(
    settings: BootstrapSettings,
    *,
    token_factory: Callable[[], SecretStr] = generate_setup_token,
) -> SetupTokenResult:
    """Issue once when no unexpired setup token exists."""

    async with owner_connection(
        settings.resolved_owner_dsn(), expected_database=settings.expected_database
    ) as connection:
        async with connection.transaction():
            row = await _locked_installation_state(connection)
            current = _setup_token_status(row)
            if current.initialized:
                raise BootstrapStateError("installation is already initialized")
            if current.token_present and not current.token_expired:
                return SetupTokenResult(
                    action=SetupTokenAction.EXISTING,
                    status=current,
                )
            return await _store_setup_token(
                connection,
                settings=settings,
                action=SetupTokenAction.ISSUED,
                token_factory=token_factory,
            )


async def rotate_setup_token(
    settings: BootstrapSettings,
    *,
    token_factory: Callable[[], SecretStr] = generate_setup_token,
) -> SetupTokenResult:
    """Atomically replace any setup token while uninitialized."""

    async with owner_connection(
        settings.resolved_owner_dsn(), expected_database=settings.expected_database
    ) as connection:
        async with connection.transaction():
            row = await _locked_installation_state(connection)
            if _setup_token_status(row).initialized:
                raise BootstrapStateError("installation is already initialized")
            return await _store_setup_token(
                connection,
                settings=settings,
                action=SetupTokenAction.ROTATED,
                token_factory=token_factory,
            )


async def revoke_setup_token(settings: BootstrapSettings) -> SetupTokenResult:
    """Idempotently clear setup-token material without initializing."""

    async with owner_connection(
        settings.resolved_owner_dsn(), expected_database=settings.expected_database
    ) as connection:
        async with connection.transaction():
            row = await _locked_installation_state(connection)
            current = _setup_token_status(row)
            if current.initialized:
                raise BootstrapStateError("installation is already initialized")
            if current.token_present:
                row = await connection.fetchrow(
                    "UPDATE control.installation_state SET "
                    "setup_token_digest = NULL, setup_token_issued_at = NULL, "
                    "setup_token_expires_at = NULL, updated_at = CURRENT_TIMESTAMP "
                    "WHERE singleton RETURNING initialized_at, setup_token_digest, "
                    "setup_token_expires_at, setup_token_generation, "
                    "CURRENT_TIMESTAMP AS database_now"
                )
                if row is None:
                    raise BootstrapStateError("installation state is missing")
                current = _setup_token_status(row)
            return SetupTokenResult(
                action=SetupTokenAction.REVOKED,
                status=current,
            )


async def setup_token_status(settings: BootstrapSettings) -> SetupTokenStatus:
    """Read bounded installation facts with one-shot owner authority."""

    async with owner_connection(
        settings.resolved_owner_dsn(), expected_database=settings.expected_database
    ) as connection:
        row = await connection.fetchrow(_INSTALLATION_STATE_SELECT)
        if row is None:
            raise BootstrapStateError("installation state is missing")
        return _setup_token_status(row)


async def provision(settings: BootstrapSettings) -> None:
    async with provisioner_connection(
        settings.resolved_provisioner_dsn(),
        expected_database=settings.expected_database,
    ) as connection:
        async with connection.transaction():
            await provision_database_roles(
                connection,
                expected_database=settings.expected_database,
                login_passwords=settings.resolved_local_login_passwords(),
            )


async def compose_bootstrap(settings: BootstrapSettings) -> BootstrapStatus:
    """Run the complete fail-closed local Compose bootstrap sequence."""

    if settings.local_secrets_dir is None:
        raise BootstrapStateError("local secret directory is required")
    await provision(settings)
    await upgrade(settings)
    marker = await reconcile(settings)
    checked_marker, validation = await validate(settings)
    if settings.demo_seed:
        await ensure_demo_site(settings)
    async with provisioner_connection(
        settings.resolved_provisioner_dsn(),
        expected_database=settings.expected_database,
    ) as connection:
        login_violations = await local_login_violations(connection)
    authenticated_logins = await _authenticate_local_logins(settings)
    # Content model COW tables cause bootstrap to reach HARDENED directly.
    valid_states = (ReadinessState.EMPTY_SAFE, ReadinessState.HARDENED)
    if (
        marker != checked_marker
        or marker.state not in valid_states
        or not marker.safe
        or not validation.safe
        or login_violations
        or authenticated_logins != tuple(login.name for login in DATABASE_LOGINS)
    ):
        raise BootstrapStateError("local Compose bootstrap validation failed")
    return marker


async def ensure_demo_site(settings: BootstrapSettings) -> None:
    """Create only the exact fresh-install demo site, atomically and idempotently."""

    async with owner_connection(
        settings.resolved_owner_dsn(), expected_database=settings.expected_database
    ) as connection:
        async with connection.transaction():
            installation = await connection.fetchrow(
                "SELECT initialized_at FROM control.installation_state "
                "WHERE singleton FOR UPDATE"
            )
            if installation is None:
                raise BootstrapStateError("installation state is missing")
            if installation[0] is not None:
                return
            rows = await connection.fetch(
                "SELECT site_key, display_name, default_locale, status, "
                "canonical_revision, content_model_revision, "
                "component_catalog_version FROM control.site ORDER BY site_key"
            )
            expected = ("demo", "SLAIF Demo Site", "en", "ACTIVE", 0, 0, "catalog-v1")
            if not rows:
                site_id = await connection.fetchval(
                    "INSERT INTO control.site "
                    "(site_key, display_name, default_locale, "
                    "component_catalog_version) VALUES ($1, $2, $3, $4) "
                    "RETURNING id",
                    expected[0],
                    expected[1],
                    expected[2],
                    expected[6],
                )
                page_id = await connection.fetchval(
                    "INSERT INTO content.page_base "
                    "(site_id, slug, title, status, locale) VALUES "
                    "($1, 'home', 'SLAIF Demo Site', 'PUBLISHED', 'en') "
                    "RETURNING id",
                    site_id,
                )
                await connection.execute(
                    "INSERT INTO content.page_composition_base "
                    "(site_id, page_id, component_type, schema_version, "
                    "slot_key, order_key, props) VALUES "
                    "($1, $2, 'Heading', '1', 'default', 0, $3::jsonb), "
                    "($1, $2, 'RichText', '1', 'default', 1, $4::jsonb)",
                    site_id,
                    page_id,
                    '{"text":"SLAIF Demo Site","level":2}',
                    '{"content":{"type":"paragraph","children":'
                    '[{"text":"A trusted canonical page projection."}]}}',
                )
                return
            if len(rows) != 1 or tuple(rows[0]) != expected:
                raise BootstrapStateError("demo seed state mismatch")


async def _authenticate_local_logins(
    settings: BootstrapSettings,
) -> tuple[str, ...]:
    """Prove each fixed credential authenticates without exposing its value."""

    passwords = settings.resolved_local_login_passwords()
    if passwords is None:
        raise BootstrapStateError("local login password manifest is required")
    locator = settings.resolved_provisioner_dsn().get_secret_value()
    authenticated: list[str] = []
    for login in DATABASE_LOGINS:
        connection = await asyncpg.connect(
            locator,
            database=settings.expected_database,
            user=login.name,
            password=passwords[login.name],
        )
        try:
            identity = await connection.fetchrow(
                "SELECT current_database()::text, current_user::text, "
                "session_user::text"
            )
            if identity is None or tuple(identity) != (
                settings.expected_database,
                login.name,
                login.name,
            ):
                raise BootstrapStateError("local login authentication mismatch")
            authenticated.append(login.name)
        finally:
            await connection.close()
    return tuple(authenticated)


async def upgrade(settings: BootstrapSettings) -> None:
    # A migration may replace COW views/base tables.  Before destructive
    # preparation prove every product workspace has no pending operations via
    # agent-cow's public API; private foundation tables are never inspected.
    expected_head = migration_heads()
    async with owner_connection(
        settings.resolved_owner_dsn(), expected_database=settings.expected_database
    ) as connection:
        version_table = await connection.fetchval(
            "SELECT to_regclass('control.alembic_version')"
        )
        if version_table is None:
            current = None
        else:
            current = await connection.fetchval(
                "SELECT version_num::text FROM control.alembic_version"
            )
        if current == (expected_head[0] if len(expected_head) == 1 else None):
            return
        executor = AsyncpgExecutor(connection)
        cow_status = await get_cow_status(executor, schema="content")
        if cow_status["enabled"]:
            workspace_rows = await connection.fetch(
                "SELECT id FROM control.workspace "
                "WHERE status NOT IN ('ACCEPTED','DISCARDED')"
            )
            for row in workspace_rows:
                pending = await get_session_operations(
                    executor, row[0], schema="content"
                )
                if pending:
                    raise BootstrapStateError(
                        "cannot upgrade while a workspace has pending COW operations"
                    )
            async with connection.transaction():
                await disable_cow_schema(executor, schema="content")
    await run_migration(
        settings.resolved_owner_dsn(),
        expected_database=settings.expected_database,
        operation="upgrade",
        revision="head",
    )


async def _assert_downgrade_compatible(
    connection: Any, executor: AsyncpgExecutor, revision: str | None
) -> None:
    """Reject page-structure state before any post-048 downgrade mutation."""

    if revision not in {
        _PAGE_STRUCTURE_REVISION,
        "050_001",
        "051_001",
        "052_001",
        "053_001",
        "054_001",
        "055_001",
        "056_001",
        "057_001",
        "058_001",
        "059_001",
        "060_001",
        "061_001",
        "068_001",
        "069_001",
        "070_001",
        "071_001",
        "072_001",
        "073_001",
        "074_001",
        "075_001",
        "076_001",
        "067_001",
        "066_001",
        "065_001",
        "062_001",
        "063_001",
        "064_001",
    }:
        return
    workspace_rows = await connection.fetch(
        "SELECT id FROM control.workspace WHERE status NOT IN ('ACCEPTED','DISCARDED')"
    )
    for row in workspace_rows:
        if await get_session_operations(executor, row[0], schema="content"):
            raise BootstrapStateError(_DOWNGRADE_INCOMPATIBLE)
    incompatible_page_state = await connection.fetchval(
        "SELECT EXISTS ("
        "SELECT 1 FROM content.page "
        "WHERE route_template IS NOT NULL OR deleted_at IS NOT NULL"
        ") OR EXISTS ("
        "SELECT 1 FROM audit.agent_mutation "
        "WHERE action LIKE 'PAGE_%'"
        ")"
    )
    if incompatible_page_state:
        raise BootstrapStateError(_DOWNGRADE_INCOMPATIBLE)


async def _mark_downgrade_unready(connection: Any) -> None:
    """Make a post-disable migration failure fail closed at readiness."""

    await _mark_pending(connection, deployed=False)


async def _assert_no_retained_v2_snapshots(connection: Any) -> None:
    """Operator-path preflight for the retained-v2 rollback refusal (R9).

    A retained ``review-snapshot/v2`` row cannot be re-validated or rendered
    under the restored v1 contract. The 076_001 migration's own downgrade
    guard refuses such a rollback (SNAPSHOT_DOWNGRADE_RETAINED_V2), but this
    bootstrap path commits readiness PENDING and disables content COW before
    it runs the migration; the same product control snapshot fact is checked
    here first, before any operator-path effect. The check reads the product
    control table only (owner connection already in scope) and never rewrites
    or deletes immutable snapshot history.
    """
    if await connection.fetchval(
        "SELECT to_regclass('control.review_snapshot') IS NULL"
    ):
        return
    retained = await connection.fetchval(
        "SELECT EXISTS ("
        "SELECT 1 FROM control.review_snapshot "
        "WHERE payload->>'state_version' = 'review-snapshot/v2')"
    )
    if retained:
        raise BootstrapStateError(_DOWNGRADE_RETAINED_V2)


async def _assert_no_media_isolation_downgrade(revision: str) -> None:
    """Operator-path preflight for the workspace-isolated media refusal.

    A downgrade that would traverse 077_001 back to the pre-077 media
    contract would have to restore the dropped base-writing media
    functions and their editor/control/media publication grants - the
    exact unsafe canonical media write path that revision removes.  The
    refusal therefore happens here, before the readiness PENDING marker
    is committed, before the content COW disable, and before any
    migration step: canonical media rows, retained snapshots and the
    safe authority set are left exactly as found.  The 077_001 Alembic
    downgrade body is the second line of defense for direct migration
    invocations.
    """
    if revision in _MEDIA_ISOLATION_REVISIONS:
        raise BootstrapStateError(_DOWNGRADE_MEDIA_ISOLATION)


async def _assert_no_completion_provenance_downgrade(
    connection: Any,
) -> None:
    """Operator-path preflight for the trusted completion provenance refusal.

    The operator always downgrades to base, so ANY head retaining the
    078_001 trusted completion provenance - the current head or a later
    one - must refuse before effects: restoring the pre-078 completion
    bodies would leave the 078-era ``audit.mutation_completion`` history
    uninterpretable, including explicit no-effect dispositions that no
    restored body can re-derive, and the 078_001 Alembic ratchet is
    unconditional even for an empty journal.  The check reads product
    catalog metadata only (table presence, like the retained-v2
    preflight); the refusal happens before the readiness PENDING marker
    is committed, before the content COW disable, and before any
    migration step, so readiness, COW state, grants, canonical and
    pending rows, family audit history and idempotency ledgers are left
    exactly as found.  The 078_001 Alembic downgrade body is the second
    line of defense for direct migration invocations.
    """
    if await connection.fetchval(
        "SELECT to_regclass('audit.mutation_completion') IS NULL"
    ):
        return
    raise BootstrapStateError(_DOWNGRADE_COMPLETION_PROVENANCE)


async def _assert_no_retained_heading_review_facts_downgrade(
    connection: Any,
) -> None:
    """Operator-path preflight for the retained heading facts refusal.

    The operator always downgrades to base, so ANY head retaining the
    081_001 retained heading review facts - the current head or a
    later one - must refuse before effects: the retention rows
    reference snapshot rows and re-derive from 080 facts bound to the
    exact snapshot and manifest identity, and no supported path can
    re-derive which historical reviews carried retained facts after
    the surface is removed.  The check reads product catalog metadata
    only (retention table presence, like the 080_001 and 079_001
    prefights); the refusal happens before the readiness PENDING
    marker is committed, before the content COW disable, and before
    any migration step, so readiness, COW state, grants, canonical
    and pending rows, snapshot, manifest and retention history are
    left exactly as found.  The 081_001 Alembic downgrade body is the
    second line of defense for direct migration invocations.
    """
    if await connection.fetchval(
        "SELECT to_regclass('control.heading_review_retention') IS NULL"
    ):
        return
    raise BootstrapStateError(_DOWNGRADE_RETAINED_HEADING_REVIEW_FACTS)


async def _assert_collection_projection_retention_downgrade(
    connection: Any,
) -> None:
    """Operator-path preflight for the retained collection projection
    inputs.

    The operator always downgrades to base, so ANY head retaining
    the 084_001 retained collection projection inputs - the current
    head or a later one - is checked before effects: retained rows
    bind the review evidence to the exact snapshot and manifest
    identity, and removing the surface while rows exist would leave
    that evidence uninterpretable.  The check is CONDITIONAL on
    live state (the safe rollback contract of this revision): an
    empty retention table refuses nothing at the operator preflight
    - the 081 retained heading facts guard still refuses any
    operator downgrade on a hardened deployment first - and the
    084_001 Alembic downgrade body is the conditional line of
    defense for direct migration invocations.  The check reads
    product catalog metadata only (table presence and row count,
    like the 083_001 preflight); the refusal happens before the
    readiness PENDING marker is committed, before the content COW
    disable, and before any migration step, so readiness, COW
    state, grants, canonical and pending rows and the retention
    history are left exactly as found.
    """
    if await connection.fetchval(
        "SELECT to_regclass('control.collection_projection_review_retention') IS NULL"
    ):
        return
    if await connection.fetchval(
        "SELECT EXISTS (SELECT 1 FROM control.collection_projection_review_retention)"
    ):
        raise BootstrapStateError(_DOWNGRADE_RETAINED_COLLECTION_PROJECTION_INPUTS)


async def _assert_field_definition_patch_row_effects_downgrade(
    connection: Any,
) -> None:
    """Operator-path preflight for the field-definition patch row
    effect facts.

    The operator always downgrades to base, so ANY head retaining the
    085_001 field-definition patch row effect facts - the current head
    or a later one - is checked before effects: recorded fact rows
    bind the decisive Agent field write's effective row transition to
    the exact server operation and its trusted completion, and
    removing the capture surface while rows exist would leave that
    evidence uninterpretable.  The check is CONDITIONAL on live state
    (the safe rollback contract of this revision): an empty facts
    table refuses nothing at the operator preflight, and the 085_001
    Alembic downgrade body is the conditional line of defense for
    direct migration invocations.  The check reads product catalog
    metadata only (table presence and row count, like the 083_001
    preflight); the refusal happens before the readiness PENDING
    marker is committed, before the content COW disable, and before
    any migration step, so readiness, COW state, grants, canonical
    and pending rows and the fact history are left exactly as found.
    """
    if await connection.fetchval(
        "SELECT to_regclass('audit.field_definition_patch_row_effect') IS NULL"
    ):
        return
    if await connection.fetchval(
        "SELECT EXISTS (SELECT 1 FROM audit.field_definition_patch_row_effect)"
    ):
        raise BootstrapStateError(_DOWNGRADE_FIELD_DEFINITION_PATCH_ROW_EFFECTS)


async def _assert_retained_field_definition_patch_effects_downgrade(
    connection: Any,
) -> None:
    """Operator-path preflight for the retained field definition
    patch effects.

    The operator always downgrades to base, so ANY head retaining
    the 086_001 retained field definition patch effects - the
    current head or a later one - is checked before effects:
    retained rows bind the review evidence to the exact snapshot
    and manifest identity, and removing the surface while rows
    exist would leave that evidence uninterpretable.  The check is
    CONDITIONAL on live state (the safe rollback contract of this
    revision): an empty retention table refuses nothing at the
    operator preflight - the 081 retained heading facts guard
    still refuses any operator downgrade on a hardened deployment
    first - and the 086_001 Alembic downgrade body is the
    conditional line of defense for direct migration invocations.
    The check reads product catalog metadata only (table presence
    and row count, like the 083_001 preflight); the refusal
    happens before the readiness PENDING marker is committed,
    before the content COW disable, and before any migration step,
    so readiness, COW state, grants, canonical and pending rows
    and the retention history are left exactly as found.
    """
    if await connection.fetchval(
        "SELECT to_regclass('control.field_definition_review_retention') IS NULL"
    ):
        return
    if await connection.fetchval(
        "SELECT EXISTS (SELECT 1 FROM control.field_definition_review_retention)"
    ):
        raise BootstrapStateError(_DOWNGRADE_RETAINED_FIELD_DEFINITION_PATCH_EFFECTS)


async def _assert_collection_view_field_input_downgrade(
    connection: Any,
) -> None:
    """Operator-path preflight for the collection-view field input facts.

    The operator always downgrades to base, so ANY head retaining the
    083_001 collection-view field input facts - the current head or a
    later one - is checked before effects: recorded fact rows bind the
    validator's effective field inputs to the exact server operation
    and its trusted completion, and removing the capture surface while
    rows exist would leave that evidence uninterpretable.  The check is
    CONDITIONAL on live state (the safe rollback contract of this
    revision): an empty facts table refuses nothing at the operator
    preflight, and the 083_001 Alembic downgrade body is the conditional
    line of defense for direct migration invocations.  The check reads
    product catalog metadata only (table presence and row count, like
    the retained-v2 preflight); the refusal happens before the
    readiness PENDING marker is committed, before the content COW
    disable, and before any migration step, so readiness, COW state,
    grants, canonical and pending rows and the fact history are left
    exactly as found.
    """
    if await connection.fetchval(
        "SELECT to_regclass('audit.collection_view_field_input') IS NULL"
    ):
        return
    if await connection.fetchval(
        "SELECT EXISTS (SELECT 1 FROM audit.collection_view_field_input)"
    ):
        raise BootstrapStateError(_DOWNGRADE_COLLECTION_VIEW_FIELD_INPUT)


async def _assert_no_heading_row_effect_downgrade(
    connection: Any,
) -> None:
    """Operator-path preflight for the heading row effect refusal.

    The operator always downgrades to base, so ANY head retaining the
    080_001 heading row effect pilot - the current head or a later one -
    must refuse before effects: restoring the unrecording 060/062
    definer bodies would leave the 080-era ``audit.heading_row_effect``
    rows (exact DML image pairs bound to operation identity)
    uninterpretable against the restored bodies.  The check reads
    product catalog metadata only (facts table presence, like the
    retained-v2 and reviewed-operation-binding prefights); the refusal
    happens before the readiness PENDING marker is committed, before
    the content COW disable, and before any migration step, so
    readiness, COW state, grants, canonical and pending rows and the
    fact history are left exactly as found.  The 080_001 Alembic
    downgrade body is the second line of defense for direct migration
    invocations.
    """
    if await connection.fetchval(
        "SELECT to_regclass('audit.heading_row_effect') IS NULL"
    ):
        return
    raise BootstrapStateError(_DOWNGRADE_HEADING_ROW_EFFECT)


async def _assert_no_reviewed_operation_binding_downgrade(
    connection: Any,
) -> None:
    """Operator-path preflight for the reviewed-operation-binding refusal.

    The operator always downgrades to base, so ANY head retaining the
    079_001 reviewed operation binding - the current head or a later
    one - must refuse before effects: restoring the pre-079 accept
    entry points (digest-less approval and the actorless inner enqueue)
    and the companion-less completion EXECUTE would leave the 079-era
    ``control.review_operation_manifest`` rows and the 079-era
    ``audit.promotion`` receipts (applied operation IDs plus both
    approval digests) uninterpretable, and the restored entry points
    could approve a snapshot whose companion was already revoked.  The
    check reads product catalog metadata only (companion table presence
    plus 079-era receipt rows, like the retained-v2 preflight); the
    refusal happens before the readiness PENDING marker is committed,
    before the content COW disable, and before any migration step, so
    readiness, COW state, grants, canonical and pending rows, manifest,
    snapshot and audit history are left exactly as found.  The 079_001
    Alembic downgrade body is the second line of defense for direct
    migration invocations.
    """
    if await connection.fetchval(
        "SELECT to_regclass('control.review_operation_manifest') IS NULL"
    ):
        return
    raise BootstrapStateError(_DOWNGRADE_REVIEWED_OPERATION_BINDING)


async def downgrade(settings: BootstrapSettings) -> None:
    async with owner_connection(
        settings.resolved_owner_dsn(), expected_database=settings.expected_database
    ) as connection:
        executor = AsyncpgExecutor(connection)
        revision = await connection.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
        await _assert_no_retained_heading_review_facts_downgrade(connection)
        await _assert_collection_projection_retention_downgrade(connection)
        await _assert_field_definition_patch_row_effects_downgrade(connection)
        await _assert_retained_field_definition_patch_effects_downgrade(connection)
        await _assert_collection_view_field_input_downgrade(connection)
        await _assert_no_heading_row_effect_downgrade(connection)
        await _assert_no_reviewed_operation_binding_downgrade(connection)
        await _assert_no_completion_provenance_downgrade(connection)
        await _assert_no_media_isolation_downgrade(revision)
        await _assert_downgrade_compatible(connection, executor, revision)
        await _assert_no_retained_v2_snapshots(connection)
        cow_status = await get_cow_status(executor, schema="content")
        if cow_status["enabled"]:
            async with connection.transaction():
                await _mark_downgrade_unready(connection)
                await disable_cow_schema(executor, schema="content")
        else:
            await _mark_downgrade_unready(connection)
    try:
        await run_migration(
            settings.resolved_owner_dsn(),
            expected_database=settings.expected_database,
            operation="downgrade",
            revision="base",
        )
    except Exception as error:
        raise BootstrapStateError(_DOWNGRADE_FAILURE) from error


async def rebuild(settings: BootstrapSettings) -> None:
    await downgrade(settings)
    await upgrade(settings)


async def status(settings: BootstrapSettings) -> BootstrapStatus:
    async with owner_connection(
        settings.resolved_owner_dsn(), expected_database=settings.expected_database
    ) as connection:
        revision = await connection.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
        row = await connection.fetchrow(
            "SELECT readiness_state, content_object_count, "
            "content_object_fingerprint, foundation_object_count, "
            "foundation_object_fingerprint, foundation_deployed, foundation_hardened, "
            "foundation_privileges_validated, product_privileges_validated, safe "
            "FROM control.bootstrap_readiness WHERE singleton"
        )
        if row is None:
            raise BootstrapStateError("bootstrap readiness marker is missing")
        return BootstrapStatus(
            revision,
            ReadinessState(row[0]),
            int(row[1]),
            row[2],
            int(row[3]),
            row[4],
            *map(bool, row[5:]),
        )


async def _mark_pending(connection: Any, *, deployed: bool = False) -> None:
    await connection.execute(
        "UPDATE control.bootstrap_readiness SET "
        "migration_revision = $1, foundation_distribution = $2, "
        "foundation_version = $3, readiness_state = 'PENDING', "
        "content_object_count = 0, content_object_fingerprint = NULL, "
        "foundation_object_count = 0, foundation_object_fingerprint = NULL, "
        "foundation_deployed = $4, foundation_hardened = FALSE, "
        "foundation_privileges_validated = FALSE, "
        "product_privileges_validated = FALSE, safe = FALSE, "
        "updated_at = CURRENT_TIMESTAMP "
        "WHERE singleton",
        migration_heads()[0],
        FOUNDATION_DISTRIBUTION,
        FOUNDATION_VERSION,
        deployed,
    )


async def reconcile(
    settings: BootstrapSettings, *, failure_point: FailurePoint | None = None
) -> BootstrapStatus:
    """Reconcile COW and grants; publish `safe` only as the last transaction step."""

    expected_head = migration_heads()
    if len(expected_head) != 1:
        raise BootstrapStateError("the migration graph does not have one head")

    async with owner_connection(
        settings.resolved_owner_dsn(), expected_database=settings.expected_database
    ) as connection:
        current = await connection.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
        if current != expected_head[0]:
            raise BootstrapStateError("the database is not at the required migration")

        async with connection.transaction():
            await _mark_pending(connection)

        async with connection.transaction():
            executor = AsyncpgExecutor(connection)
            await deploy_cow_functions(executor)
            await revoke_public_foundation_access(connection)
            await _mark_pending(connection, deployed=True)

        async with connection.transaction():
            executor = AsyncpgExecutor(connection)
            await enable_cow_schema(
                executor,
                schema="content",
                allow_deferred_fks=True,
                allow_unsafe_canonical_writes=False,
            )
            inventory = await content_object_inventory(connection)
            foundation_inventory = await foundation_object_inventory(connection)
            if not foundation_inventory:
                raise BootstrapStateError("foundation deployment inventory is empty")
            if not inventory:
                await apply_product_privileges(
                    connection, readiness_state=ReadinessState.EMPTY_SAFE
                )
                product = await verify_database_privileges(
                    connection, readiness_state=ReadinessState.EMPTY_SAFE
                )
                if not product.safe:
                    raise BootstrapStateError(
                        "safe-empty privilege validation failed: "
                        + "; ".join(product.violations)
                    )
                final_state = ReadinessState.EMPTY_SAFE
                final_inventory = inventory
                foundation_hardened = False
                foundation_validated = False
            else:
                try:
                    hardened = await harden_cow_schema(
                        executor,
                        schema="content",
                        runtime_roles=list(RUNTIME_ROLES),
                        reviewer_roles=list(REVIEWER_ROLES),
                    )
                except ValueError as error:
                    raise BootstrapStateError(
                        "foundation hardening rejected non-empty content"
                    ) from error
                if not hardened["safe"]:
                    raise BootstrapStateError("foundation hardening validation failed")
                if failure_point == "after-harden":
                    raise BootstrapStateError("injected failure after hardening")

                await apply_product_privileges(
                    connection, readiness_state=ReadinessState.HARDENED
                )
                for fn in (
                    "slaif_content_type_create(uuid,text,jsonb,text,jsonb)",
                    "slaif_content_type_list(uuid)",
                    "slaif_content_type_get(uuid)",
                    "slaif_content_type_update(uuid,jsonb,text,jsonb)",
                    "slaif_content_type_delete(uuid)",
                    "slaif_field_definition_create(uuid,text,text,text,boolean,boolean,integer,integer,jsonb,jsonb)",
                    "slaif_field_definition_list(uuid)",
                    "slaif_field_definition_get(uuid)",
                    "slaif_field_definition_update(uuid,text,boolean,boolean,integer,integer,jsonb,jsonb)",
                    "slaif_field_definition_delete(uuid)",
                    "slaif_content_item_create(uuid,uuid,text,text,jsonb,integer)",
                    "slaif_content_item_list(uuid,uuid)",
                    "slaif_content_item_get(uuid)",
                    "slaif_content_item_update(uuid,text,text,jsonb,integer,text)",
                    "slaif_content_item_delete(uuid,integer)",
                    "slaif_collection_view_create(uuid,text,jsonb,jsonb,jsonb,jsonb)",
                    "slaif_collection_view_list(uuid)",
                    "slaif_collection_view_get(uuid)",
                    "slaif_collection_view_update(uuid,jsonb,jsonb,jsonb,jsonb)",
                    "slaif_collection_view_delete(uuid)",
                    "slaif_navigation_create(uuid,text,text,jsonb)",
                    "slaif_navigation_list(uuid)",
                    "slaif_navigation_get(uuid)",
                    "slaif_navigation_update(uuid,text,jsonb)",
                    "slaif_navigation_delete(uuid)",
                    "slaif_locale_create(uuid,text,boolean,boolean,integer,jsonb)",
                    "slaif_locale_list(uuid)",
                    "slaif_locale_get(uuid,uuid)",
                    "slaif_locale_update(uuid,uuid,text,boolean,boolean,integer,jsonb,integer)",
                    "slaif_locale_delete(uuid,uuid,integer)",
                    "slaif_navigation_item_create(uuid,uuid,uuid,uuid,text,text,jsonb,text,integer)",
                    "slaif_navigation_item_list(uuid,uuid)",
                    "slaif_navigation_item_get(uuid,uuid)",
                    "slaif_navigation_item_update(uuid,uuid,uuid,uuid,text,text,jsonb,text,integer,integer)",
                    "slaif_navigation_item_delete(uuid,uuid,integer)",
                    "slaif_redirect_create(uuid,text,text,integer,text)",
                    "slaif_redirect_list(uuid)",
                    "slaif_redirect_get(uuid,uuid)",
                    "slaif_redirect_update(uuid,uuid,text,text,integer,text,integer)",
                    "slaif_redirect_delete(uuid,uuid,integer)",
                    "slaif_proposed_side_effect_create(uuid,uuid,text,jsonb)",
                    "slaif_proposed_side_effect_list(uuid,uuid)",
                    "slaif_theme_get(uuid)",
                    "slaif_theme_update(uuid,jsonb,jsonb,jsonb,jsonb)",
                    "slaif_theme_validate_groups(jsonb,jsonb,jsonb,jsonb)",
                    "slaif_theme_default(uuid)",
                    "slaif_theme_project(uuid)",
                    "slaif_page_style_get(uuid,uuid)",
                    "slaif_page_style_update(uuid,uuid,integer,jsonb,jsonb,jsonb,jsonb,text[])",
                    "slaif_page_create(uuid,text,text,text,text)",
                    "slaif_page_list(uuid)",
                    "slaif_page_get(uuid)",
                    "slaif_page_update(uuid,text,text,text,integer)",
                    "slaif_page_delete(uuid)",
                    "slaif_composition_node_add(uuid,uuid,text,uuid,text,integer,jsonb)",
                    "slaif_composition_node_update(uuid,jsonb,text,integer)",
                    "slaif_composition_node_move(uuid,uuid,text,integer)",
                    "slaif_composition_node_delete(uuid)",
                    "slaif_composition_list(uuid)",
                    # 077_001 dropped the unwired legacy canonical creator
                    # slaif_media_create: it must not be re-granted here,
                    # and its absence is the durable confinement.
                    "slaif_media_list(uuid)",
                    "slaif_media_get(uuid)",
                    "slaif_media_update(uuid,text,jsonb)",
                    "slaif_media_delete(uuid)",
                ):
                    await executor.execute(
                        f"GRANT EXECUTE ON FUNCTION content.{fn} "
                        "TO slaif_editor_runtime, slaif_control"
                    )
                foundation = await validate_cow_schema_privileges(
                    executor,
                    schema="content",
                    runtime_roles=list(RUNTIME_ROLES),
                    reviewer_roles=list(REVIEWER_ROLES),
                )
                product = await verify_database_privileges(
                    connection, readiness_state=ReadinessState.HARDENED
                )
                if not foundation["safe"] or not product.safe:
                    violations = [
                        *(str(item) for item in foundation["violations"]),
                        *product.violations,
                    ]
                    raise BootstrapStateError(
                        "database privilege validation failed: " + "; ".join(violations)
                    )
                final_state = ReadinessState.HARDENED
                final_inventory = await content_object_inventory(connection)
                if not final_inventory:
                    raise BootstrapStateError(
                        "hardened content inventory is unexpectedly empty"
                    )
                foundation_hardened = True
                foundation_validated = True

            if failure_point == "before-marker":
                raise BootstrapStateError("injected failure before readiness marker")

            await connection.execute(
                "UPDATE control.bootstrap_readiness SET "
                "migration_revision = $1, foundation_distribution = $2, "
                "foundation_version = $3, readiness_state = $4, "
                "content_object_count = $5, content_object_fingerprint = $6, "
                "foundation_object_count = $7, foundation_object_fingerprint = $8, "
                "foundation_deployed = TRUE, foundation_hardened = $9, "
                "foundation_privileges_validated = $10, "
                "product_privileges_validated = TRUE, safe = TRUE, "
                "updated_at = CURRENT_TIMESTAMP WHERE singleton",
                expected_head[0],
                FOUNDATION_DISTRIBUTION,
                FOUNDATION_VERSION,
                final_state.value,
                len(final_inventory),
                (
                    content_inventory_fingerprint(final_inventory)
                    if final_inventory
                    else None
                ),
                len(foundation_inventory),
                content_inventory_fingerprint(foundation_inventory),
                foundation_hardened,
                foundation_validated,
            )

    return await status(settings)


async def validate(
    settings: BootstrapSettings,
) -> tuple[BootstrapStatus, PrivilegeValidation]:
    async with owner_connection(
        settings.resolved_owner_dsn(), expected_database=settings.expected_database
    ) as connection:
        marker = await status_on_connection(connection)
        if marker.state is ReadinessState.PENDING:
            return marker, PrivilegeValidation(
                safe=False, violations=("marker/readiness-state/pending",)
            )

        product = await verify_database_privileges(
            connection, readiness_state=marker.state
        )
        marker_metadata = await connection.fetchrow(
            "SELECT migration_revision, foundation_distribution, foundation_version "
            "FROM control.bootstrap_readiness WHERE singleton"
        )
        metadata_matches = marker_metadata is not None and tuple(marker_metadata) == (
            marker.revision,
            FOUNDATION_DISTRIBUTION,
            FOUNDATION_VERSION,
        )
        inventory = await content_object_inventory(connection)
        foundation_inventory = await foundation_object_inventory(connection)
        inventory_matches = marker.content_object_count == len(
            inventory
        ) and marker.content_object_fingerprint == (
            content_inventory_fingerprint(inventory) if inventory else None
        )
        foundation_inventory_matches = marker.foundation_object_count == len(
            foundation_inventory
        ) and marker.foundation_object_fingerprint == (
            content_inventory_fingerprint(foundation_inventory)
            if foundation_inventory
            else None
        )
        if (
            not metadata_matches
            or not inventory_matches
            or not foundation_inventory_matches
        ):
            product = PrivilegeValidation(
                safe=False,
                violations=product.violations
                + tuple(
                    violation
                    for matches, violation in (
                        (
                            metadata_matches,
                            "marker/version-metadata/state-mismatch",
                        ),
                        (
                            inventory_matches,
                            "marker/content-object-inventory/state-mismatch",
                        ),
                        (
                            foundation_inventory_matches,
                            "marker/foundation-object-inventory/state-mismatch",
                        ),
                    )
                    if not matches
                ),
            )
        if marker.state is ReadinessState.HARDENED:
            executor = AsyncpgExecutor(connection)
            foundation_violations: tuple[str, ...]
            try:
                foundation_validation = await validate_cow_schema_privileges(
                    executor,
                    schema="content",
                    runtime_roles=list(RUNTIME_ROLES),
                    reviewer_roles=list(REVIEWER_ROLES),
                )
            except (RuntimeError, ValueError):
                foundation_violations = ("validation-rejected-current-content",)
            else:
                foundation_violations = tuple(
                    str(item) for item in foundation_validation["violations"]
                )
                if not foundation_validation["safe"] and not foundation_violations:
                    foundation_violations = ("unsafe",)
            if foundation_violations:
                product = PrivilegeValidation(
                    safe=False,
                    violations=product.violations
                    + tuple(
                        f"foundation/privileges/{item}"
                        for item in foundation_violations
                    ),
                )
        facts_match = (
            marker.foundation_deployed
            and marker.product_privileges_validated
            and metadata_matches
            and inventory_matches
            and foundation_inventory_matches
            and (
                (
                    marker.state is ReadinessState.EMPTY_SAFE
                    and not marker.foundation_hardened
                    and not marker.foundation_privileges_validated
                )
                or (
                    marker.state is ReadinessState.HARDENED
                    and marker.foundation_hardened
                    and marker.foundation_privileges_validated
                )
            )
        )
        if not facts_match or marker.safe != product.safe:
            product = PrivilegeValidation(
                safe=False,
                violations=product.violations + ("marker/safe/state-mismatch",),
            )
        return marker, product


async def status_on_connection(connection: Any) -> BootstrapStatus:
    revision = await connection.fetchval(
        "SELECT version_num::text FROM control.alembic_version"
    )
    row = await connection.fetchrow(
        "SELECT readiness_state, content_object_count, content_object_fingerprint, "
        "foundation_object_count, foundation_object_fingerprint, "
        "foundation_deployed, foundation_hardened, "
        "foundation_privileges_validated, product_privileges_validated, safe "
        "FROM control.bootstrap_readiness WHERE singleton"
    )
    if row is None:
        raise BootstrapStateError("bootstrap readiness marker is missing")
    return BootstrapStatus(
        revision,
        ReadinessState(row[0]),
        int(row[1]),
        row[2],
        int(row[3]),
        row[4],
        *map(bool, row[5:]),
    )


__all__ = [
    "BootstrapStateError",
    "BootstrapStatus",
    "SetupTokenAction",
    "SetupTokenResult",
    "SetupTokenStatus",
    "compose_bootstrap",
    "downgrade",
    "ensure_setup_token",
    "ensure_demo_site",
    "provision",
    "rebuild",
    "reconcile",
    "revoke_setup_token",
    "rotate_setup_token",
    "setup_token_status",
    "status",
    "upgrade",
    "validate",
]
