"""Product-owned PostgreSQL privilege application and effective verification."""

# ruff: noqa: E501 -- SQL identity signatures remain inspectable

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

import asyncpg

from .readiness import ReadinessState
from .roles import (
    OWNER_ROLE,
    REVIEWER_ROLES,
    ROLE_NAMES,
    RUNTIME_ROLES,
    quote_identifier,
)

PRODUCT_SCHEMAS = ("control", "content", "audit")
READ_ROLES = ("slaif_public_reader", "slaif_preview_reader")
# The foundation's controlled reviewer function surface (agent-cow-
# postgresql 0.2.1 hardening set): the exact agentcow EXECUTEs the
# reviewer role receives. Every function is SECURITY DEFINER owned by
# the setup owner, so no table grants accompany the surface.
FOUNDATION_REVIEWER_FUNCTIONS = (
    ("get_cow_dirty_tables", "text, uuid"),
    ("get_cow_primary_key_columns", "text, text"),
    ("get_cow_session_operations", "text, uuid"),
    ("get_cow_dependencies", "text, uuid"),
    ("_cow_fk_edges", "text, text[]"),
    ("get_cow_conflicts", "text, text, text[], uuid, uuid[], boolean"),
    ("commit_cow", "text, text, text[], uuid, uuid[], text"),
    ("commit_cow_upsert", "text, text, text[], uuid, uuid[], text"),
    ("commit_cow_delete", "text, text, text[], uuid, uuid[], text"),
    ("commit_cow_cleanup", "text, text, uuid, uuid[]"),
    ("discard_cow", "text, text, uuid, uuid[]"),
    ("_cow_lock_session", "text, uuid"),
    ("_cow_operation_tables", "text, uuid, uuid[]"),
)
NO_CONTENT_ROLES = (
    "slaif_control",
    "slaif_scheduler",
    "slaif_media",
    "slaif_gc",
)
ALLOWED_CLEAN_RELATIONS = {
    ("control", "alembic_version"),
    ("control", "bootstrap_readiness"),
    ("control", "installation_state"),
    ("control", "platform_administrator"),
    ("control", "user_account"),
    ("control", "user_session"),
    ("control", "site"),
    ("control", "site_domain"),
    ("control", "site_policy"),
    ("control", "permission"),
    ("control", "human_role"),
    ("control", "human_role_permission"),
    ("control", "site_membership"),
    ("control", "site_membership_permission_override"),
    ("control", "browser_run"),
    ("control", "browser_idempotency"),
    ("control", "browser_artifact"),
    ("control", "review_job"),
    ("control", "review_snapshot"),
    ("audit", "browser_event"),
    ("audit", "human_agent_session"),
}
FOUNDATION_SCHEMA = "agentcow"
CONTROL_READINESS_FUNCTION = "slaif_control_readiness"
CONTROL_SETUP_STATUS_FUNCTION = "slaif_setup_status"
CONTROL_ROLE = "slaif_control"
CAPABILITY_READ_RELATIONS = ("workspace", "capability")
CAPABILITY_READ_ROLES = (CONTROL_ROLE,)
AGENT_CONTROL_FUNCTIONS = {
    (
        "slaif_component_catalog",
        "",
    ): "",
    (
        "slaif_agent_capability_authenticate",
        "p_public_id text",
    ): "text",
    (
        "slaif_agent_idempotency_begin",
        "p_capability_id uuid, p_workspace_id uuid, p_idempotency_key text, "
        "p_request_digest text, p_operation_id uuid",
    ): "uuid, uuid, text, text, uuid",
    (
        "slaif_agent_idempotency_complete",
        "p_capability_id uuid, p_workspace_id uuid, p_idempotency_key text, "
        "p_request_digest text, p_operation_id uuid, p_status_code integer, "
        "p_response_body jsonb, p_resource_type text, p_resource_id uuid, "
        "p_site_id uuid",
    ): "uuid, uuid, text, text, uuid, integer, jsonb, text, uuid, uuid",
    (
        "slaif_agent_idempotency_complete",
        "p_capability_id uuid, p_workspace_id uuid, p_idempotency_key text, "
        "p_request_digest text, p_operation_id uuid, p_status_code integer, "
        "p_response_body jsonb, p_resource_type text, p_resource_id uuid, "
        "p_site_id uuid, p_action text, p_http_method text, "
        "p_quota_kind text",
    ): (
        "uuid, uuid, text, text, uuid, integer, jsonb, text, uuid, uuid, "
        "text, text, text"
    ),
    (
        "slaif_agent_idempotency_complete_no_effect",
        "p_capability_id uuid, p_workspace_id uuid, p_idempotency_key text, "
        "p_request_digest text, p_operation_id uuid, p_status_code integer, "
        "p_response_body jsonb, p_resource_type text, p_resource_id uuid, "
        "p_site_id uuid",
    ): "uuid, uuid, text, text, uuid, integer, jsonb, text, uuid, uuid",
    (
        "slaif_agent_browser_run_begin",
        "p_capability_id uuid, p_site_id uuid, p_workspace_id uuid, "
        "p_delegator_id uuid, p_idempotency_key text, p_request_digest text, "
        "p_operation_id uuid, p_run_id uuid, p_contract_version text, "
        "p_route text, p_route_digest text, p_target text, p_evidence text[], "
        "p_reserved_screenshots integer, p_reserved_artifact_bytes bigint, "
        "p_reserved_routes integer, p_duration_seconds integer",
    ): (
        "uuid, uuid, uuid, uuid, text, text, uuid, uuid, text, text, text, text, "
        "text[], integer, bigint, integer, integer"
    ),
    (
        "slaif_agent_browser_run_get",
        "p_capability_id uuid, p_site_id uuid, p_workspace_id uuid, "
        "p_delegator_id uuid, p_run_id uuid",
    ): "uuid, uuid, uuid, uuid, uuid",
    (
        "slaif_agent_browser_artifact_list",
        "p_capability_id uuid, p_site_id uuid, p_workspace_id uuid, "
        "p_delegator_id uuid, p_run_id uuid",
    ): "uuid, uuid, uuid, uuid, uuid",
    (
        "slaif_agent_browser_run_claim",
        "p_lease_id uuid, p_lease_seconds integer",
    ): "uuid, integer",
    (
        "slaif_agent_browser_run_renew",
        "p_run_id uuid, p_lease_id uuid, p_lease_seconds integer",
    ): "uuid, uuid, integer",
    (
        "slaif_agent_browser_run_release",
        "p_run_id uuid, p_lease_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_browser_run_complete",
        "p_run_id uuid, p_lease_id uuid, p_state text, p_summary jsonb, "
        "p_error_code text, p_error_message text",
    ): "uuid, uuid, text, jsonb, text, text",
    (
        "slaif_agent_browser_artifact_register",
        "p_run_id uuid, p_lease_id uuid, p_artifact_id uuid, p_kind text, "
        "p_worker_request_id uuid, p_mime_type text, p_sha256 text, "
        "p_size_bytes bigint, p_target text, p_route_digest text, "
        "p_expires_at timestamp with time zone",
    ): (
        "uuid, uuid, uuid, text, uuid, text, text, bigint, text, text, "
        "timestamp with time zone"
    ),
    (
        "slaif_agent_browser_artifact_retrieve",
        "p_capability_id uuid, p_site_id uuid, p_workspace_id uuid, "
        "p_delegator_id uuid, p_run_id uuid, p_artifact_id uuid",
    ): "uuid, uuid, uuid, uuid, uuid, uuid",
    ("slaif_agent_capability_context", "p_public_id text"): "text",
    (
        "slaif_agent_quota_consume",
        "p_capability_id uuid, p_workspace_id uuid, p_kind text",
    ): "uuid, uuid, text",
    (
        "slaif_human_session_review_artifact_list",
        "p_public_id text, p_secret_digest bytea, p_run_id uuid",
    ): "text, bytea, uuid",
    (
        "slaif_human_session_review_artifact_retrieve",
        "p_public_id text, p_secret_digest bytea, p_run_id uuid, p_artifact_id uuid",
    ): "text, bytea, uuid, uuid",
}
MEDIA_CONTROL_FUNCTIONS = {
    (
        "slaif_media_authorize",
        "p_public_id text, p_session_digest bytea, p_csrf_digest bytea, "
        "p_site_id uuid, p_permission text, p_state_changing boolean",
    ): "text, bytea, bytea, uuid, text, boolean",
    (
        "slaif_media_workspace_assert",
        "p_workspace_id uuid, p_human_user_id uuid, p_site_id uuid, "
        "p_human_session_id uuid, p_permission text, p_operation_id uuid",
    ): "uuid, uuid, uuid, uuid, text, uuid",
    (
        "slaif_media_idempotency_begin",
        "p_workspace_id uuid, p_human_user_id uuid, p_site_id uuid, "
        "p_human_session_id uuid, p_permission text, p_key text, "
        "p_digest text, p_operation_id uuid",
    ): "uuid, uuid, uuid, uuid, text, text, text, uuid",
    (
        "slaif_media_idempotency_complete",
        "p_workspace_id uuid, p_human_user_id uuid, p_site_id uuid, "
        "p_human_session_id uuid, p_permission text, p_key text, "
        "p_digest text, p_operation_id uuid, p_status integer, p_body jsonb, "
        "p_action text, p_resource_type text, p_resource_id uuid",
    ): (
        "uuid, uuid, uuid, uuid, text, text, text, uuid, integer, jsonb, "
        "text, text, uuid"
    ),
    (
        "slaif_review_media_authorize",
        "p_public_id text, p_secret_digest bytea, p_snapshot_id uuid, p_media_id uuid",
    ): "text, bytea, uuid, uuid",
    (
        "slaif_media_preview_read",
        "p_public_id text, p_secret_digest bytea, p_site_id uuid, "
        "p_workspace_id uuid, p_media_id uuid, p_idle_seconds integer, "
        "p_touch_interval_seconds integer, p_recent_auth_seconds integer",
    ): "text, bytea, uuid, uuid, uuid, integer, integer, integer",
    (
        "slaif_media_bound_preview_read",
        "p_credential_digest text, p_media_id uuid",
    ): "text, uuid",
}
MEDIA_CONTENT_FUNCTIONS = {
    (
        "slaif_media_asset_register",
        "p_site_id uuid, p_uploaded_by uuid, p_session_id uuid, "
        "p_permission text, p_filename text, p_mime_type text, p_size bigint, "
        "p_hash text, p_storage_key text, p_alt_text text, p_metadata jsonb, "
        "p_workspace_id uuid, p_human_user_id uuid",
    ): (
        "uuid, uuid, uuid, text, text, text, bigint, text, text, text, "
        "jsonb, uuid, uuid"
    ),
    (
        "slaif_media_asset_get",
        "p_site_id uuid, p_media_id uuid, p_human_user_id uuid, "
        "p_session_id uuid, p_permission text, p_workspace_id uuid",
    ): "uuid, uuid, uuid, uuid, text, uuid",
    ("slaif_media_public_get", "p_hash text"): "text",
    (
        "slaif_media_public_fetch",
        "p_site_id uuid, p_media_id uuid",
    ): "uuid, uuid",
}
# The publication-derived promotion helper (077_001): EXECUTE belongs to
# the separately authorized reviewer transaction only (the review worker
# login's effective role), never to an agent-facing or runtime process.
# It is deliberately NOT part of MEDIA_CONTENT_FUNCTIONS so the media
# service re-grant below cannot reach it, and the verifier excludes it
# from the broad HARDENED content-model editor/control allowance.
REVIEWER_CONTENT_FUNCTIONS = {
    (
        "slaif_media_publicize_promoted",
        "p_site_id uuid, p_media_ids uuid[]",
    ): "uuid, uuid[]",
}
AGENT_CONTENT_FUNCTIONS = {
    (
        "slaif_agent_content_type_list",
        "p_site_id uuid",
    ): "uuid",
    (
        "slaif_agent_content_type_get",
        "p_site_id uuid, p_type_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_field_definition_list",
        "p_site_id uuid, p_type_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_content_item_list",
        "p_site_id uuid, p_type_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_content_item_get",
        "p_site_id uuid, p_item_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_page_list",
        "p_site_id uuid",
    ): "uuid",
    (
        "slaif_agent_page_get",
        "p_site_id uuid, p_page_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_page_style_get",
        "p_site_id uuid, p_page_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_redirect_list",
        "p_site_id uuid",
    ): "uuid",
    (
        "slaif_agent_redirect_get",
        "p_site_id uuid, p_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_redirect_create",
        "p_site_id uuid, p_source text, p_target text, p_status integer, p_locale text",
    ): "uuid, text, text, integer, text",
    (
        "slaif_agent_redirect_update",
        "p_site_id uuid, p_id uuid, p_source text, p_target text, p_status integer, p_locale text, p_expected integer",
    ): "uuid, uuid, text, text, integer, text, integer",
    (
        "slaif_agent_redirect_delete",
        "p_site_id uuid, p_id uuid, p_expected integer",
    ): "uuid, uuid, integer",
    (
        "slaif_agent_composition_list",
        "p_site_id uuid, p_page_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_media_list",
        "p_site_id uuid",
    ): "uuid",
    (
        "slaif_agent_content_type_create",
        "p_site_id uuid, p_key text, p_labels jsonb, "
        "p_slug_pattern text, p_settings jsonb",
    ): "uuid, text, jsonb, text, jsonb",
    (
        "slaif_agent_content_type_update",
        "p_site_id uuid, p_type_id uuid, p_labels jsonb, p_slug_pattern text, p_settings jsonb, p_expected integer",
    ): "uuid, uuid, jsonb, text, jsonb, integer",
    (
        "slaif_agent_content_type_delete",
        "p_site_id uuid, p_type_id uuid, p_expected integer",
    ): "uuid, uuid, integer",
    (
        "slaif_agent_field_definition_create",
        "p_site_id uuid, p_type_id uuid, p_key text, p_label text, "
        "p_field_type text, p_required boolean, p_localized boolean, "
        "p_cardinality integer, p_position integer, p_validation jsonb, "
        "p_ui_options jsonb",
    ): "uuid, uuid, text, text, text, boolean, boolean, integer, integer, jsonb, jsonb",
    (
        "slaif_agent_field_definition_update",
        "p_site_id uuid, p_type_id uuid, p_field_id uuid, p_label text, p_required boolean, p_localized boolean, p_cardinality integer, p_position integer, p_validation jsonb, p_ui_options jsonb, p_expected integer",
    ): "uuid, uuid, uuid, text, boolean, boolean, integer, integer, jsonb, jsonb, integer",
    (
        "slaif_agent_field_definition_delete",
        "p_site_id uuid, p_type_id uuid, p_field_id uuid, p_expected integer",
    ): "uuid, uuid, uuid, integer",
    (
        "slaif_agent_content_item_create",
        "p_site_id uuid, p_type_id uuid, p_slug text, p_status text, p_values jsonb",
    ): "uuid, uuid, text, text, jsonb",
    (
        "slaif_agent_content_item_update",
        "p_site_id uuid, p_item_id uuid, p_slug text, p_status text, "
        "p_values jsonb, p_expected_row_version integer",
    ): "uuid, uuid, text, text, jsonb, integer",
    (
        "slaif_agent_content_item_delete",
        "p_site_id uuid, p_item_id uuid, p_expected_row_version integer",
    ): "uuid, uuid, integer",
    (
        "slaif_agent_content_item_translation_fields_for_write",
        "p_site_id uuid, p_item_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_content_item_translation_list",
        "p_site_id uuid, p_item_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_content_item_translation_get",
        "p_site_id uuid, p_item_id uuid, p_translation_id uuid",
    ): "uuid, uuid, uuid",
    (
        "slaif_agent_content_item_translation_create",
        "p_site_id uuid, p_item_id uuid, p_locale text, p_values jsonb",
    ): "uuid, uuid, text, jsonb",
    (
        "slaif_agent_content_item_translation_update",
        "p_site_id uuid, p_item_id uuid, p_translation_id uuid, p_locale text, p_values jsonb, p_expected_row_version integer",
    ): "uuid, uuid, uuid, text, jsonb, integer",
    (
        "slaif_agent_content_item_translation_delete",
        "p_site_id uuid, p_item_id uuid, p_translation_id uuid, p_expected_row_version integer",
    ): "uuid, uuid, uuid, integer",
    (
        "slaif_agent_item_relation_create",
        "p_site_id uuid, p_source uuid, p_field uuid, p_target uuid, p_position integer, p_metadata jsonb",
    ): "uuid, uuid, uuid, uuid, integer, jsonb",
    (
        "slaif_agent_item_relation_list",
        "p_site_id uuid, p_source uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_item_relation_get",
        "p_site_id uuid, p_source uuid, p_relation uuid",
    ): "uuid, uuid, uuid",
    (
        "slaif_agent_item_relation_update",
        "p_site_id uuid, p_source uuid, p_relation uuid, p_target uuid, p_position integer, p_metadata jsonb, p_expected integer",
    ): "uuid, uuid, uuid, uuid, integer, jsonb, integer",
    (
        "slaif_agent_item_relation_delete",
        "p_site_id uuid, p_source uuid, p_relation uuid, p_expected integer",
    ): "uuid, uuid, uuid, integer",
    (
        "slaif_agent_collection_view_create",
        "p_site_id uuid, p_type_id uuid, p_key text, p_filter jsonb, p_sort jsonb, p_projection jsonb, p_pagination jsonb, p_expected_definition integer",
    ): "uuid, uuid, text, jsonb, jsonb, jsonb, jsonb, integer",
    (
        "slaif_agent_collection_view_list",
        "p_site_id uuid, p_type_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_collection_view_get",
        "p_site_id uuid, p_view_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_collection_view_current",
        "p_site_id uuid, p_view_id uuid, p_scope text",
    ): "uuid, uuid, text",
    (
        "slaif_agent_collection_view_fields",
        "p_site_id uuid, p_type_id uuid, p_scope text",
    ): "uuid, uuid, text",
    (
        "slaif_agent_collection_view_update",
        "p_site_id uuid, p_view_id uuid, p_filter jsonb, p_sort jsonb, p_projection jsonb, p_pagination jsonb, p_expected_row_version integer, p_expected_definition integer",
    ): "uuid, uuid, jsonb, jsonb, jsonb, jsonb, integer, integer",
    (
        "slaif_agent_collection_view_delete",
        "p_site_id uuid, p_view_id uuid, p_expected integer",
    ): "uuid, uuid, integer",
    (
        "slaif_agent_page_create",
        "p_site_id uuid, p_slug text, p_title text, p_status text, "
        "p_locale text, p_parent_id uuid, p_route_template text",
    ): "uuid, text, text, text, text, uuid, text",
    (
        "slaif_agent_page_update",
        "p_site_id uuid, p_page_id uuid, p_slug text, p_title text, "
        "p_status text, p_locale text, p_route_template text, "
        "p_route_template_set boolean, p_expected integer",
    ): "uuid, uuid, text, text, text, text, text, boolean, integer",
    (
        "slaif_agent_page_move",
        "p_site_id uuid, p_page_id uuid, p_parent_id uuid, p_expected integer",
    ): "uuid, uuid, uuid, integer",
    (
        "slaif_agent_page_delete",
        "p_site_id uuid, p_page_id uuid, p_expected integer",
    ): "uuid, uuid, integer",
    (
        "slaif_agent_page_restore",
        "p_site_id uuid, p_page_id uuid, p_expected integer",
    ): "uuid, uuid, integer",
    (
        "slaif_agent_page_style_update",
        "p_site_id uuid, p_page_id uuid, p_expected integer, "
        "p_palette jsonb, p_typography jsonb, p_layout jsonb, p_shape jsonb, "
        "p_reset_tokens text[]",
    ): "uuid, uuid, integer, jsonb, jsonb, jsonb, jsonb, text[]",
    ("slaif_agent_region_list", "p_site_id uuid"): "uuid",
    (
        "slaif_agent_region_update",
        "p_site_id uuid, p_region_key text, p_expected integer, "
        "p_variant text, p_content jsonb",
    ): "uuid, text, integer, text, jsonb",
    (
        "slaif_agent_composition_node_add",
        "p_site_id uuid, p_page_id uuid, p_component_type text, "
        "p_parent_id uuid, p_slot_key text, p_order_key integer, p_props jsonb",
    ): "uuid, uuid, text, uuid, text, integer, jsonb",
    (
        "slaif_agent_component_list",
        "p_site_id uuid, p_page_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_component_get",
        "p_site_id uuid, p_component_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_component_create",
        "p_site_id uuid, p_page_id uuid, p_component_type text, p_parent_id uuid, "
        "p_slot_key text, p_before uuid, p_after uuid, p_props jsonb",
    ): "uuid, uuid, text, uuid, text, uuid, uuid, jsonb",
    (
        "slaif_agent_component_update",
        "p_site_id uuid, p_component_id uuid, p_props jsonb, p_expected integer",
    ): "uuid, uuid, jsonb, integer",
    (
        "slaif_agent_component_move",
        "p_site_id uuid, p_component_id uuid, p_parent_id uuid, p_slot_key text, "
        "p_before uuid, p_after uuid, p_expected integer",
    ): "uuid, uuid, uuid, text, uuid, uuid, integer",
    (
        "slaif_agent_component_delete",
        "p_site_id uuid, p_component_id uuid, p_expected integer",
    ): "uuid, uuid, integer",
    (
        "slaif_agent_theme_get",
        "p_site_id uuid",
    ): "uuid",
    (
        "slaif_agent_theme_update",
        "p_site_id uuid, p_expected integer, p_palette jsonb, p_typography jsonb, "
        "p_layout jsonb, p_shape jsonb, p_no_effect boolean",
    ): "uuid, integer, jsonb, jsonb, jsonb, jsonb, boolean",
    ("slaif_agent_locale_list", "p_site_id uuid"): "uuid",
    ("slaif_agent_locale_get", "p_site_id uuid, p_locale_id uuid"): "uuid, uuid",
    (
        "slaif_agent_locale_create",
        "p_site_id uuid, p_tag text, p_enabled boolean, p_default boolean, "
        "p_position integer, p_metadata jsonb",
    ): "uuid, text, boolean, boolean, integer, jsonb",
    (
        "slaif_agent_locale_update",
        "p_site_id uuid, p_locale_id uuid, p_enabled boolean, "
        "p_default boolean, p_position integer, p_metadata jsonb, p_expected integer",
    ): "uuid, uuid, boolean, boolean, integer, jsonb, integer",
    (
        "slaif_agent_locale_delete",
        "p_site_id uuid, p_locale_id uuid, p_expected integer",
    ): "uuid, uuid, integer",
    ("slaif_agent_navigation_list", "p_site_id uuid"): "uuid",
    (
        "slaif_agent_navigation_get",
        "p_site_id uuid, p_navigation_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_navigation_create",
        "p_site_id uuid, p_key text, p_label text, p_labels jsonb, p_settings jsonb",
    ): "uuid, text, text, jsonb, jsonb",
    (
        "slaif_agent_navigation_update",
        "p_site_id uuid, p_navigation_id uuid, p_label text, p_labels jsonb, "
        "p_settings jsonb, p_expected integer",
    ): "uuid, uuid, text, jsonb, jsonb, integer",
    (
        "slaif_agent_navigation_delete",
        "p_site_id uuid, p_navigation_id uuid, p_expected integer",
    ): "uuid, uuid, integer",
    (
        "slaif_agent_navigation_item_list",
        "p_site_id uuid, p_navigation_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_navigation_item_get",
        "p_site_id uuid, p_item_id uuid",
    ): "uuid, uuid",
    (
        "slaif_agent_navigation_item_create",
        "p_site_id uuid, p_navigation_id uuid, p_parent_id uuid, p_page_id uuid, "
        "p_target_kind text, p_target_value text, p_labels jsonb, p_locale text, "
        "p_before uuid, p_after uuid",
    ): "uuid, uuid, uuid, uuid, text, text, jsonb, text, uuid, uuid",
    (
        "slaif_agent_navigation_item_update",
        "p_site_id uuid, p_item_id uuid, p_navigation_id uuid, "
        "p_page_id uuid, p_target_kind text, p_target_value text, p_labels jsonb, "
        "p_locale text, p_expected integer",
    ): "uuid, uuid, uuid, uuid, text, text, jsonb, text, integer",
    (
        "slaif_agent_navigation_item_move",
        "p_site_id uuid, p_item_id uuid, p_parent_id uuid, p_before uuid, "
        "p_after uuid, p_expected integer",
    ): "uuid, uuid, uuid, uuid, uuid, integer",
    (
        "slaif_agent_navigation_item_delete",
        "p_site_id uuid, p_item_id uuid, p_expected integer",
    ): "uuid, uuid, integer",
    (
        "slaif_agent_media_register",
        "p_site_id uuid, p_uploaded_by uuid, p_filename text, "
        "p_mime_type text, p_size bigint, p_hash text, "
        "p_storage_key text, p_alt_text text, p_metadata jsonb, "
        "p_workspace_id uuid, p_operation_id uuid",
    ): "uuid, uuid, text, text, bigint, text, text, text, jsonb, uuid, uuid",
    ("slaif_agent_media_get", "p_site_id uuid, p_media_id uuid"): "uuid, uuid",
}
HUMAN_EDITOR_FUNCTIONS = {
    (
        "slaif_human_editor_workspace_resolve",
        "p_site_id uuid, p_human_user_id uuid",
    ): "uuid, uuid",
    (
        "slaif_human_editor_workspace_assert",
        "p_workspace_id uuid, p_human_user_id uuid, p_site_id uuid, "
        "p_human_session_id uuid, p_permission_key text, p_lock boolean",
    ): "uuid, uuid, uuid, uuid, text, boolean",
    (
        "slaif_human_editor_idempotency_begin",
        "p_workspace_id uuid, p_human_user_id uuid, p_site_id uuid, "
        "p_human_session_id uuid, p_permission_key text, "
        "p_idempotency_key text, "
        "p_request_digest text, p_operation_id uuid",
    ): "uuid, uuid, uuid, uuid, text, text, text, uuid",
    (
        "slaif_human_editor_idempotency_complete",
        "p_workspace_id uuid, p_human_user_id uuid, p_site_id uuid, "
        "p_human_session_id uuid, p_permission_key text, "
        "p_idempotency_key text, "
        "p_request_digest text, p_operation_id uuid, p_status_code integer, "
        "p_response_body jsonb, p_action text, p_resource_type text, "
        "p_resource_id uuid",
    ): (
        "uuid, uuid, uuid, uuid, text, text, text, uuid, integer, jsonb, "
        "text, text, uuid"
    ),
    (
        "slaif_human_agent_workspace_editor_assert",
        "p_workspace_id uuid, p_human_user_id uuid, p_site_id uuid, "
        "p_human_session_id uuid, p_permission_key text, p_lock boolean",
    ): "uuid, uuid, uuid, uuid, text, boolean",
    (
        "slaif_human_agent_editor_idempotency_begin",
        "p_workspace_id uuid, p_human_user_id uuid, p_site_id uuid, "
        "p_human_session_id uuid, p_permission_key text, "
        "p_idempotency_key text, "
        "p_request_digest text, p_operation_id uuid",
    ): "uuid, uuid, uuid, uuid, text, text, text, uuid",
    (
        "slaif_human_agent_editor_idempotency_complete",
        "p_workspace_id uuid, p_human_user_id uuid, p_site_id uuid, "
        "p_human_session_id uuid, p_permission_key text, "
        "p_idempotency_key text, "
        "p_request_digest text, p_operation_id uuid, p_status_code integer, "
        "p_response_body jsonb, p_action text, p_resource_type text, "
        "p_resource_id uuid",
    ): (
        "uuid, uuid, uuid, uuid, text, text, text, uuid, integer, jsonb, "
        "text, text, uuid"
    ),
}
REVIEW_WORKER_FUNCTIONS = {
    (
        "slaif_review_job_claim",
        "p_claimant text, p_kinds text[]",
    ): "text, text[]",
    (
        "slaif_cache_outbox_claim",
        "p_limit integer",
    ): "integer",
    (
        "slaif_cache_outbox_consume",
        "p_id bigint, p_error text",
    ): "bigint, text",
    (
        "slaif_review_job_heartbeat",
        "p_job_id uuid",
    ): "uuid",
    (
        "slaif_review_job_terminal",
        "p_job_id uuid, p_status text, p_error text",
    ): "uuid, text, text",
    (
        "slaif_review_workspace_state",
        "p_workspace_id uuid",
    ): "uuid",
    (
        "slaif_review_browser_runs_cancel",
        "p_workspace_id uuid",
    ): "uuid",
}
PUBLIC_RESOLVER_FUNCTIONS = {
    ("slaif_site_resolve", "p_hostname text, p_path text"): "text, text",
    ("slaif_site_resolve_local", "p_site_key text"): "text",
}
PREVIEW_RENDER_FUNCTIONS = {
    (
        "slaif_render_preview_authorize_touch",
        "p_public_id text, p_secret_digest bytea, p_workspace_id uuid, p_site_id uuid, "
        "p_idle_seconds integer, p_touch_interval_seconds integer, "
        "p_recent_auth_seconds integer",
    ): "text, bytea, uuid, uuid, integer, integer, integer",
    (
        "slaif_render_preview_authorize_recheck",
        "p_public_id text, p_secret_digest bytea, p_workspace_id uuid, p_site_id uuid, "
        "p_idle_seconds integer, p_touch_interval_seconds integer, "
        "p_recent_auth_seconds integer",
    ): "text, bytea, uuid, uuid, integer, integer, integer",
    (
        "slaif_render_browser_preview_authorize",
        "p_capability_id uuid, p_site_id uuid, p_workspace_id uuid, "
        "p_run_id uuid, p_route text, p_target text, p_evidence text[], "
        "p_artifact_bytes bigint, p_duration_seconds integer, "
        "p_nonce_digest text, p_consume boolean",
    ): "uuid, uuid, uuid, uuid, text, text, text[], bigint, integer, text, boolean",
    (
        "slaif_review_snapshot_frozen_state",
        "p_snapshot_id uuid",
    ): "uuid",
    (
        "slaif_review_projection_authorize",
        "p_public_id text, p_secret_digest bytea, p_snapshot_id uuid",
    ): "text, bytea, uuid",
    (
        "slaif_browser_preview_binding_register",
        # pg_get_function_identity_arguments prints the canonical type
        # name (ruleutils/format_type: TIMESTAMPTZOID -> "timestamp
        # with time zone"); the GRANT signature below may use the alias.
        "p_run_id uuid, p_credential_digest text, "
        "p_expires_at timestamp with time zone",
    ): "uuid, text, timestamptz",
}
# 083/5-a: the 076_001 faithful frozen-review read surface.  The six
# objects above are REQUIRED exactly when the database head is at or
# after the introducing revision 076_001: a coherent 075-phase
# downgrade legitimately lacks them, while a current head missing any
# of them must never validate as ready.  The grant maps carry the same
# identities, so a single source of truth for signatures.
FROZEN_REVIEW_READ_HEAD = 76
FROZEN_REVIEW_READ_FUNCTIONS = (
    ("control", "slaif_review_snapshot_frozen_state", "uuid"),
    (
        "control",
        "slaif_review_projection_authorize",
        "text, bytea, uuid",
    ),
    (
        "control",
        "slaif_browser_preview_binding_register",
        "uuid, text, timestamptz",
    ),
    ("control", "slaif_review_media_authorize", "text, bytea, uuid, uuid"),
    (
        "control",
        "slaif_media_preview_read",
        "text, bytea, uuid, uuid, uuid, integer, integer, integer",
    ),
    ("control", "slaif_media_bound_preview_read", "text, uuid"),
)
# 083/10-a: the 077_001 workspace-isolated media publication contract.
# The reviewer-transaction publication helper is REQUIRED exactly when
# the database head is at or after the introducing revision 077_001: a
# coherent 075/076-phase head legitimately lacks it, while a current
# head missing it must never validate as ready (the accept job's
# in-transaction publication step has no durable fallback).  The grant
# map carries the same identity, so a single source of truth for the
# signature.
MEDIA_PUBLICATION_HEAD = 77
MEDIA_PUBLICATION_REQUIRED_FUNCTIONS = (
    ("content", "slaif_media_publicize_promoted", "uuid, uuid[]"),
)
# 083/14-a: the 081_001 retained heading review facts contract.  The
# worker capture definer and the human review read definer are
# REQUIRED exactly when the database head is at or after the
# introducing revision 081_001: a coherent historical head
# legitimately lacks them, while a current head missing either must
# never validate as ready (the freeze capture has no durable
# fallback, and the review read is the only authorized exposure of
# the owner-restricted retention table).
RETAINED_HEADING_REVIEW_FACTS_HEAD = 81
RETAINED_HEADING_REVIEW_FACTS_CONTROL_FUNCTIONS = {
    (
        "slaif_review_heading_effects_read",
        "p_workspace_id uuid, p_site_id uuid, p_snapshot_id uuid,"
        " p_user_account_id uuid",
    ): "uuid, uuid, uuid, uuid",
}
RETAINED_HEADING_REVIEW_FACTS_WORKER_FUNCTIONS = {
    (
        "slaif_review_retain_heading_facts",
        "p_workspace_id uuid, p_site_id uuid",
    ): "uuid, uuid",
}
# 083/17-a: the 084_001 retained collection projection inputs
# contract.  The worker capture definer and the human review read
# definer are REQUIRED exactly when the database head is at or
# after the introducing revision 084_001: a coherent historical
# head legitimately lacks them, while a current head missing
# either must never validate as ready (the freeze capture has no
# durable fallback, and the review read is the only authorized
# exposure of the owner-restricted retention table).
RETAINED_COLLECTION_PROJECTION_INPUTS_HEAD = 84
RETAINED_COLLECTION_PROJECTION_INPUTS_CONTROL_FUNCTIONS = {
    (
        "slaif_review_collection_projection_inputs_read",
        "p_workspace_id uuid, p_site_id uuid, p_snapshot_id uuid,"
        " p_user_account_id uuid",
    ): "uuid, uuid, uuid, uuid",
}
RETAINED_COLLECTION_PROJECTION_INPUTS_WORKER_FUNCTIONS = {
    (
        "slaif_review_retain_collection_projection_inputs",
        "p_workspace_id uuid, p_site_id uuid",
    ): "uuid, uuid",
}
# 083/19-a: the 086_001 retained field definition patch effects
# contract.  The worker capture definer and the human review read
# definer are REQUIRED exactly when the database head is at or
# after the introducing revision 086_001: a coherent historical
# head legitimately lacks them, while a current head missing
# either must never validate as ready (the freeze capture has no
# durable fallback, and the review read is the only authorized
# exposure of the owner-restricted retention table).
RETAINED_FIELD_DEFINITION_PATCH_EFFECTS_HEAD = 86
RETAINED_FIELD_DEFINITION_PATCH_EFFECTS_CONTROL_FUNCTIONS = {
    (
        "slaif_review_field_definition_patch_effects_read",
        "p_workspace_id uuid, p_site_id uuid, p_snapshot_id uuid,"
        " p_user_account_id uuid",
    ): "uuid, uuid, uuid, uuid",
}
RETAINED_FIELD_DEFINITION_PATCH_EFFECTS_WORKER_FUNCTIONS = {
    (
        "slaif_review_retain_field_definition_patch_effects",
        "p_workspace_id uuid, p_site_id uuid",
    ): "uuid, uuid",
}
# 084/1-a: the 082_001 same-workspace re-review contract.  The human
# re-review entry point (CONTROL EXECUTE) and its owner-internal
# transition helper (no role EXECUTE at any head) are REQUIRED
# exactly when the database head is at or after the introducing
# revision 082_001: a coherent historical head legitimately lacks
# them, while a current head missing either must never validate as
# ready.
SAME_WORKSPACE_RE_REVIEW_HEAD = 82
_RE_REVIEW_INNER = (
    "slaif_workspace_re_review",
    "p_workspace_id uuid, p_current_snapshot_id uuid",
)
_RE_REVIEW_HUMAN = (
    "slaif_human_agent_workspace_re_review",
    "p_workspace_id uuid, p_site_id uuid, p_snapshot_id uuid, p_user_id uuid",
)
SAME_WORKSPACE_RE_REVIEW_FUNCTIONS = {
    _RE_REVIEW_INNER: "uuid, uuid",
    _RE_REVIEW_HUMAN: "uuid, uuid, uuid, uuid",
}
# 083/12-a: the 079_001 reviewed-operation binding surface.
# The old accept entry points exist exactly in the 072..078 phase
# (digest-less approval, inner enqueue grantable to slaif_control);
# the dual-digest entry points and the companion surface exist at
# or after 079.  The head marker conditions both directions: an
# unknown head validates the current surface only and fails closed
# on the restored old one; a coherent historical 072..078 head
# validates the old surface exactly as 072 granted it.
REVIEWED_OPERATION_BINDING_HEAD = 79
_OLD_INNER_ACCEPT = (
    "slaif_workspace_accept",
    "p_workspace_id uuid, p_actor_user_account_id uuid",
)
_OLD_HUMAN_ACCEPT = (
    "slaif_human_agent_workspace_accept",
    "p_workspace_id uuid, p_site_id uuid, p_snapshot_id uuid, "
    "p_digest text, p_user_id uuid",
)
_NEW_INNER_ACCEPT = (
    "slaif_workspace_accept",
    "p_workspace_id uuid, p_snapshot_id uuid, p_snapshot_digest text, "
    "p_manifest_digest text, p_actor_user_account_id uuid",
)
_NEW_HUMAN_ACCEPT = (
    "slaif_human_agent_workspace_accept",
    "p_workspace_id uuid, p_site_id uuid, p_snapshot_id uuid, "
    "p_snapshot_digest text, p_manifest_digest text, p_user_id uuid",
)
# The 072..078 standalone completion remains deployed at 079 (the
# companion completion reaches it as definer); its worker EXECUTE is
# strictly below the 079 head only.
_OLD_STANDALONE_COMPLETE = (
    "slaif_review_snapshot_complete",
    "p_workspace_id uuid, p_row jsonb",
)
_MANIFEST_READ_IDENTITY = (
    "slaif_review_operation_manifest_read",
    "p_snapshot_id uuid",
)
# Grant (type) signatures for the phase-bound accept entry points.
REVIEWED_OPERATION_BINDING_OLD_ACCEPT_FUNCTIONS = {
    _OLD_INNER_ACCEPT: "uuid, uuid",
    _OLD_HUMAN_ACCEPT: "uuid, uuid, uuid, text, uuid",
}
REVIEWED_OPERATION_BINDING_NEW_ACCEPT_FUNCTIONS = {
    _NEW_INNER_ACCEPT: "uuid, uuid, text, text, uuid",
    _NEW_HUMAN_ACCEPT: "uuid, uuid, uuid, text, text, uuid",
}
REVIEWED_OPERATION_BINDING_CONTROL_FUNCTIONS = {
    _NEW_HUMAN_ACCEPT: "uuid, uuid, uuid, text, text, uuid",
}
REVIEWED_OPERATION_BINDING_WORKER_FUNCTIONS = {
    (
        "slaif_review_snapshot_complete_with_manifest",
        "p_workspace_id uuid, p_row jsonb, p_manifest jsonb",
    ): "uuid, jsonb, jsonb",
    (
        "slaif_review_operation_provenance",
        "p_workspace_id uuid, p_site_id uuid, p_operation_ids uuid[]",
    ): "uuid, uuid, uuid[]",
    (
        "slaif_review_operation_identities",
        "p_workspace_id uuid, p_site_id uuid, p_operation_ids uuid[]",
    ): "uuid, uuid, uuid[]",
    (
        "slaif_review_operation_manifest_read",
        "p_snapshot_id uuid",
    ): "uuid",
    # 083/12-c (c2): the worker's exact durable promotion receipt
    # read (uncertain reviewer-transaction outcome reconciliation).
    # Worker-only EXECUTE; no table grant on audit.promotion.
    (
        "slaif_review_promotion_receipt_read",
        "p_job_id uuid",
    ): "uuid",
}
# 077_001 dropped the pre-transaction finalization marker.  At or below
# the pre-077 head it remains the 068-era media content surface (EXECUTE
# for slaif_media granted by the 068 migration), so the historical-phase
# verifier classifies it exactly as the media content function it was;
# at or after 077 it must be absent (a restored copy is unexpected
# authority, and the general role loop refuses its grants).
LEGACY_MEDIA_PUBLIC_MARK = (
    "slaif_media_public_mark",
    "p_site_id uuid, p_media_id uuid, p_workspace_id uuid, p_operation_id uuid",
)
# Types-only regprocedure signature (function + argument TYPES is the
# catalog lookup/GRANT form; the named display above is the
# classification identity).
LEGACY_MEDIA_PUBLIC_MARK_SIGNATURE = "uuid, uuid, uuid, uuid"
RENDER_METADATA_FUNCTIONS = {
    ("slaif_site_render_catalog", "p_site_id uuid"): "uuid",
}
RENDER_CONTENT_FUNCTIONS = {
    ("slaif_theme_project", "p_site_id uuid"): "uuid",
    ("slaif_page_style_project", "p_page_id uuid"): "uuid",
    ("slaif_region_list", "p_site_id uuid"): "uuid",
    ("slaif_page_ancestor_chain", "p_site_id uuid, p_page_id uuid"): "uuid, uuid",
    ("slaif_agent_page_effective_route", "p_page_id uuid"): "uuid",
    (
        "slaif_render_page_resolve",
        "p_site_id uuid, p_route text, p_locale text, p_statuses text[]",
    ): "uuid, text, text, text[]",
    (
        "slaif_render_navigation_items",
        "p_site_id uuid, p_locale text, p_statuses text[]",
    ): "uuid, text, text[]",
    (
        "slaif_render_media_resolve",
        "p_site_id uuid, p_media_id uuid",
    ): "uuid, uuid",
}
CONTROL_FUNCTIONS = {
    (CONTROL_READINESS_FUNCTION, ""): "",
    (CONTROL_SETUP_STATUS_FUNCTION, ""): "",
    ("slaif_initial_setup_lock", ""): "",
    (
        "slaif_complete_initial_local_administrator",
        "p_expected_generation bigint, p_presented_digest bytea, "
        "p_user_account_id uuid, p_local_username text, "
        "p_local_username_normalized text, p_password_hash text, "
        "p_display_name text, p_email text",
    ): "bigint, bytea, uuid, text, text, text, text, text",
    (
        "slaif_inspect_human_session",
        "p_public_id text",
    ): "text",
    (
        "slaif_finalize_human_session",
        "p_public_id text, p_secret_digest bytea, p_idle_seconds integer, "
        "p_touch_interval_seconds integer, p_recent_auth_seconds integer",
    ): "text, bytea, integer, integer, integer",
    (
        "slaif_create_human_session",
        "p_session_id uuid, p_public_id text, p_secret_digest bytea, "
        "p_csrf_secret_digest bytea, p_user_account_id uuid, "
        "p_idle_seconds integer, p_absolute_seconds integer, "
        "p_recent_auth_seconds integer",
    ): "uuid, text, bytea, bytea, uuid, integer, integer, integer",
    (
        "slaif_finalize_state_changing_human_session",
        "p_public_id text, p_secret_digest bytea, "
        "p_csrf_secret_digest bytea, p_idle_seconds integer, "
        "p_touch_interval_seconds integer, p_recent_auth_seconds integer",
    ): "text, bytea, bytea, integer, integer, integer",
    (
        "slaif_revoke_human_session",
        "p_public_id text, p_secret_digest bytea, p_csrf_secret_digest bytea",
    ): "text, bytea, bytea",
    (
        "slaif_lookup_local_login",
        "p_local_username_normalized text",
    ): "text",
    (
        "slaif_compare_and_set_local_password_hash",
        "p_user_account_id uuid, p_expected_password_hash text, "
        "p_new_password_hash text",
    ): "uuid, text, text",
    (
        "slaif_site_create",
        "p_site_key text, p_display_name text, p_default_locale text, "
        "p_component_catalog_version text",
    ): "text, text, text, text",
    ("slaif_site_context", "p_site_id uuid"): "uuid",
    (
        "slaif_platform_administrator_authorized",
        "p_user_account_id uuid",
    ): "uuid",
    ("slaif_site_domain_list", "p_site_id uuid"): "uuid",
    ("slaif_site_get", "p_site_id uuid"): "uuid",
    ("slaif_site_list", ""): "",
    (
        "slaif_site_update",
        "p_site_id uuid, p_display_name text, p_default_locale text",
    ): "uuid, text, text",
    ("slaif_site_archive", "p_site_id uuid"): "uuid",
    (
        "slaif_site_domain_put",
        "p_site_id uuid, p_domain_id uuid, p_hostname text, "
        "p_path_prefix text, p_is_primary boolean",
    ): "uuid, uuid, text, text, boolean",
    (
        "slaif_site_domain_remove",
        "p_site_id uuid, p_domain_id uuid",
    ): "uuid, uuid",
    (
        "slaif_site_resolve",
        "p_hostname text, p_path text",
    ): "text, text",
    ("slaif_site_resolve_local", "p_site_key text"): "text",
    (
        "slaif_effective_human_membership",
        "p_user_account_id uuid, p_site_id uuid",
    ): "uuid, uuid",
    (
        "slaif_human_authorize",
        "p_user_account_id uuid, p_site_id uuid, p_permission_key text, "
        "p_expected_membership_version bigint",
    ): "uuid, uuid, text, bigint",
    ("slaif_human_rbac_catalog", ""): "",
    (
        "slaif_membership_get",
        "p_site_id uuid, p_user_account_id uuid",
    ): "uuid, uuid",
    ("slaif_membership_list", "p_site_id uuid"): "uuid",
    ("slaif_current_human_sites", "p_user_account_id uuid"): "uuid",
    (
        "slaif_current_human_authority",
        "p_user_account_id uuid, p_site_id uuid",
    ): "uuid, uuid",
    (
        "slaif_membership_put",
        "p_actor_user_id uuid, p_site_id uuid, p_target_user_id uuid, "
        "p_role_key text, p_delegation_ceiling smallint, p_status text, "
        "p_expected_version bigint, p_overrides text[]",
    ): "uuid, uuid, uuid, text, smallint, text, bigint, text[]",
    (
        "slaif_human_agent_workspace_create",
        "p_site_id uuid, p_user_id uuid, p_title text, p_description text, "
        "p_preset text, p_requested_scopes text[], p_constraints jsonb, "
        "p_origins text[], p_request_quota integer, p_mutation_quota integer, "
        "p_delete_quota integer, p_upload_quota integer, p_browser_quota integer, "
        "p_duration_hours integer",
    ): "uuid, uuid, text, text, text, text[], jsonb, text[], integer, integer, integer, integer, integer, integer",
    (
        "slaif_human_agent_workspace_get",
        "p_workspace_id uuid, p_site_id uuid, p_user_id uuid",
    ): "uuid, uuid, uuid",
    (
        "slaif_human_agent_capability_create",
        "p_workspace_id uuid, p_site_id uuid, p_user_id uuid, p_public_id text, p_secret_digest text",
    ): "uuid, uuid, uuid, text, text",
    (
        "slaif_human_agent_capability_revoke",
        "p_workspace_id uuid, p_site_id uuid, p_user_id uuid, p_public_id text",
    ): "uuid, uuid, uuid, text",
    (
        "slaif_human_agent_capability_list",
        "p_workspace_id uuid, p_site_id uuid, p_user_id uuid",
    ): "uuid, uuid, uuid",
    (
        "slaif_human_agent_workspace_list",
        "p_site_id uuid, p_user_id uuid",
    ): "uuid, uuid",
    (
        "slaif_human_agent_workspace_create_idempotent",
        "p_site_id uuid, p_user_id uuid, p_title text, p_description text, "
        "p_preset text, p_requested_scopes text[], p_constraints jsonb, "
        "p_origins text[], p_request_quota integer, p_mutation_quota integer, "
        "p_delete_quota integer, p_upload_quota integer, p_browser_quota integer, "
        "p_duration_hours integer, p_idempotency_key text, p_request_digest text",
    ): "uuid, uuid, text, text, text, text[], jsonb, text[], integer, integer, integer, integer, integer, integer, text, text",
    (
        "slaif_human_agent_capability_create_idempotent",
        "p_workspace_id uuid, p_site_id uuid, p_user_id uuid, p_public_id text, "
        "p_secret_digest text, p_idempotency_key text, p_request_digest text",
    ): "uuid, uuid, uuid, text, text, text, text",
    (
        "slaif_workspace_freeze",
        "p_workspace_id uuid",
    ): "uuid",
    (
        "slaif_review_live_freeze_job",
        "p_workspace_id uuid",
    ): "uuid",
    (
        "slaif_human_agent_workspace_freeze",
        "p_workspace_id uuid, p_site_id uuid, p_user_id uuid",
    ): "uuid, uuid, uuid",
    (
        "slaif_review_read_model",
        "p_workspace_id uuid, p_site_id uuid, p_user_account_id uuid",
    ): "uuid, uuid, uuid",
    (
        "slaif_workspace_discard",
        "p_workspace_id uuid, p_actor_user_account_id uuid",
    ): "uuid, uuid",
    (
        "slaif_human_agent_workspace_discard",
        "p_workspace_id uuid, p_site_id uuid, p_user_id uuid",
    ): "uuid, uuid, uuid",
}


@dataclass(frozen=True, slots=True)
class PrivilegeValidation:
    safe: bool
    violations: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ContentObject:
    """One generic PostgreSQL object proving that `content` is not empty."""

    category: str
    identity: str


async def content_object_inventory(
    connection: asyncpg.Connection[Any],
) -> tuple[ContentObject, ...]:
    """Inventory schema-scoped objects without foundation-private knowledge."""

    rows = await connection.fetch(
        "SELECT category, identity FROM ("
        "SELECT 'relation:' || class_.relkind::text AS category, "
        "class_.relname::text AS identity "
        "FROM pg_catalog.pg_class class_ "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = class_.relnamespace "
        "WHERE namespace_.nspname = 'content' "
        "UNION ALL "
        "SELECT 'routine:' || proc.prokind::text, "
        "proc.proname::text || '(' || "
        "pg_catalog.pg_get_function_identity_arguments(proc.oid) || ')' "
        "FROM pg_catalog.pg_proc proc "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = proc.pronamespace "
        "WHERE namespace_.nspname = 'content' "
        "UNION ALL "
        "SELECT 'type:' || type_.typtype::text, type_.typname::text "
        "FROM pg_catalog.pg_type type_ "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = type_.typnamespace "
        "WHERE namespace_.nspname = 'content' "
        "UNION ALL "
        "SELECT 'collation', collation_.collname::text "
        "FROM pg_catalog.pg_collation collation_ "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = collation_.collnamespace "
        "WHERE namespace_.nspname = 'content' "
        "UNION ALL "
        "SELECT 'conversion', conversion_.conname::text "
        "FROM pg_catalog.pg_conversion conversion_ "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = conversion_.connamespace "
        "WHERE namespace_.nspname = 'content' "
        "UNION ALL "
        "SELECT 'operator', operator_.oprname::text "
        "FROM pg_catalog.pg_operator operator_ "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = operator_.oprnamespace "
        "WHERE namespace_.nspname = 'content' "
        "UNION ALL "
        "SELECT 'operator-class', class_.opcname::text "
        "FROM pg_catalog.pg_opclass class_ "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = class_.opcnamespace "
        "WHERE namespace_.nspname = 'content' "
        "UNION ALL "
        "SELECT 'operator-family', family_.opfname::text "
        "FROM pg_catalog.pg_opfamily family_ "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = family_.opfnamespace "
        "WHERE namespace_.nspname = 'content' "
        "UNION ALL "
        "SELECT 'statistics', statistics_.stxname::text "
        "FROM pg_catalog.pg_statistic_ext statistics_ "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = statistics_.stxnamespace "
        "WHERE namespace_.nspname = 'content' "
        "UNION ALL "
        "SELECT 'text-search-configuration', config_.cfgname::text "
        "FROM pg_catalog.pg_ts_config config_ "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = config_.cfgnamespace "
        "WHERE namespace_.nspname = 'content' "
        "UNION ALL "
        "SELECT 'text-search-dictionary', dictionary_.dictname::text "
        "FROM pg_catalog.pg_ts_dict dictionary_ "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = dictionary_.dictnamespace "
        "WHERE namespace_.nspname = 'content' "
        "UNION ALL "
        "SELECT 'text-search-parser', parser_.prsname::text "
        "FROM pg_catalog.pg_ts_parser parser_ "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = parser_.prsnamespace "
        "WHERE namespace_.nspname = 'content' "
        "UNION ALL "
        "SELECT 'text-search-template', template_.tmplname::text "
        "FROM pg_catalog.pg_ts_template template_ "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = template_.tmplnamespace "
        "WHERE namespace_.nspname = 'content'"
        ") inventory ORDER BY category, identity"
    )
    return tuple(ContentObject(row[0], row[1]) for row in rows)


async def foundation_object_inventory(
    connection: asyncpg.Connection[Any],
) -> tuple[ContentObject, ...]:
    """Inventory deployed foundation objects without naming private members."""

    rows = await connection.fetch(
        "SELECT category, identity FROM ("
        "SELECT 'relation:' || class_.relkind::text AS category, "
        "class_.relname::text AS identity "
        "FROM pg_catalog.pg_class class_ "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = class_.relnamespace "
        "WHERE namespace_.nspname = 'agentcow' "
        "UNION ALL "
        "SELECT 'routine:' || proc.prokind::text, "
        "proc.proname::text || '(' || "
        "pg_catalog.pg_get_function_identity_arguments(proc.oid) || ')' "
        "FROM pg_catalog.pg_proc proc "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = proc.pronamespace "
        "WHERE namespace_.nspname = 'agentcow' "
        "UNION ALL "
        "SELECT 'type:' || type_.typtype::text, type_.typname::text "
        "FROM pg_catalog.pg_type type_ "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = type_.typnamespace "
        "WHERE namespace_.nspname = 'agentcow'"
        ") inventory ORDER BY category, identity"
    )
    return tuple(ContentObject(row[0], row[1]) for row in rows)


def content_inventory_fingerprint(inventory: tuple[ContentObject, ...]) -> str:
    """Hash a sorted generic inventory for later drift detection."""

    digest = hashlib.sha256()
    for item in inventory:
        digest.update(item.category.encode("utf-8"))
        digest.update(b"\0")
        digest.update(item.identity.encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


async def revoke_public_foundation_access(
    connection: asyncpg.Connection[Any],
) -> None:
    """Remove PostgreSQL defaults without naming foundation-private objects."""

    exists = await connection.fetchval(
        "SELECT EXISTS (SELECT 1 FROM pg_catalog.pg_namespace "
        "WHERE nspname = 'agentcow')"
    )
    if not exists:
        raise RuntimeError("foundation schema is missing")
    await connection.execute("REVOKE ALL ON SCHEMA agentcow FROM PUBLIC")
    await connection.execute(
        "REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA agentcow FROM PUBLIC"
    )
    await connection.execute("REVOKE ALL ON ALL TABLES IN SCHEMA agentcow FROM PUBLIC")
    await connection.execute(
        "REVOKE ALL ON ALL SEQUENCES IN SCHEMA agentcow FROM PUBLIC"
    )


async def apply_product_privileges(
    connection: asyncpg.Connection[Any],
    *,
    readiness_state: ReadinessState,
) -> None:
    """Apply only grants that correspond to objects present in this baseline."""

    if readiness_state is ReadinessState.PENDING:
        raise ValueError("cannot apply ready privileges for a pending state")

    # The head marker conditions the 077 phase-aware grants below
    # (worker content USAGE at or after 077; the 068 legacy marker
    # re-grant strictly below it).  An unknown head never triggers the
    # legacy re-grant and fails closed in the verifier.
    try:
        version = await connection.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
    except asyncpg.PostgresError:
        version = None
    apply_head: int | None = None
    if version is not None:
        try:
            apply_head = int(str(version).split("_", 1)[0])
        except ValueError:
            apply_head = None

    for schema in (*PRODUCT_SCHEMAS, "agentcow"):
        schema_identifier = quote_identifier(schema)
        await connection.execute(
            f"REVOKE ALL ON SCHEMA {schema_identifier} FROM PUBLIC"
        )
        await connection.execute(
            f"REVOKE ALL ON ALL TABLES IN SCHEMA {schema_identifier} FROM PUBLIC"
        )
        await connection.execute(
            f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA {schema_identifier} FROM PUBLIC"
        )
        await connection.execute(
            f"REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA {schema_identifier} FROM PUBLIC"
        )
        for role in ROLE_NAMES[1:]:
            await connection.execute(
                f"REVOKE CREATE ON SCHEMA {schema_identifier} "
                f"FROM {quote_identifier(role)}"
            )

    for schema in ("control", "audit"):
        schema_identifier = quote_identifier(schema)
        for role in ROLE_NAMES[1:]:
            role_identifier = quote_identifier(role)
            await connection.execute(
                f"REVOKE ALL ON ALL TABLES IN SCHEMA {schema_identifier} "
                f"FROM {role_identifier}"
            )
            await connection.execute(
                f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA {schema_identifier} "
                f"FROM {role_identifier}"
            )
            await connection.execute(
                f"REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA {schema_identifier} "
                f"FROM {role_identifier}"
            )

    denied_content_roles = (
        ROLE_NAMES[1:]
        if readiness_state is ReadinessState.EMPTY_SAFE
        else (*NO_CONTENT_ROLES, *READ_ROLES)
    )
    for role in denied_content_roles:
        role_identifier = quote_identifier(role)
        if readiness_state is ReadinessState.EMPTY_SAFE or role in NO_CONTENT_ROLES:
            await connection.execute(
                f'REVOKE ALL ON SCHEMA "content" FROM {role_identifier}'
            )
        await connection.execute(
            f'REVOKE ALL ON ALL TABLES IN SCHEMA "content" FROM {role_identifier}'
        )
        await connection.execute(
            f'REVOKE ALL ON ALL SEQUENCES IN SCHEMA "content" FROM {role_identifier}'
        )
        await connection.execute(
            'REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA "content" '
            f"FROM {role_identifier}"
        )

    for role in ROLE_NAMES[1:]:
        await connection.execute(
            f"REVOKE ALL ON ALL TABLES IN SCHEMA agentcow FROM {quote_identifier(role)}"
        )
        await connection.execute(
            "REVOKE ALL ON ALL SEQUENCES IN SCHEMA agentcow "
            f"FROM {quote_identifier(role)}"
        )
    denied_foundation_roles = (
        ROLE_NAMES[1:]
        if readiness_state is ReadinessState.EMPTY_SAFE
        else (*RUNTIME_ROLES, *NO_CONTENT_ROLES, *READ_ROLES)
    )
    for role in denied_foundation_roles:
        if readiness_state is ReadinessState.EMPTY_SAFE or role not in REVIEWER_ROLES:
            await connection.execute(
                f"REVOKE ALL ON SCHEMA agentcow FROM {quote_identifier(role)}"
            )
        await connection.execute(
            "REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA agentcow "
            f"FROM {quote_identifier(role)}"
        )

    if readiness_state is ReadinessState.HARDENED:
        for role in READ_ROLES:
            await connection.execute(
                f'GRANT USAGE ON SCHEMA "content" TO {quote_identifier(role)}'
            )
        # 077_001: the in-transaction publication helper is resolved by
        # the worker's own effective role (NOINHERIT membership in the
        # reviewer role carries no inherited USAGE), so the current head
        # grants direct content schema USAGE: resolution only, no
        # CREATE, no table access.
        if apply_head is not None and apply_head >= MEDIA_PUBLICATION_HEAD:
            await connection.execute(
                'GRANT USAGE ON SCHEMA "content" TO "slaif_review_worker"'
            )
        # 079_001: the Control-only trusted proposed-side-effect producer
        # (content.slaif_proposed_side_effect_create) is invoked by the
        # Control process through the public COW session, and PostgreSQL
        # requires schema USAGE to resolve a qualified function call.
        # The 079 head therefore grants direct content schema USAGE to
        # the control role: resolution only, no CREATE, no
        # table/sequence grants.  The EXECUTE surface is unchanged
        # (explicit per-function grants, still policed by
        # _function_violations); no content data becomes reachable.
        if apply_head is not None and apply_head >= REVIEWED_OPERATION_BINDING_HEAD:
            await connection.execute(
                'GRANT USAGE ON SCHEMA "content" TO "slaif_control"'
            )

        # The worker's foundation reviewer surface (072_001): the same
        # agentcow USAGE + controlled function EXECUTEs the hardening
        # grants to the reviewer role, re-applied on every reconcile so
        # the worker login's promotion path keeps working after a
        # re-harden cycle.
        await connection.execute(
            'GRANT USAGE ON SCHEMA agentcow TO "slaif_review_worker"'
        )
        for function, arguments in FOUNDATION_REVIEWER_FUNCTIONS:
            await connection.execute(
                f"GRANT EXECUTE ON FUNCTION "
                f"agentcow.{quote_identifier(function)}({arguments})"
                ' TO "slaif_review_worker"'
            )

        views = await connection.fetch(
            "SELECT class_.relname::text FROM pg_catalog.pg_class class_ "
            "JOIN pg_catalog.pg_namespace namespace_ "
            "ON namespace_.oid = class_.relnamespace "
            "WHERE namespace_.nspname = 'content' AND class_.relkind = 'v' "
            "ORDER BY class_.relname"
        )
        for (view_name,) in views:
            relation = f'"content".{quote_identifier(view_name)}'
            for role in READ_ROLES:
                await connection.execute(
                    f"GRANT SELECT ON {relation} TO {quote_identifier(role)}"
                )

    for role in (*CAPABILITY_READ_ROLES, "slaif_agent_runtime"):
        await connection.execute(
            f'GRANT USAGE ON SCHEMA "control" TO {quote_identifier(role)}'
        )
    await connection.execute('GRANT USAGE ON SCHEMA "control" TO "slaif_media"')
    await connection.execute('GRANT USAGE ON SCHEMA "control" TO "slaif_review_worker"')
    await connection.execute('GRANT USAGE ON SCHEMA "content" TO "slaif_media"')
    for relation in CAPABILITY_READ_RELATIONS:
        for role in CAPABILITY_READ_ROLES:
            await connection.execute(
                f'GRANT SELECT ON "control".{quote_identifier(relation)} '
                f"TO {quote_identifier(role)}"
            )
    for relation in ("workspace", "site", "capability", "browser_run"):
        await connection.execute(
            f'GRANT SELECT ON "control".{quote_identifier(relation)} '
            'TO "slaif_review_worker"'
        )
    for relation in ("workspace", "site"):
        await connection.execute(
            f'GRANT UPDATE ON "control".{quote_identifier(relation)} '
            'TO "slaif_review_worker"'
        )
    await connection.execute(
        'GRANT SELECT, INSERT, UPDATE ON "control".review_job TO "slaif_review_worker"'
    )
    await connection.execute(
        'GRANT SELECT, INSERT ON "control".review_snapshot TO "slaif_review_worker"'
    )
    await connection.execute(
        'GRANT INSERT, SELECT, UPDATE ON "control".cache_outbox TO "slaif_review_worker"'
    )
    await connection.execute(
        'GRANT USAGE ON SEQUENCE "control".cache_outbox_id_seq TO "slaif_review_worker"'
    )
    await connection.execute(
        'GRANT INSERT ON "audit".promotion TO "slaif_review_worker"'
    )
    await connection.execute('GRANT SELECT ON "audit".promotion TO "slaif_reviewer"')
    for (name, _identity), signature in CONTROL_FUNCTIONS.items():
        await connection.execute(
            "GRANT EXECUTE ON FUNCTION "
            f'"control".{quote_identifier(name)}({signature}) '
            f"TO {quote_identifier(CONTROL_ROLE)}"
        )
    for (name, _identity), signature in AGENT_CONTROL_FUNCTIONS.items():
        await connection.execute(
            "GRANT EXECUTE ON FUNCTION "
            f'"control".{quote_identifier(name)}({signature}) '
            'TO "slaif_agent_runtime"'
        )

    async def _grant_control_if_present(name: str, signature: str, role: str) -> None:
        # 083/5-a phase handling: the 076_001 read-surface entries
        # exist only from that head forward, so the grant is
        # existence-guarded (same pattern as the content maps) and a
        # historical 075-phase database is not an error.  The
        # verifier, not the grant, enforces the current-head
        # requirement.
        exists = await connection.fetchval(
            "SELECT to_regprocedure($1)",
            f"control.{quote_identifier(name)}({signature})",
        )
        if exists is None:
            return
        await connection.execute(
            "GRANT EXECUTE ON FUNCTION "
            f'"control".{quote_identifier(name)}({signature}) '
            f"TO {quote_identifier(role)}"
        )

    frozen_read_names = frozenset(
        name for _schema, name, _signature in FROZEN_REVIEW_READ_FUNCTIONS
    )
    for (name, _identity), signature in MEDIA_CONTROL_FUNCTIONS.items():
        if name in frozen_read_names:
            await _grant_control_if_present(name, signature, "slaif_media")
        else:
            # Older required functions keep the strict grant: a missing
            # object is an error, never a silently skipped grant.
            await connection.execute(
                "GRANT EXECUTE ON FUNCTION "
                f'"control".{quote_identifier(name)}({signature}) '
                'TO "slaif_media"'
            )
    for (name, _identity), signature in AGENT_CONTENT_FUNCTIONS.items():
        exists = await connection.fetchval(
            "SELECT to_regprocedure($1)", f"content.{name}({signature})"
        )
        if exists is None:
            continue
        await connection.execute(
            "GRANT EXECUTE ON FUNCTION "
            f'"content".{quote_identifier(name)}({signature}) '
            'TO "slaif_agent_runtime"'
        )
    # 077_001 historical phase: the harden/reconcile revoke sweep removes
    # the 068 publication marker's slaif_media EXECUTE.  Strictly below
    # the 077 head (known phase) and only while the exact legacy object
    # is present, restore that single grant; at or after 077 - or with an
    # unknown head - the object must be absent and is never re-granted
    # or recreated.
    if apply_head is not None and apply_head < MEDIA_PUBLICATION_HEAD:
        legacy_name = LEGACY_MEDIA_PUBLIC_MARK[0]
        legacy_exists = await connection.fetchval(
            "SELECT to_regprocedure($1)",
            f"content.{quote_identifier(legacy_name)}"
            f"({LEGACY_MEDIA_PUBLIC_MARK_SIGNATURE})",
        )
        if legacy_exists is not None:
            await connection.execute(
                "GRANT EXECUTE ON FUNCTION "
                f'"content".{quote_identifier(legacy_name)}'
                f"({LEGACY_MEDIA_PUBLIC_MARK_SIGNATURE}) "
                'TO "slaif_media"'
            )
    for (name, _identity), signature in MEDIA_CONTENT_FUNCTIONS.items():
        await connection.execute(
            "GRANT EXECUTE ON FUNCTION "
            f'"content".{quote_identifier(name)}({signature}) '
            'TO "slaif_media"'
        )
    for (name, _identity), signature in REVIEWER_CONTENT_FUNCTIONS.items():
        # 083/10-a phase handling: the 077_001 publication helper exists
        # only from that head forward, so the grant is existence-guarded
        # (same pattern as the 076 read-surface and agent content maps)
        # and a historical 075/076-phase database is not an error.  The
        # verifier, not the grant, enforces the current-head
        # requirement.
        exists = await connection.fetchval(
            "SELECT to_regprocedure($1)", f"content.{name}({signature})"
        )
        if exists is None:
            continue
        await connection.execute(
            "GRANT EXECUTE ON FUNCTION "
            f'"content".{quote_identifier(name)}({signature}) '
            'TO "slaif_review_worker"'
        )
    await connection.execute(
        'GRANT USAGE ON SCHEMA "control" TO "slaif_editor_runtime"'
    )
    for (name, _identity), signature in HUMAN_EDITOR_FUNCTIONS.items():
        role = (
            CONTROL_ROLE
            if name == "slaif_human_editor_workspace_resolve"
            else "slaif_editor_runtime"
        )
        await connection.execute(
            "GRANT EXECUTE ON FUNCTION "
            f'"control".{quote_identifier(name)}({signature}) '
            f"TO {quote_identifier(role)}"
        )
    for (name, _identity), signature in REVIEW_WORKER_FUNCTIONS.items():
        await connection.execute(
            "GRANT EXECUTE ON FUNCTION "
            f'"control".{quote_identifier(name)}({signature}) '
            'TO "slaif_review_worker"'
        )
    # 083/12-a phase handling (079_001 re-emitted the accept entry
    # points; 072 history is immutable): a known head strictly below
    # 079 restores exactly the 072 grants - the digest-less accept
    # pair to the control role and the standalone completion to the
    # worker; at or after 079, or with an unknown head, the new
    # dual-digest surface is granted and the old pair is never
    # re-granted (the verifier refuses the old surface there).  The
    # new inner enqueue keeps no role EXECUTE (owner-internal), and
    # the standalone completion stays definer-reachable only.
    if apply_head is not None and apply_head < REVIEWED_OPERATION_BINDING_HEAD:
        for identity, signature in (
            (_OLD_INNER_ACCEPT, "uuid, uuid"),
            (_OLD_HUMAN_ACCEPT, "uuid, uuid, uuid, text, uuid"),
            (_OLD_STANDALONE_COMPLETE, "uuid, jsonb"),
        ):
            role = (
                "slaif_review_worker"
                if identity == _OLD_STANDALONE_COMPLETE
                else CONTROL_ROLE
            )
            await connection.execute(
                "GRANT EXECUTE ON FUNCTION "
                f'"control".{quote_identifier(identity[0])}({signature}) '
                f"TO {quote_identifier(role)}"
            )
    else:
        for (
            name,
            _identity,
        ), signature in REVIEWED_OPERATION_BINDING_CONTROL_FUNCTIONS.items():
            await connection.execute(
                "GRANT EXECUTE ON FUNCTION "
                f'"control".{quote_identifier(name)}({signature}) '
                f"TO {quote_identifier(CONTROL_ROLE)}"
            )
        for (
            name,
            _identity,
        ), signature in REVIEWED_OPERATION_BINDING_WORKER_FUNCTIONS.items():
            await connection.execute(
                "GRANT EXECUTE ON FUNCTION "
                f'"control".{quote_identifier(name)}({signature}) '
                'TO "slaif_review_worker"'
            )
        # The read projection also serves the human review document.
        await connection.execute(
            "GRANT EXECUTE ON FUNCTION "
            f'"control".{quote_identifier(_MANIFEST_READ_IDENTITY[0])}(uuid) '
            f"TO {quote_identifier(CONTROL_ROLE)}"
        )
    # 083/14-a phase handling: the 081_001 retained heading review
    # facts surface exists only from that head forward, so the
    # grants are phase-guarded and a historical-phase database is
    # not an error.  The verifier, not the grant, enforces the
    # current-head requirement.
    if apply_head is None or apply_head >= RETAINED_HEADING_REVIEW_FACTS_HEAD:
        for (
            name,
            _identity,
        ), signature in RETAINED_HEADING_REVIEW_FACTS_CONTROL_FUNCTIONS.items():
            await connection.execute(
                "GRANT EXECUTE ON FUNCTION "
                f'"control".{quote_identifier(name)}({signature}) '
                f"TO {quote_identifier(CONTROL_ROLE)}"
            )
        for (
            name,
            _identity,
        ), signature in RETAINED_HEADING_REVIEW_FACTS_WORKER_FUNCTIONS.items():
            await connection.execute(
                "GRANT EXECUTE ON FUNCTION "
                f'"control".{quote_identifier(name)}({signature}) '
                'TO "slaif_review_worker"'
            )
    # 083/17-a phase handling: the 084_001 retained collection
    # projection inputs surface exists only from that head forward,
    # so the grants are phase-guarded and a historical-phase
    # database is not an error.  The verifier, not the grant,
    # enforces the current-head requirement.
    if apply_head is None or apply_head >= RETAINED_COLLECTION_PROJECTION_INPUTS_HEAD:
        for (
            name,
            _identity,
        ), signature in RETAINED_COLLECTION_PROJECTION_INPUTS_CONTROL_FUNCTIONS.items():
            await connection.execute(
                "GRANT EXECUTE ON FUNCTION "
                f'"control".{quote_identifier(name)}({signature}) '
                f"TO {quote_identifier(CONTROL_ROLE)}"
            )
        for (
            name,
            _identity,
        ), signature in RETAINED_COLLECTION_PROJECTION_INPUTS_WORKER_FUNCTIONS.items():
            await connection.execute(
                "GRANT EXECUTE ON FUNCTION "
                f'"control".{quote_identifier(name)}({signature}) '
                'TO "slaif_review_worker"'
            )
    # 083/19-a phase handling: the 086_001 retained field
    # definition patch effects surface exists only from that head
    # forward, so the grants are phase-guarded and a
    # historical-phase database is not an error.  The verifier, not
    # the grant, enforces the current-head requirement.
    if apply_head is None or apply_head >= RETAINED_FIELD_DEFINITION_PATCH_EFFECTS_HEAD:
        for (
            (
                name,
                _identity,
            ),
            signature,
        ) in RETAINED_FIELD_DEFINITION_PATCH_EFFECTS_CONTROL_FUNCTIONS.items():
            await connection.execute(
                "GRANT EXECUTE ON FUNCTION "
                f'"control".{quote_identifier(name)}({signature}) '
                f"TO {quote_identifier(CONTROL_ROLE)}"
            )
        for (
            (
                name,
                _identity,
            ),
            signature,
        ) in RETAINED_FIELD_DEFINITION_PATCH_EFFECTS_WORKER_FUNCTIONS.items():
            await connection.execute(
                "GRANT EXECUTE ON FUNCTION "
                f'"control".{quote_identifier(name)}({signature}) '
                'TO "slaif_review_worker"'
            )
    # 084/1-a phase handling: the 082_001 same-workspace re-review
    # surface exists only from that head forward, so the grant is
    # phase-guarded and a historical-phase database is not an error.
    # Only the human entry point is grantable; the owner-internal
    # transition helper keeps every role denied.
    if apply_head is None or apply_head >= SAME_WORKSPACE_RE_REVIEW_HEAD:
        await connection.execute(
            "GRANT EXECUTE ON FUNCTION "
            f'"control".{quote_identifier(_RE_REVIEW_HUMAN[0])}'
            f"({SAME_WORKSPACE_RE_REVIEW_FUNCTIONS[_RE_REVIEW_HUMAN]}) "
            f"TO {quote_identifier(CONTROL_ROLE)}"
        )
    await connection.execute('GRANT USAGE ON SCHEMA "control" TO "slaif_public_reader"')
    for (name, _identity), signature in PUBLIC_RESOLVER_FUNCTIONS.items():
        await connection.execute(
            "GRANT EXECUTE ON FUNCTION "
            f'"control".{quote_identifier(name)}({signature}) '
            'TO "slaif_public_reader", "slaif_preview_reader"'
        )
    await connection.execute(
        'GRANT USAGE ON SCHEMA "control" TO "slaif_preview_reader"'
    )
    for (name, _identity), signature in PREVIEW_RENDER_FUNCTIONS.items():
        if name in frozen_read_names:
            await _grant_control_if_present(name, signature, "slaif_preview_reader")
        else:
            # Older required functions keep the strict grant: a missing
            # object is an error, never a silently skipped grant.
            await connection.execute(
                "GRANT EXECUTE ON FUNCTION "
                f'"control".{quote_identifier(name)}({signature}) '
                'TO "slaif_preview_reader"'
            )
    for (name, _identity), signature in RENDER_METADATA_FUNCTIONS.items():
        await connection.execute(
            "GRANT EXECUTE ON FUNCTION "
            f'"control".{quote_identifier(name)}({signature}) '
            'TO "slaif_public_reader", "slaif_preview_reader"'
        )
    for (name, _identity), signature in RENDER_CONTENT_FUNCTIONS.items():
        await connection.execute(
            "GRANT EXECUTE ON FUNCTION "
            f'"content".{quote_identifier(name)}({signature}) '
            'TO "slaif_public_reader", "slaif_preview_reader"'
        )


async def _role_violations(connection: asyncpg.Connection[Any]) -> list[str]:
    violations: list[str] = []
    rows = await connection.fetch(
        "SELECT rolname::text, rolsuper, rolcreatedb, rolcreaterole, rolinherit, "
        "rolcanlogin, rolreplication, rolbypassrls FROM pg_catalog.pg_roles "
        "WHERE rolname = ANY($1::text[]) ORDER BY rolname",
        list(ROLE_NAMES),
    )
    by_name = {row[0]: tuple(row[1:]) for row in rows}
    for role in ROLE_NAMES:
        flags = by_name.get(role)
        if flags is None:
            violations.append(f"role/{role}/missing")
        elif any(flags):
            labels = (
                "superuser",
                "createdb",
                "createrole",
                "inherit",
                "login",
                "replication",
                "bypassrls",
            )
            enabled = ",".join(
                label for label, value in zip(labels, flags, strict=True) if value
            )
            violations.append(f"role/{role}/unsafe-attributes:{enabled}")

    edges = await connection.fetch(
        "SELECT granted.rolname::text, member.rolname::text, "
        "membership.admin_option "
        "FROM pg_catalog.pg_auth_members membership "
        "JOIN pg_catalog.pg_roles granted ON granted.oid = membership.roleid "
        "JOIN pg_catalog.pg_roles member ON member.oid = membership.member "
        "WHERE member.rolname = ANY($1::text[]) "
        "ORDER BY granted.rolname, member.rolname",
        list(ROLE_NAMES),
    )
    # Exact privilege-role membership contract: no privilege role may be
    # a member of any role, except the two provisioning-invariant edges
    # re-established by role provisioning (both also granted by the
    # 072_001 upgrade, whose downgrade removes the worker edge, so
    # owner-only edges are valid between downgrade and re-provision):
    # the owner's ADMIN-option membership in the reviewer role (lets
    # migrations running as slaif_owner manage reviewer membership) and
    # the review worker's reviewer membership (sole reviewer process).
    expected_edges = {
        ("slaif_reviewer", "slaif_owner", True),
        ("slaif_reviewer", "slaif_review_worker", False),
    }
    actual_edges = {(granted, member, bool(admin)) for granted, member, admin in edges}
    for granted, member, admin in edges:
        if (granted, member, bool(admin)) not in expected_edges:
            violations.append(f"membership/{member}/can-set-role:{granted}")
    if ("slaif_reviewer", "slaif_owner", True) not in actual_edges:
        violations.append("membership/slaif_owner/missing-reviewer-admin")

    direct_edges = await connection.fetch(
        "SELECT member.rolname::text, granted.rolname::text "
        "FROM pg_catalog.pg_auth_members membership "
        "JOIN pg_catalog.pg_roles member ON member.oid = membership.member "
        "JOIN pg_catalog.pg_roles granted ON granted.oid = membership.roleid "
        "WHERE granted.rolname = ANY($1::text[]) "
        "ORDER BY member.rolname, granted.rolname",
        list(ROLE_NAMES),
    )
    combined = await connection.fetch(
        "SELECT principal.rolname::text, "
        "array_agg(target.rolname::text ORDER BY target.rolname) "
        "FROM pg_catalog.pg_roles principal "
        "CROSS JOIN pg_catalog.pg_roles target "
        "WHERE target.rolname = ANY($1::text[]) "
        "AND NOT (principal.rolsuper OR principal.rolcreaterole) "
        "AND pg_has_role(principal.oid, target.oid, 'MEMBER') "
        "GROUP BY principal.oid, principal.rolname HAVING count(*) > 1 "
        "ORDER BY principal.rolname",
        list(ROLE_NAMES),
    )
    for principal, authorities in combined:
        # The 072_001 reviewer delegation makes the owner and the review
        # worker (and the logins that SET ROLE into them) members of TWO
        # product roles: their own plus slaif_reviewer, reached only
        # transitively. That exact shape is the allowed exception; any
        # other multi-membership principal is a violation.
        base = {
            granted
            for member, granted in direct_edges
            if member == principal and granted != "slaif_reviewer"
        }
        if principal in ROLE_NAMES:
            base.add(principal)
        family = base in (
            {OWNER_ROLE},
            {"slaif_review_worker"},
        )
        if family and any(
            granted == "slaif_reviewer"
            for member, granted in direct_edges
            if member == principal
        ):
            family = principal in (OWNER_ROLE, "slaif_review_worker")
        if not family:
            violations.append(
                f"membership/{principal}/combined-roles:{','.join(authorities)}"
            )
    return violations


async def _schema_violations(
    connection: asyncpg.Connection[Any], *, readiness_state: ReadinessState
) -> list[str]:
    violations: list[str] = []
    # The expectation sets below are head-aware: a grant introduced by a
    # specific migration must not be demanded on databases below that
    # head (a HARDENED 076-era database never received the 079 content
    # USAGE for the control role, for example).  A missing/unreadable
    # version row fails closed to "at or above head", mirroring the
    # 083/10-a worker direct-usage check at the end of this function.
    try:
        version = await connection.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
    except asyncpg.PostgresError:
        version = None
    head_number: int | None = None
    if version is not None:
        try:
            head_number = int(str(version).split("_", 1)[0])
        except ValueError:
            head_number = None
    schemas = await connection.fetch(
        "SELECT namespace_.nspname::text, owner.rolname::text, "
        "EXISTS (SELECT 1 FROM aclexplode(COALESCE(namespace_.nspacl, "
        "acldefault('n', namespace_.nspowner))) acl "
        "WHERE acl.grantee = 0 AND acl.privilege_type IN ('USAGE', 'CREATE')) "
        "FROM pg_catalog.pg_namespace namespace_ "
        "JOIN pg_catalog.pg_roles owner ON owner.oid = namespace_.nspowner "
        "WHERE namespace_.nspname = ANY($1::text[]) ORDER BY namespace_.nspname",
        [*PRODUCT_SCHEMAS, "agentcow"],
    )
    by_name = {row[0]: (row[1], row[2]) for row in schemas}
    for schema in (*PRODUCT_SCHEMAS, "agentcow"):
        schema_state = by_name.get(schema)
        if schema_state is None:
            violations.append(f"schema/{schema}/missing")
            continue
        owner, public_access = schema_state
        if owner != OWNER_ROLE:
            violations.append(f"schema/{schema}/owner:{owner}")
        if public_access:
            violations.append(f"schema/{schema}/public-authority")
        for role in ROLE_NAMES[1:]:
            can_create, can_use = await connection.fetchrow(
                "SELECT "
                "EXISTS (SELECT 1 FROM pg_catalog.pg_roles reachable "
                "WHERE pg_has_role($1, reachable.rolname, 'MEMBER') "
                "AND has_schema_privilege(reachable.oid, $2, 'CREATE')), "
                "EXISTS (SELECT 1 FROM pg_catalog.pg_roles reachable "
                "WHERE pg_has_role($1, reachable.rolname, 'MEMBER') "
                "AND has_schema_privilege(reachable.oid, $2, 'USAGE'))",
                role,
                schema,
            )
            if can_create:
                violations.append(f"schema/{schema}/{role}/create")
            expected_usage = (
                (
                    schema == "control"
                    and role
                    in {
                        *CAPABILITY_READ_ROLES,
                        "slaif_agent_runtime",
                        "slaif_public_reader",
                        "slaif_preview_reader",
                        "slaif_editor_runtime",
                        "slaif_media",
                        "slaif_review_worker",
                    }
                )
                or (schema == "audit" and role == "slaif_review_worker")
                or (
                    readiness_state is ReadinessState.HARDENED
                    and (
                        (
                            schema == "content"
                            and role
                            in (
                                *RUNTIME_ROLES,
                                *REVIEWER_ROLES,
                                *READ_ROLES,
                                "slaif_media",
                                "slaif_review_worker",
                            )
                        )
                        or (
                            # 079_001: at or after the reviewed-operation-
                            # binding head the Control process resolves the
                            # public COW session's qualified trusted
                            # producer call and holds content USAGE directly
                            # (head-gated grant in apply_product_privileges).
                            # Historical HARDENED heads below 079 never
                            # received the grant and must not be demanded
                            # to have it.
                            schema == "content"
                            and role == "slaif_control"
                            and (
                                head_number is None
                                or head_number >= REVIEWED_OPERATION_BINDING_HEAD
                            )
                        )
                        or (
                            schema == FOUNDATION_SCHEMA
                            and role in (*REVIEWER_ROLES, "slaif_review_worker")
                        )
                    )
                )
            )
            if bool(can_use) != expected_usage:
                usage_state = "missing-usage" if expected_usage else "usage"
                violations.append(f"schema/{schema}/{role}/{usage_state}")
    # 083/10-a: the 077_001 publication helper is EXECUTED by the worker's
    # own effective role inside the reviewer transaction, and NOINHERIT
    # membership in the reviewer role carries no inherited content USAGE.
    # The membership-reachable check above cannot prove the SAME effective
    # role resolves the schema, so at or after the 077 head (a missing
    # marker fails closed) the worker must hold content USAGE directly.
    # Historical 075/076 phases and non-HARDENED states are explicitly
    # exempt; the forbidden reachable-role checks above are untouched.
    if readiness_state is ReadinessState.HARDENED and (
        head_number is None or head_number >= MEDIA_PUBLICATION_HEAD
    ):
        worker_direct_use = await connection.fetchval(
            "SELECT has_schema_privilege('slaif_review_worker', 'content', 'USAGE')"
        )
        if not worker_direct_use:
            violations.append(
                "schema/content/slaif_review_worker/effective-usage-missing"
            )
    return violations


async def _relation_violations(
    connection: asyncpg.Connection[Any], *, readiness_state: ReadinessState
) -> list[str]:
    violations: list[str] = []
    relations = await connection.fetch(
        "SELECT namespace_.nspname::text, class_.relname::text, class_.relkind::text, "
        "owner.rolname::text, class_.oid::bigint "
        "FROM pg_catalog.pg_class class_ "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = class_.relnamespace "
        "JOIN pg_catalog.pg_roles owner ON owner.oid = class_.relowner "
        "WHERE namespace_.nspname = ANY($1::text[]) "
        "AND class_.relkind IN ('r', 'p', 'v', 'm', 'S') "
        "ORDER BY namespace_.nspname, class_.relname",
        [*PRODUCT_SCHEMAS, "agentcow"],
    )
    for schema, name, kind, owner, oid in relations:
        if owner != OWNER_ROLE:
            violations.append(f"relation/{schema}.{name}/owner:{owner}")
        if readiness_state is ReadinessState.EMPTY_SAFE and schema == "content":
            violations.append(f"relation/{schema}.{name}/unexpected-clean-object")
        if (
            readiness_state is ReadinessState.EMPTY_SAFE
            and schema in {"control", "audit"}
            and (schema, name) not in ALLOWED_CLEAN_RELATIONS
        ):
            violations.append(f"relation/{schema}.{name}/unexpected-clean-object")

        for role in ROLE_NAMES[1:]:
            privileges = tuple(
                bool(value)
                for value in await connection.fetchrow(
                    "SELECT "
                    "EXISTS (SELECT 1 FROM pg_catalog.pg_roles reachable "
                    "WHERE pg_has_role($1, reachable.rolname, 'MEMBER') "
                    "AND has_table_privilege(reachable.oid, $2::oid, 'SELECT')), "
                    "EXISTS (SELECT 1 FROM pg_catalog.pg_roles reachable "
                    "WHERE pg_has_role($1, reachable.rolname, 'MEMBER') "
                    "AND has_table_privilege(reachable.oid, $2::oid, 'INSERT')), "
                    "EXISTS (SELECT 1 FROM pg_catalog.pg_roles reachable "
                    "WHERE pg_has_role($1, reachable.rolname, 'MEMBER') "
                    "AND has_table_privilege(reachable.oid, $2::oid, 'UPDATE')), "
                    "EXISTS (SELECT 1 FROM pg_catalog.pg_roles reachable "
                    "WHERE pg_has_role($1, reachable.rolname, 'MEMBER') "
                    "AND has_table_privilege(reachable.oid, $2::oid, 'DELETE')), "
                    "EXISTS (SELECT 1 FROM pg_catalog.pg_roles reachable "
                    "WHERE pg_has_role($1, reachable.rolname, 'MEMBER') "
                    "AND has_table_privilege(reachable.oid, $2::oid, 'TRUNCATE'))",
                    role,
                    oid,
                )
            )
            expected = (False, False, False, False, False)
            if (
                schema == "control"
                and kind in {"r", "p"}
                and name in CAPABILITY_READ_RELATIONS
                and role in CAPABILITY_READ_ROLES
            ):
                expected = (True, False, False, False, False)
            if (
                schema == "control"
                and kind in {"r", "p"}
                and role == "slaif_review_worker"
                and name in ("capability", "browser_run")
            ):
                expected = (True, False, False, False, False)
            if (
                schema == "control"
                and kind in {"r", "p"}
                and role == "slaif_review_worker"
                and name in ("workspace", "site")
            ):
                expected = (True, False, True, False, False)
            if (
                schema == "control"
                and kind in {"r", "p"}
                and name == "cache_outbox"
                and role == "slaif_review_worker"
            ):
                # The 083/3 outbox consumer: the worker also consumes the
                # rows it claims (UPDATE; the only new table grant).
                expected = (True, True, True, False, False)
            if (
                schema == "audit"
                and kind in {"r", "p"}
                and name == "promotion"
                and role == "slaif_review_worker"
            ):
                # Direct INSERT plus the reviewer's SELECT, reached through
                # the 072_001 reviewer delegation.
                expected = (True, True, False, False, False)
            if (
                schema == "audit"
                and kind in {"r", "p"}
                and name == "promotion"
                and role in REVIEWER_ROLES
            ):
                expected = (True, False, False, False, False)
            if (
                schema == "control"
                and kind in {"r", "p"}
                and name == "review_job"
                and role == "slaif_review_worker"
            ):
                expected = (True, True, True, False, False)
            if (
                schema == "control"
                and kind in {"r", "p"}
                and name == "review_snapshot"
                and role == "slaif_review_worker"
            ):
                expected = (True, True, False, False, False)
            if (
                readiness_state is ReadinessState.HARDENED
                and schema == "content"
                and kind == "v"
            ):
                if role in RUNTIME_ROLES:
                    expected = (True, True, True, True, False)
                elif role in (*REVIEWER_ROLES, *READ_ROLES, "slaif_review_worker"):
                    expected = (True, False, False, False, False)
            if privileges != expected:
                violations.append(
                    f"relation/{schema}.{name}/{role}/effective-dml:"
                    + ",".join(
                        privilege
                        for privilege, enabled in zip(
                            ("select", "insert", "update", "delete", "truncate"),
                            privileges,
                            strict=True,
                        )
                        if enabled
                    )
                )
            if kind == "S":
                sequence_privileges = tuple(
                    bool(value)
                    for value in await connection.fetchrow(
                        "SELECT "
                        "EXISTS (SELECT 1 FROM pg_catalog.pg_roles reachable "
                        "WHERE pg_has_role($1, reachable.rolname, 'MEMBER') "
                        "AND has_sequence_privilege("
                        "reachable.oid, $2::oid, 'SELECT')), "
                        "EXISTS (SELECT 1 FROM pg_catalog.pg_roles reachable "
                        "WHERE pg_has_role($1, reachable.rolname, 'MEMBER') "
                        "AND has_sequence_privilege("
                        "reachable.oid, $2::oid, 'UPDATE')), "
                        "EXISTS (SELECT 1 FROM pg_catalog.pg_roles reachable "
                        "WHERE pg_has_role($1, reachable.rolname, 'MEMBER') "
                        "AND has_sequence_privilege("
                        "reachable.oid, $2::oid, 'USAGE'))",
                        role,
                        oid,
                    )
                )
                # The worker's cache-outbox INSERT uses the BIGSERIAL
                # default and therefore holds exactly USAGE (surfacing
                # as SELECT + UPDATE + USAGE) on that one sequence
                # (072_001); every other non-owner sequence surface is
                # an overgrant.
                # PG16 reports a sequence USAGE grant as has_sequence_
                # privilege (SELECT=F, UPDATE=F, USAGE=T) only.
                allowed_sequence = (
                    schema == "control"
                    and name == "cache_outbox_id_seq"
                    and role == "slaif_review_worker"
                    and sequence_privileges == (False, False, True)
                )
                if any(sequence_privileges) and not allowed_sequence:
                    violations.append(
                        f"relation/{schema}.{name}/{role}/effective-sequence:"
                        + ",".join(
                            privilege
                            for privilege, enabled in zip(
                                ("select", "update", "usage"),
                                sequence_privileges,
                                strict=True,
                            )
                            if enabled
                        )
                    )
    return violations


async def _function_violations(
    connection: asyncpg.Connection[Any], *, readiness_state: ReadinessState
) -> list[str]:
    violations: list[str] = []
    functions = await connection.fetch(
        "SELECT namespace_.nspname::text, proc.proname::text, "
        "pg_catalog.pg_get_function_identity_arguments(proc.oid), proc.oid::bigint, "
        "owner.rolname::text, proc.prosecdef, "
        "COALESCE(array_to_string(proc.proconfig, ','), ''), "
        "EXISTS (SELECT 1 FROM aclexplode(COALESCE(proc.proacl, "
        "acldefault('f', proc.proowner))) acl "
        "WHERE acl.grantee = 0 AND acl.privilege_type = 'EXECUTE') "
        "FROM pg_catalog.pg_proc proc "
        "JOIN pg_catalog.pg_namespace namespace_ ON namespace_.oid = proc.pronamespace "
        "JOIN pg_catalog.pg_roles owner ON owner.oid = proc.proowner "
        "WHERE namespace_.nspname = ANY($1::text[]) "
        "ORDER BY namespace_.nspname, proc.proname, proc.oid",
        [*PRODUCT_SCHEMAS, "agentcow"],
    )
    reviewer_exec = 0
    foundation_functions = 0
    control_function_counts = {identity: 0 for identity in CONTROL_FUNCTIONS}
    # The head marker decides the phase-dependent classifications below
    # (068 media surface vs 077 publication contract).  An absent marker
    # fails closed: only the current surfaces classify, and the
    # current-head required objects are still demanded.
    try:
        version = await connection.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
    except asyncpg.PostgresError:
        version = None
    head_number: int | None = None
    if version is not None:
        try:
            head_number = int(str(version).split("_", 1)[0])
        except ValueError:
            head_number = None
    # 083/12-a: the accept surface is phase-bound.  The old digest-less
    # pair is valid exactly at a known 072..078 head; the new
    # dual-digest pair (plus the companion surface) is valid at or
    # after 079, and an unknown head validates the new surface only.
    # The unexpected-object and exactly-once requirements both follow
    # from the phase counts below.
    reviewed_binding_old_phase = (
        head_number is not None and head_number < REVIEWED_OPERATION_BINDING_HEAD
    )
    # 083/14-a: the retained heading review facts surface is
    # phase-bound the same way: valid at or after 081, and an
    # unknown head validates the current surface only.
    retained_facts_old_phase = (
        head_number is not None and head_number < RETAINED_HEADING_REVIEW_FACTS_HEAD
    )
    # 083/17-a: the retained collection projection inputs surface
    # is phase-bound the same way: valid at or after 084, and an
    # unknown head validates the current surface only.
    retained_collection_old_phase = (
        head_number is not None
        and head_number < RETAINED_COLLECTION_PROJECTION_INPUTS_HEAD
    )
    # 083/19-a: the retained field definition patch effects surface
    # is phase-bound the same way: valid at or after 086, and an
    # unknown head validates the current surface only.
    retained_field_effects_old_phase = (
        head_number is not None
        and head_number < RETAINED_FIELD_DEFINITION_PATCH_EFFECTS_HEAD
    )
    # 084/1-a: the same-workspace re-review surface is phase-bound the
    # same way: valid at or after 082, and an unknown head validates
    # the current surface only.
    re_review_old_phase = (
        head_number is not None and head_number < SAME_WORKSPACE_RE_REVIEW_HEAD
    )
    old_accept_counts = {
        _OLD_INNER_ACCEPT: 0,
        _OLD_HUMAN_ACCEPT: 0,
    }
    new_accept_counts = {
        _NEW_INNER_ACCEPT: 0,
        _NEW_HUMAN_ACCEPT: 0,
    }
    for (
        schema,
        name,
        arguments,
        oid,
        owner,
        security_definer,
        config,
        public_exec,
    ) in functions:
        control_identity = (name, arguments)
        is_control_function = (
            schema == "control" and control_identity in CONTROL_FUNCTIONS
        )
        is_agent_function = (
            schema == "control" and control_identity in AGENT_CONTROL_FUNCTIONS
        ) or (schema == "content" and control_identity in AGENT_CONTENT_FUNCTIONS)
        # Historical phase: below 077 the dropped 068 publication marker is
        # still the media content surface (slaif_media EXECUTE per 068 ACL);
        # at or after 077 it is not classified media, so any restored copy
        # with grants fails the role loop below.
        is_media_function = (
            (schema == "control" and control_identity in MEDIA_CONTROL_FUNCTIONS)
            or (schema == "content" and control_identity in MEDIA_CONTENT_FUNCTIONS)
            or (
                schema == "content"
                and control_identity == LEGACY_MEDIA_PUBLIC_MARK
                and head_number is not None
                and head_number < MEDIA_PUBLICATION_HEAD
            )
        )
        is_reviewer_content_function = (
            schema == "content" and control_identity in REVIEWER_CONTENT_FUNCTIONS
        )
        is_human_editor_function = (
            schema == "control" and control_identity in HUMAN_EDITOR_FUNCTIONS
        )
        is_review_worker_function = (
            schema == "control" and control_identity in REVIEW_WORKER_FUNCTIONS
        )
        is_old_accept_function = (
            schema == "control" and control_identity in old_accept_counts
        )
        is_new_accept_function = (
            schema == "control" and control_identity in new_accept_counts
        )
        is_old_standalone_complete = (
            schema == "control" and control_identity == _OLD_STANDALONE_COMPLETE
        )
        is_new_review_worker_function = (
            schema == "control"
            and control_identity in REVIEWED_OPERATION_BINDING_WORKER_FUNCTIONS
            and not reviewed_binding_old_phase
        )
        is_retained_facts_control_function = (
            schema == "control"
            and control_identity in RETAINED_HEADING_REVIEW_FACTS_CONTROL_FUNCTIONS
            and not retained_facts_old_phase
        )
        is_retained_facts_worker_function = (
            schema == "control"
            and control_identity in RETAINED_HEADING_REVIEW_FACTS_WORKER_FUNCTIONS
            and not retained_facts_old_phase
        )
        is_retained_collection_control_function = (
            schema == "control"
            and control_identity
            in RETAINED_COLLECTION_PROJECTION_INPUTS_CONTROL_FUNCTIONS
            and not retained_collection_old_phase
        )
        is_retained_collection_worker_function = (
            schema == "control"
            and control_identity
            in RETAINED_COLLECTION_PROJECTION_INPUTS_WORKER_FUNCTIONS
            and not retained_collection_old_phase
        )
        is_retained_field_effects_control_function = (
            schema == "control"
            and control_identity
            in RETAINED_FIELD_DEFINITION_PATCH_EFFECTS_CONTROL_FUNCTIONS
            and not retained_field_effects_old_phase
        )
        is_retained_field_effects_worker_function = (
            schema == "control"
            and control_identity
            in RETAINED_FIELD_DEFINITION_PATCH_EFFECTS_WORKER_FUNCTIONS
            and not retained_field_effects_old_phase
        )
        is_re_review_function = (
            schema == "control"
            and control_identity in SAME_WORKSPACE_RE_REVIEW_FUNCTIONS
            and not re_review_old_phase
        )
        if schema == FOUNDATION_SCHEMA:
            foundation_functions += 1
        elif is_old_accept_function:
            old_accept_counts[control_identity] += 1
        elif is_new_accept_function:
            new_accept_counts[control_identity] += 1
        elif is_control_function:
            control_function_counts[control_identity] += 1
            if not security_definer or "search_path=pg_catalog" not in config:
                violations.append(f"function/{schema}.{name}/unsafe-security-definer")
        elif is_agent_function and (
            not security_definer or "search_path=pg_catalog" not in config
        ):
            violations.append(f"function/{schema}.{name}/unsafe-security-definer")
        elif is_media_function and (
            not security_definer or "search_path=pg_catalog" not in config
        ):
            violations.append(f"function/{schema}.{name}/unsafe-security-definer")
        elif is_reviewer_content_function and (
            not security_definer or "search_path=pg_catalog" not in config
        ):
            violations.append(f"function/{schema}.{name}/unsafe-security-definer")
        elif is_human_editor_function and (
            not security_definer or "search_path=pg_catalog" not in config
        ):
            violations.append(f"function/{schema}.{name}/unsafe-security-definer")
        elif (
            is_review_worker_function
            or (is_old_standalone_complete and reviewed_binding_old_phase)
        ) and (not security_definer or "search_path=pg_catalog" not in config):
            violations.append(f"function/{schema}.{name}/unsafe-security-definer")
        elif (
            (is_old_accept_function and reviewed_binding_old_phase)
            or (is_new_accept_function and not reviewed_binding_old_phase)
            or is_new_review_worker_function
            or is_retained_facts_control_function
            or is_retained_facts_worker_function
            or is_retained_collection_control_function
            or is_retained_collection_worker_function
            or is_retained_field_effects_control_function
            or is_retained_field_effects_worker_function
            or is_re_review_function
        ) and (not security_definer or "search_path=pg_catalog" not in config):
            violations.append(f"function/{schema}.{name}/unsafe-security-definer")
        elif (
            schema == "control"
            and (name, arguments) in PREVIEW_RENDER_FUNCTIONS
            and (not security_definer or "search_path=pg_catalog" not in config)
        ):
            violations.append(f"function/{schema}.{name}/unsafe-security-definer")
        elif readiness_state is ReadinessState.EMPTY_SAFE:
            violations.append(f"function/{schema}.{name}/unexpected-clean-object")
        if owner != OWNER_ROLE:
            violations.append(f"function/{schema}.{name}/owner:{owner}")
        if public_exec:
            violations.append(f"function/{schema}.{name}/public-execute")
        for role in ROLE_NAMES[1:]:
            can_execute = await connection.fetchval(
                "SELECT EXISTS (SELECT 1 FROM pg_catalog.pg_roles reachable "
                "WHERE pg_has_role($1, reachable.rolname, 'MEMBER') "
                "AND has_function_privilege(reachable.oid, $2::oid, 'EXECUTE'))",
                role,
                oid,
            )
            public_resolver = (
                schema == "control"
                and (name, arguments) in PUBLIC_RESOLVER_FUNCTIONS
                and role in {"slaif_public_reader", "slaif_preview_reader"}
            )
            preview_render = (
                schema == "control"
                and (name, arguments) in PREVIEW_RENDER_FUNCTIONS
                and role == "slaif_preview_reader"
            )
            render_metadata = (
                schema == "control"
                and (name, arguments) in RENDER_METADATA_FUNCTIONS
                and role in {"slaif_public_reader", "slaif_preview_reader"}
            )
            render_content = (
                schema == "content"
                and (name, arguments) in RENDER_CONTENT_FUNCTIONS
                and role in {"slaif_public_reader", "slaif_preview_reader"}
            )
            is_content_model_function = (
                schema == "content"
                and name.startswith("slaif_content_type_")
                or (schema == "content" and name.startswith("slaif_field_definition_"))
                or (schema == "content" and name.startswith("slaif_content_item_"))
                or (
                    schema == "content"
                    and name.startswith("slaif_content_item_translation_")
                )
                or (schema == "content" and name.startswith("slaif_item_relation_"))
                or (schema == "content" and name.startswith("slaif_collection_view_"))
                or (schema == "content" and name.startswith("slaif_navigation_"))
                or (schema == "content" and name.startswith("slaif_locale_"))
                or (schema == "content" and name.startswith("slaif_navigation_item_"))
                or (schema == "content" and name.startswith("slaif_redirect_"))
                or (
                    schema == "content"
                    and name.startswith("slaif_proposed_side_effect_")
                )
                or (schema == "content" and name.startswith("slaif_theme_"))
                or (schema == "content" and name.startswith("slaif_page_"))
                or (schema == "content" and name.startswith("slaif_region_"))
                or (schema == "content" and name.startswith("slaif_composition_"))
                or (schema == "content" and name.startswith("slaif_media_"))
            )
            allowed = (
                (is_control_function and role == CONTROL_ROLE)
                or (is_agent_function and role == "slaif_agent_runtime")
                or (is_media_function and role == "slaif_media")
                or (
                    is_human_editor_function
                    and role
                    == (
                        CONTROL_ROLE
                        if name == "slaif_human_editor_workspace_resolve"
                        else "slaif_editor_runtime"
                    )
                )
                or public_resolver
                or preview_render
                or render_metadata
                or render_content
                or (
                    readiness_state is ReadinessState.HARDENED
                    and schema == FOUNDATION_SCHEMA
                    and role in (*REVIEWER_ROLES, "slaif_review_worker")
                )
                or (
                    readiness_state is ReadinessState.HARDENED
                    and is_content_model_function
                    and control_identity not in REVIEWER_CONTENT_FUNCTIONS
                    and role in {"slaif_editor_runtime", "slaif_control"}
                )
                or (
                    readiness_state is ReadinessState.HARDENED
                    and is_reviewer_content_function
                    and role == "slaif_review_worker"
                )
                or (is_review_worker_function and role == "slaif_review_worker")
                or (
                    is_old_accept_function
                    and reviewed_binding_old_phase
                    and role == CONTROL_ROLE
                )
                or (
                    is_old_standalone_complete
                    and reviewed_binding_old_phase
                    and role == "slaif_review_worker"
                )
                or (
                    is_new_accept_function
                    and not reviewed_binding_old_phase
                    and control_identity == _NEW_HUMAN_ACCEPT
                    and role == CONTROL_ROLE
                )
                or (is_new_review_worker_function and role == "slaif_review_worker")
                or (
                    is_new_review_worker_function
                    and control_identity == _MANIFEST_READ_IDENTITY
                    and role == CONTROL_ROLE
                )
                or (is_retained_facts_control_function and role == CONTROL_ROLE)
                or (is_retained_facts_worker_function and role == "slaif_review_worker")
                or (is_retained_collection_control_function and role == CONTROL_ROLE)
                or (
                    is_retained_collection_worker_function
                    and role == "slaif_review_worker"
                )
                or (is_retained_field_effects_control_function and role == CONTROL_ROLE)
                or (
                    is_retained_field_effects_worker_function
                    and role == "slaif_review_worker"
                )
                or (
                    is_re_review_function
                    and control_identity == _RE_REVIEW_HUMAN
                    and role == CONTROL_ROLE
                )
            )
            if can_execute and not allowed:
                violations.append(f"function/{schema}.{name}/{role}/execute")
            if is_control_function and role == CONTROL_ROLE and not can_execute:
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if is_agent_function and role == "slaif_agent_runtime" and not can_execute:
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if preview_render and not can_execute:
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if render_metadata and not can_execute:
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if render_content and not can_execute:
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if is_media_function and role == "slaif_media" and not can_execute:
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if (
                is_reviewer_content_function
                and readiness_state is ReadinessState.HARDENED
                and role == "slaif_review_worker"
                and not can_execute
            ):
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if (
                is_human_editor_function
                and role
                == (
                    CONTROL_ROLE
                    if name == "slaif_human_editor_workspace_resolve"
                    else "slaif_editor_runtime"
                )
                and not can_execute
            ):
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if (
                is_review_worker_function
                and role == "slaif_review_worker"
                and not can_execute
            ):
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if (
                is_old_accept_function
                and reviewed_binding_old_phase
                and role == CONTROL_ROLE
                and not can_execute
            ):
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if (
                is_old_standalone_complete
                and reviewed_binding_old_phase
                and role == "slaif_review_worker"
                and not can_execute
            ):
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if (
                is_new_accept_function
                and not reviewed_binding_old_phase
                and control_identity == _NEW_HUMAN_ACCEPT
                and role == CONTROL_ROLE
                and not can_execute
            ):
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if (
                is_new_review_worker_function
                and role == "slaif_review_worker"
                and not can_execute
            ):
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if (
                is_new_review_worker_function
                and control_identity == _MANIFEST_READ_IDENTITY
                and role == CONTROL_ROLE
                and not can_execute
            ):
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if (
                is_retained_facts_control_function
                and role == CONTROL_ROLE
                and not can_execute
            ):
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if (
                is_retained_facts_worker_function
                and role == "slaif_review_worker"
                and not can_execute
            ):
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if (
                is_retained_collection_control_function
                and role == CONTROL_ROLE
                and not can_execute
            ):
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if (
                is_retained_collection_worker_function
                and role == "slaif_review_worker"
                and not can_execute
            ):
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if (
                is_re_review_function
                and control_identity == _RE_REVIEW_HUMAN
                and role == CONTROL_ROLE
                and not can_execute
            ):
                violations.append(f"function/{schema}.{name}/{role}/missing-execute")
            if can_execute and allowed and schema == FOUNDATION_SCHEMA:
                reviewer_exec += 1
            if (
                can_execute
                and allowed
                and (not security_definer or "search_path=pg_catalog" not in config)
            ):
                violations.append(
                    f"function/{schema}.{name}/{role}/unsafe-security-definer"
                )
    content_views = await connection.fetchval(
        "SELECT count(*) FROM pg_catalog.pg_class class_ "
        "JOIN pg_catalog.pg_namespace namespace_ "
        "ON namespace_.oid = class_.relnamespace "
        "WHERE namespace_.nspname = 'content' AND class_.relkind = 'v'"
    )
    if foundation_functions == 0:
        violations.append("foundation/agentcow/functions/missing")
    for (name, arguments), count in control_function_counts.items():
        if count != 1:
            violations.append(f"function/control/{name}({arguments})/count:{count}")
    if (
        readiness_state is ReadinessState.HARDENED
        and content_views
        and reviewer_exec == 0
    ):
        violations.append("function/agentcow/slaif_reviewer/missing-controlled-surface")
    # 083/5-a: the 076_001 read-surface existence requirement.  At or
    # after the introducing head every required object must exist; a
    # historical 075-phase head is explicitly exempt, and an absent
    # head marker fails closed rather than silently becoming ready.
    # 083/10-a: the 077_001 media publication helper follows the same
    # phase rule one revision later (a 076 head legitimately lacks it,
    # a 077 head never validates ready without it).
    # The head marker was read once at the top of this function (a missing
    # marker stays None and fails closed in both loops).
    if head_number is None or head_number >= FROZEN_REVIEW_READ_HEAD:
        for schema, name, signature in FROZEN_REVIEW_READ_FUNCTIONS:
            exists = await connection.fetchval(
                "SELECT to_regprocedure($1)",
                f"{schema}.{quote_identifier(name)}({signature})",
            )
            if exists is None:
                violations.append(f"function/{schema}.{name}/missing-required-object")
    if head_number is None or head_number >= MEDIA_PUBLICATION_HEAD:
        for schema, name, signature in MEDIA_PUBLICATION_REQUIRED_FUNCTIONS:
            exists = await connection.fetchval(
                "SELECT to_regprocedure($1)",
                f"{schema}.{quote_identifier(name)}({signature})",
            )
            if exists is None:
                violations.append(f"function/{schema}.{name}/missing-required-object")
    if head_number is None or head_number >= RETAINED_HEADING_REVIEW_FACTS_HEAD:
        for (
            name,
            _identity,
        ), signature in (
            *RETAINED_HEADING_REVIEW_FACTS_CONTROL_FUNCTIONS.items(),
            *RETAINED_HEADING_REVIEW_FACTS_WORKER_FUNCTIONS.items(),
        ):
            exists = await connection.fetchval(
                "SELECT to_regprocedure($1)",
                f"control.{quote_identifier(name)}({signature})",
            )
            if exists is None:
                violations.append(f"function/control/{name}/missing-required-object")
    else:
        for (
            name,
            _identity,
        ), signature in (
            *RETAINED_HEADING_REVIEW_FACTS_CONTROL_FUNCTIONS.items(),
            *RETAINED_HEADING_REVIEW_FACTS_WORKER_FUNCTIONS.items(),
        ):
            exists = await connection.fetchval(
                "SELECT to_regprocedure($1)",
                f"control.{quote_identifier(name)}({signature})",
            )
            if exists is not None:
                violations.append(
                    f"function/control/{name}/unexpected-retained-facts-object"
                )
    # 083/17-a: the retained collection projection inputs surface
    # exists exactly in its own phase (missing at or after the
    # introducing head is a violation; present below it is an
    # unexpected restored object).
    if head_number is None or head_number >= RETAINED_COLLECTION_PROJECTION_INPUTS_HEAD:
        for (
            name,
            _identity,
        ), signature in (
            *RETAINED_COLLECTION_PROJECTION_INPUTS_CONTROL_FUNCTIONS.items(),
            *RETAINED_COLLECTION_PROJECTION_INPUTS_WORKER_FUNCTIONS.items(),
        ):
            exists = await connection.fetchval(
                "SELECT to_regprocedure($1)",
                f"control.{quote_identifier(name)}({signature})",
            )
            if exists is None:
                violations.append(f"function/control/{name}/missing-required-object")
    else:
        for (
            name,
            _identity,
        ), signature in (
            *RETAINED_COLLECTION_PROJECTION_INPUTS_CONTROL_FUNCTIONS.items(),
            *RETAINED_COLLECTION_PROJECTION_INPUTS_WORKER_FUNCTIONS.items(),
        ):
            exists = await connection.fetchval(
                "SELECT to_regprocedure($1)",
                f"control.{quote_identifier(name)}({signature})",
            )
            if exists is not None:
                violations.append(
                    f"function/control/{name}/"
                    "unexpected-retained-collection-inputs-object"
                )
    # 083/19-a: the retained field definition patch effects surface
    # exists exactly in its own phase (missing at or after the
    # introducing head is a violation; present below it is an
    # unexpected restored object).
    if (
        head_number is None
        or head_number >= RETAINED_FIELD_DEFINITION_PATCH_EFFECTS_HEAD
    ):
        for (
            name,
            _identity,
        ), signature in (
            *RETAINED_FIELD_DEFINITION_PATCH_EFFECTS_CONTROL_FUNCTIONS.items(),
            *RETAINED_FIELD_DEFINITION_PATCH_EFFECTS_WORKER_FUNCTIONS.items(),
        ):
            exists = await connection.fetchval(
                "SELECT to_regprocedure($1)",
                f"control.{quote_identifier(name)}({signature})",
            )
            if exists is None:
                violations.append(f"function/control/{name}/missing-required-object")
    else:
        for (
            name,
            _identity,
        ), signature in (
            *RETAINED_FIELD_DEFINITION_PATCH_EFFECTS_CONTROL_FUNCTIONS.items(),
            *RETAINED_FIELD_DEFINITION_PATCH_EFFECTS_WORKER_FUNCTIONS.items(),
        ):
            exists = await connection.fetchval(
                "SELECT to_regprocedure($1)",
                f"control.{quote_identifier(name)}({signature})",
            )
            if exists is not None:
                violations.append(
                    f"function/control/{name}/unexpected-retained-field-effects-object"
                )
    # 084/1-a: the same-workspace re-review surface exists exactly in
    # its own phase.  The owner-internal helper carries no role
    # EXECUTE at any head, so the grant loop above already refuses a
    # granted copy in every phase.
    if head_number is None or head_number >= SAME_WORKSPACE_RE_REVIEW_HEAD:
        for (
            name,
            _identity,
        ), signature in SAME_WORKSPACE_RE_REVIEW_FUNCTIONS.items():
            exists = await connection.fetchval(
                "SELECT to_regprocedure($1)",
                f"control.{quote_identifier(name)}({signature})",
            )
            if exists is None:
                violations.append(f"function/control/{name}/missing-required-object")
    else:
        for (
            name,
            _identity,
        ), signature in SAME_WORKSPACE_RE_REVIEW_FUNCTIONS.items():
            exists = await connection.fetchval(
                "SELECT to_regprocedure($1)",
                f"control.{quote_identifier(name)}({signature})",
            )
            if exists is not None:
                violations.append(
                    f"function/control/{name}/unexpected-re-review-object"
                )
    # 083/12-a: the phase-bound accept surface counts exactly once in
    # its own phase; a foreign-phase object is an unexpected-object
    # violation in both directions.
    if reviewed_binding_old_phase:
        phase_accept_counts = old_accept_counts
        other_accept_counts = new_accept_counts
        unexpected_label = "unexpected-new-accept-object"
    else:
        phase_accept_counts = new_accept_counts
        other_accept_counts = old_accept_counts
        unexpected_label = "unexpected-old-accept-object"
    for (name, arguments), count in phase_accept_counts.items():
        if count != 1:
            violations.append(f"function/control/{name}({arguments})/count:{count}")
    for (name, arguments), count in other_accept_counts.items():
        if count != 0:
            violations.append(
                f"function/control/{name}({arguments})/{unexpected_label}"
            )
    # The phase-bound required objects: the valid-phase accept pair and
    # the companion surface at or after 079, plus the standalone
    # completion which remains deployed in every phase.
    if head_number is None or head_number >= REVIEWED_OPERATION_BINDING_HEAD:
        required_accept = REVIEWED_OPERATION_BINDING_NEW_ACCEPT_FUNCTIONS
        required_extra = {
            **REVIEWED_OPERATION_BINDING_WORKER_FUNCTIONS,
            _OLD_STANDALONE_COMPLETE: "uuid, jsonb",
        }
    else:
        required_accept = REVIEWED_OPERATION_BINDING_OLD_ACCEPT_FUNCTIONS
        required_extra = {_OLD_STANDALONE_COMPLETE: "uuid, jsonb"}
    for (name, _identity), signature in (
        *required_accept.items(),
        *required_extra.items(),
    ):
        exists = await connection.fetchval(
            "SELECT to_regprocedure($1)",
            f"control.{quote_identifier(name)}({signature})",
        )
        if exists is None:
            violations.append(f"function/control/{name}/missing-required-object")
    if reviewed_binding_old_phase:
        for (
            name,
            _identity,
        ), signature in REVIEWED_OPERATION_BINDING_WORKER_FUNCTIONS.items():
            exists = await connection.fetchval(
                "SELECT to_regprocedure($1)",
                f"control.{quote_identifier(name)}({signature})",
            )
            if exists is not None:
                violations.append(
                    f"function/control/{name}/unexpected-reviewed-binding-object"
                )
    return violations


async def verify_database_privileges(
    connection: asyncpg.Connection[Any], *, readiness_state: ReadinessState
) -> PrivilegeValidation:
    """Verify effective roles, owners, schemas, relations, and functions."""

    if readiness_state is ReadinessState.PENDING:
        return PrivilegeValidation(
            safe=False, violations=("marker/readiness-state/pending",)
        )

    inventory_violations = []
    if readiness_state is ReadinessState.EMPTY_SAFE:
        inventory_violations = [
            f"content/object/{item.category}/{item.identity}/unexpected-empty-object"
            for item in await content_object_inventory(connection)
        ]
    elif not await content_object_inventory(connection):
        inventory_violations = ["content/object/missing-hardened-inventory"]
    violations = [
        *inventory_violations,
        *(await _role_violations(connection)),
        *(await _schema_violations(connection, readiness_state=readiness_state)),
        *(await _relation_violations(connection, readiness_state=readiness_state)),
        *(await _function_violations(connection, readiness_state=readiness_state)),
    ]
    ordered = tuple(sorted(set(violations)))
    return PrivilegeValidation(safe=not ordered, violations=ordered)


__all__ = [
    "ALLOWED_CLEAN_RELATIONS",
    "AGENT_CONTENT_FUNCTIONS",
    "AGENT_CONTROL_FUNCTIONS",
    "CAPABILITY_READ_RELATIONS",
    "CAPABILITY_READ_ROLES",
    "CONTROL_FUNCTIONS",
    "CONTROL_READINESS_FUNCTION",
    "ContentObject",
    "LEGACY_MEDIA_PUBLIC_MARK",
    "HUMAN_EDITOR_FUNCTIONS",
    "MEDIA_CONTENT_FUNCTIONS",
    "MEDIA_CONTROL_FUNCTIONS",
    "MEDIA_PUBLICATION_HEAD",
    "RETAINED_HEADING_REVIEW_FACTS_HEAD",
    "RETAINED_HEADING_REVIEW_FACTS_CONTROL_FUNCTIONS",
    "RETAINED_COLLECTION_PROJECTION_INPUTS_HEAD",
    "RETAINED_COLLECTION_PROJECTION_INPUTS_CONTROL_FUNCTIONS",
    "RETAINED_COLLECTION_PROJECTION_INPUTS_WORKER_FUNCTIONS",
    "RETAINED_HEADING_REVIEW_FACTS_WORKER_FUNCTIONS",
    "SAME_WORKSPACE_RE_REVIEW_FUNCTIONS",
    "SAME_WORKSPACE_RE_REVIEW_HEAD",
    "MEDIA_PUBLICATION_REQUIRED_FUNCTIONS",
    "REVIEWED_OPERATION_BINDING_CONTROL_FUNCTIONS",
    "REVIEWED_OPERATION_BINDING_HEAD",
    "REVIEWED_OPERATION_BINDING_NEW_ACCEPT_FUNCTIONS",
    "REVIEWED_OPERATION_BINDING_OLD_ACCEPT_FUNCTIONS",
    "REVIEWED_OPERATION_BINDING_WORKER_FUNCTIONS",
    "REVIEWER_CONTENT_FUNCTIONS",
    "PrivilegeValidation",
    "REVIEW_WORKER_FUNCTIONS",
    "apply_product_privileges",
    "content_inventory_fingerprint",
    "content_object_inventory",
    "foundation_object_inventory",
    "revoke_public_foundation_access",
    "verify_database_privileges",
]
