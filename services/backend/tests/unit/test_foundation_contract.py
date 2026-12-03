"""Metadata, public-API, lock, and package-content qualification tests."""

from __future__ import annotations

import ast
import email.parser
import hashlib
import importlib
import importlib.metadata
import re
import subprocess
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path

from packaging.specifiers import SpecifierSet
from packaging.version import Version
from slaif_agent_site.agent_state import foundation
from slaif_agent_site.db.migrations import migration_heads, migration_history

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
FOUNDATION_VERSION = "0.2.1"
FOUNDATION_WHEEL_SHA256 = (
    "315f5172506076f59bc84d607c0e4494b888bd126d875a61515ae5278824952f"
)
FOUNDATION_SDIST_SHA256 = (
    "6556d567eaa1f449e0f729d01aae1eb2b645e8f76e22e333cebdd04e1a5331f6"
)
ALEMBIC_VERSION = "1.19.1"
ALEMBIC_WHEEL_SHA256 = (
    "b39018cb3d9413a19cbd54cf3c02ad33998641f0538eb77413a488a21c3e14be"
)
ALEMBIC_SDIST_SHA256 = (
    "e0fca0518118c78acc493e31bcb5402f190057aaf6df8b5b95ce94c4789cf648"
)
SQLALCHEMY_VERSION = "2.0.52"
SQLALCHEMY_PY3_WHEEL_SHA256 = (
    "3b81b8363a919ce53453591cdb93702e6bd54ade6c4fa2f468fc053baee5ed89"
)
SQLALCHEMY_SDIST_SHA256 = (
    "5e2d46356ac2ccb7d268ab6c2319ac6a2b42f1b8d5fd8bd3d46855cd82abee97"
)
EXPECTED_PUBLIC_API = {
    "CowConflict",
    "CowConflictError",
    "CowPostgresConfig",
    "CowPrivilegeValidation",
    "CowPromotionStateError",
    "CowReviewer",
    "CowSession",
    "DiscardResult",
    "PromotionResult",
    "asyncpg_cow_reviewer",
    "asyncpg_cow_session",
    "deploy_cow_functions",
    "disable_cow",
    "disable_cow_schema",
    "enable_cow_schema",
    "get_cow_conflicts",
    "get_operation_dependencies",
    "get_session_operations",
    "get_cow_status",
    "harden_cow_schema",
    "validate_cow_schema_privileges",
}
NEW_PACKAGE_FILES = {
    "slaif_agent_site/agent_api/__init__.py",
    "slaif_agent_site/agent_api/__main__.py",
    "slaif_agent_site/agent_api/app.py",
    "slaif_agent_site/agent_api/browser_http.py",
    "slaif_agent_site/agent_api/browser_service.py",
    "slaif_agent_site/agent_api/config.py",
    "slaif_agent_site/agent_api/database.py",
    "slaif_agent_site/agent_api/dispatcher.py",
    "slaif_agent_site/agent_state/mutations.py",
    "slaif_agent_site/agent_state/reads.py",
    "slaif_agent_site/agent_state/locks.py",
    "slaif_agent_site/content_model/bounded_embed.py",
    "slaif_agent_site/content_model/canonical.py",
    "slaif_agent_site/content_model/component_facets.py",
    "slaif_agent_site/application.py",
    "slaif_agent_site/authority.py",
    "slaif_agent_site/bootstrap/__init__.py",
    "slaif_agent_site/bootstrap/__main__.py",
    "slaif_agent_site/bootstrap/config.py",
    "slaif_agent_site/bootstrap/service.py",
    "slaif_agent_site/bootstrap/setup_token.py",
    "slaif_agent_site/browser_preview_credentials.py",
    "slaif_agent_site/browser_worker_client.py",
    "slaif_agent_site/browser_contracts.py",
    "slaif_agent_site/config.py",
    "slaif_agent_site/control_api/__init__.py",
    "slaif_agent_site/control_api/__main__.py",
    "slaif_agent_site/control_api/app.py",
    "slaif_agent_site/control_api/config.py",
    "slaif_agent_site/control_api/database.py",
    "slaif_agent_site/correlation.py",
    "slaif_agent_site/db/__init__.py",
    "slaif_agent_site/db/alembic/env.py",
    "slaif_agent_site/db/alembic/script.py.mako",
    "slaif_agent_site/db/alembic/versions/006_001_postgres_bootstrap.py",
    "slaif_agent_site/db/alembic/versions/007_001_control_readiness.py",
    "slaif_agent_site/db/alembic/versions/008_001_installation_state.py",
    "slaif_agent_site/db/alembic/versions/009_001_local_identity.py",
    "slaif_agent_site/db/alembic/versions/013_001_site_foundation.py",
    "slaif_agent_site/db/alembic/versions/014_001_human_rbac.py",
    "slaif_agent_site/db/alembic/versions/015_001_admin_read_model.py",
    "slaif_agent_site/db/alembic/versions/016_001_content_model_tables.py",
    "slaif_agent_site/db/alembic/versions/025_001_agent_mutation_surface.py",
    "slaif_agent_site/db/alembic/versions/026_001_agent_site_binding.py",
    "slaif_agent_site/db/alembic/versions/027_001_qualify_content_function_columns.py",
    "slaif_agent_site/db/alembic/versions/028_001_human_editor_workspace_envelope.py",
    "slaif_agent_site/db/alembic/versions/029_001_agent_semantic_read_surface.py",
    "slaif_agent_site/db/alembic/versions/030_001_media_service_surface.py",
    "slaif_agent_site/db/alembic/versions/031_001_media_security_hardening.py",
    "slaif_agent_site/db/alembic/versions/032_001_render_preview_authorization.py",
    "slaif_agent_site/db/alembic/versions/033_001_render_preview_recheck.py",
    "slaif_agent_site/db/alembic/versions/034_001_render_preview_lock_order.py",
    "slaif_agent_site/db/alembic/versions/035_001_browser_run_control_plane.py",
    "slaif_agent_site/db/alembic/versions/036_001_render_browser_preview_authority.py",
    "slaif_agent_site/db/alembic/versions/037_001_browser_artifact_worker_binding.py",
    "slaif_agent_site/db/alembic/versions/038_001_human_agent_session_control_plane.py",
    "slaif_agent_site/db/alembic/versions/039_001_complete_session_authority_and_proof.py",
    "slaif_agent_site/db/alembic/versions/040_001_editable_domain_substrate.py",
    "slaif_agent_site/db/alembic/versions/041_001_agent_semantic_audit.py",
    "slaif_agent_site/db/alembic/versions/041_001_collection_query_contract.py",
    "slaif_agent_site/db/alembic/versions/042_001_site_data_substrate.py",
    "slaif_agent_site/db/alembic/versions/044_001_agent_resource_constraints.py",
    "slaif_agent_site/db/alembic/versions/045_001_agent_semantic_audit_delete_quota.py",
    "slaif_agent_site/db/alembic/versions/046_001_complete_agent_content_item_crud.py",
    "slaif_agent_site/db/alembic/versions/047_001_repair_item_semantics_and_translations.py",
    "slaif_agent_site/db/alembic/versions/048_001_agent_relations_and_collection_views.py",
    "slaif_agent_site/db/alembic/versions/049_001_agent_page_structure.py",
    "slaif_agent_site/db/alembic/versions/050_001_agent_locale_navigation.py",
    "slaif_agent_site/db/alembic/versions/051_001_agent_redirect_semantics.py",
    "slaif_agent_site/db/alembic/versions/052_001_render_structure_projection.py",
    "slaif_agent_site/db/alembic/versions/053_001_locale_route_integrity.py",
    "slaif_agent_site/db/alembic/versions/054_001_preview_recheck_modes.py",
    "slaif_agent_site/db/alembic/versions/055_001_redirect_dependency_cow_tombstone.py",
    "slaif_agent_site/db/alembic/versions/056_001_dynamic_render_collection_contract.py",
    "slaif_agent_site/db/alembic/versions/057_001_navigation_dynamic_route_integrity.py",
    "slaif_agent_site/db/alembic/versions/058_001_internal_navigation_dependencies.py",
    "slaif_agent_site/db/alembic/versions/059_001_locale_neutral_internal_render.py",
    "slaif_agent_site/db/alembic/versions/060_001_agent_component_semantics.py",
    "slaif_agent_site/db/alembic/versions/061_001_agent_component_design_semantics.py",
    "slaif_agent_site/db/alembic/versions/062_001_component_authority_repairs.py",
    "slaif_agent_site/db/alembic/versions/063_001_component_audit_repairs.py",
    "slaif_agent_site/db/alembic/versions/064_001_component_move_responsive.py",
    "slaif_agent_site/db/alembic/versions/065_001_bounded_theme_tokens.py",
    "slaif_agent_site/db/alembic/versions/066_001_page_style_overrides.py",
    "slaif_agent_site/db/alembic/versions/067_001_global_region_data_plane.py",
    "slaif_agent_site/db/alembic/versions/068_001_media_publication_core.py",
    "slaif_agent_site/db/alembic/versions/069_001_human_agent_workspace_editor.py",
    "slaif_agent_site/db/alembic/versions/070_001_freeze_immutable_review_snapshot.py",
    "slaif_agent_site/db/alembic/versions/071_001_review_surface_read_model.py",
    "slaif_agent_site/db/alembic/versions/072_001_real_human_accept.py",
    "slaif_agent_site/db/alembic/versions/073_001_real_human_discard.py",
    "slaif_agent_site/db/alembic/versions/074_001_cache_outbox_consumer.py",
    "slaif_agent_site/db/alembic/versions/075_001_freeze_revision_coherence.py",
    "slaif_agent_site/db/alembic/versions/076_001_faithful_frozen_review.py",
    "slaif_agent_site/db/alembic/versions/077_001_workspace_isolated_media.py",
    "slaif_agent_site/db/alembic/versions/078_001_trusted_mutation_completions.py",
    "slaif_agent_site/db/alembic/versions/079_001_reviewed_operation_binding.py",
    "slaif_agent_site/db/alembic/versions/080_001_heading_row_effect.py",
    "slaif_agent_site/db/alembic/versions/081_001_retained_heading_review_facts.py",
    "slaif_agent_site/db/alembic/versions/082_001_same_workspace_re_review.py",
    "slaif_agent_site/db/alembic/versions/083_001_collection_view_field_input.py",
    "slaif_agent_site/db/alembic/versions/084_001_retained_collection_projection_inputs.py",
    "slaif_agent_site/db/alembic/versions/085_001_field_definition_patch_row_effect.py",
    "slaif_agent_site/db/alembic/versions/086_001_retained_field_definition_patch_effects.py",
    "slaif_agent_site/db/alembic/versions/087_001_field_revision_producer.py",
    "slaif_agent_site/db/connections.py",
    "slaif_agent_site/db/executor.py",
    "slaif_agent_site/db/migrations.py",
    "slaif_agent_site/db/privileges.py",
    "slaif_agent_site/db/readiness.py",
    "slaif_agent_site/db/roles.py",
    "slaif_agent_site/identity/__init__.py",
    "slaif_agent_site/identity/models.py",
    "slaif_agent_site/identity/authentication.py",
    "slaif_agent_site/identity/passwords.py",
    "slaif_agent_site/identity/sessions.py",
    "slaif_agent_site/human_authorization/__init__.py",
    "slaif_agent_site/human_authorization/catalog.py",
    "slaif_agent_site/human_authorization/models.py",
    "slaif_agent_site/human_authorization/service.py",
    "slaif_agent_site/sites/__init__.py",
    "slaif_agent_site/sites/models.py",
    "slaif_agent_site/sites/normalization.py",
    "slaif_agent_site/sites/service.py",
    "slaif_agent_site/sites/resolver.py",
    "slaif_agent_site/editor_api/__init__.py",
    "slaif_agent_site/editor_api/__main__.py",
    "slaif_agent_site/editor_api/app.py",
    "slaif_agent_site/editor_api/config.py",
    "slaif_agent_site/editor_api/database.py",
    "slaif_agent_site/editor_api/global_region_http.py",
    "slaif_agent_site/editor_api/mutations.py",
    "slaif_agent_site/errors.py",
    "slaif_agent_site/health.py",
    "slaif_agent_site/logging.py",
    "slaif_agent_site/mcp_adapter/__init__.py",
    "slaif_agent_site/mcp_adapter/__main__.py",
    "slaif_agent_site/mcp_adapter/app.py",
    "slaif_agent_site/media_gc/__init__.py",
    "slaif_agent_site/media_gc/__main__.py",
    "slaif_agent_site/media_service/__init__.py",
    "slaif_agent_site/media_service/__main__.py",
    "slaif_agent_site/media_service/app.py",
    "slaif_agent_site/media_service/auth.py",
    "slaif_agent_site/media_service/config.py",
    "slaif_agent_site/media_service/database.py",
    "slaif_agent_site/media_service/finalize.py",
    "slaif_agent_site/media_service/media_http.py",
    "slaif_agent_site/media_service/multipart.py",
    "slaif_agent_site/media_service/pdf_policy.py",
    "slaif_agent_site/media_service/store.py",
    "slaif_agent_site/render_api/__init__.py",
    "slaif_agent_site/render_api/__main__.py",
    "slaif_agent_site/render_api/app.py",
    "slaif_agent_site/render_api/config.py",
    "slaif_agent_site/render_api/database.py",
    "slaif_agent_site/render_api/projection.py",
    "slaif_agent_site/render_api/frozen_source.py",
    "slaif_agent_site/render_api/site_http.py",
    "slaif_agent_site/content_model/design_system.py",
    "slaif_agent_site/review_worker/__init__.py",
    "slaif_agent_site/review_worker/__main__.py",
    "slaif_agent_site/review_worker/accept_job.py",
    "slaif_agent_site/review_worker/discard_job.py",
    "slaif_agent_site/review_worker/config.py",
    "slaif_agent_site/review_worker/freeze_job.py",
    "slaif_agent_site/review_worker/outbox_consumer.py",
    "slaif_agent_site/review_worker/operation_manifest.py",
    "slaif_agent_site/review_worker/snapshot.py",
    "slaif_agent_site/review_worker/worker.py",
    "slaif_agent_site/scheduler/__init__.py",
    "slaif_agent_site/scheduler/__main__.py",
    "slaif_agent_site/worker.py",
}
EXPECTED_PACKAGE_FILES = NEW_PACKAGE_FILES | {
    "slaif_agent_site/__init__.py",
    "slaif_agent_site/agent_state/__init__.py",
    "slaif_agent_site/agent_state/foundation.py",
    "slaif_agent_site/content_model/__init__.py",
    "slaif_agent_site/content_model/models.py",
    "slaif_agent_site/content_model/validators.py",
    "slaif_agent_site/content_model/query_dsl.py",
    "slaif_agent_site/content_model/site_data_models.py",
    "slaif_agent_site/content_model/site_data_validators.py",
    "slaif_agent_site/editor_api/domain_http.py",
    "slaif_agent_site/editor_api/site_data_http.py",
    "slaif_agent_site/content_model/primitives.py",
    "slaif_agent_site/content_model/item_models.py",
    "slaif_agent_site/content_model/view_models.py",
    "slaif_agent_site/content_model/nav_models.py",
    "slaif_agent_site/content_model/page_models.py",
    "slaif_agent_site/content_model/page_style.py",
    "slaif_agent_site/content_model/region_models.py",
    "slaif_agent_site/content_model/composition_models.py",
    "slaif_agent_site/content_model/media_models.py",
    "slaif_agent_site/content_model/theme.py",
    "slaif_agent_site/agent_state/workspace_models.py",
    "slaif_agent_site/agent_state/audit.py",
    "slaif_agent_site/agent_state/promotion.py",
    "slaif_agent_site/agent_state/idempotency.py",
    "slaif_agent_site/agent_state/mutations.py",
    "slaif_agent_site/agent_state/capability.py",
    "slaif_agent_site/agent_state/capability_auth.py",
    "slaif_agent_site/browser_worker/__init__.py",
    "slaif_agent_site/mcp_adapter/mcp_http.py",
    "slaif_agent_site/mcp_adapter/app.py",
    "slaif_agent_site/control_api/workspace_http.py",
    "slaif_agent_site/control_api/capability_http.py",
    "slaif_agent_site/agent_api/models.py",
    "slaif_agent_site/agent_api/agent_http.py",
    "slaif_agent_site/editor_api/media_http.py",
    "slaif_agent_site/editor_api/composition_http.py",
    "slaif_agent_site/editor_api/page_http.py",
    "slaif_agent_site/editor_api/nav_theme_http.py",
    "slaif_agent_site/editor_api/view_http.py",
    "slaif_agent_site/content_model/service.py",
    "slaif_agent_site/content_model/component_catalog.py",
    "slaif_agent_site/db/alembic/versions/017_001_content_model_functions.py",
    "slaif_agent_site/editor_api/content_http.py",
    "slaif_agent_site/db/alembic/versions/010_001_human_session.py",
    "slaif_agent_site/db/alembic/versions/011_001_local_authentication.py",
    "slaif_agent_site/db/alembic/versions/012_001_control_auth_http.py",
    "slaif_agent_site/control_api/auth_http.py",
    "slaif_agent_site/control_api/current_human_http.py",
    "slaif_agent_site/control_api/membership_http.py",
    "slaif_agent_site/control_api/route_policy.py",
    "slaif_agent_site/control_api/site_authority.py",
    "slaif_agent_site/control_api/site_http.py",
    "slaif_agent_site/editor_api/item_http.py",
    "slaif_agent_site/db/alembic/versions/018_001_content_item_functions.py",
    "slaif_agent_site/db/alembic/versions/019_001_collection_view_functions.py",
    "slaif_agent_site/db/alembic/versions/020_001_nav_theme_functions.py",
    "slaif_agent_site/db/alembic/versions/021_001_page_functions.py",
    "slaif_agent_site/db/alembic/versions/022_001_composition_functions.py",
    "slaif_agent_site/db/alembic/versions/023_001_media_functions.py",
    "slaif_agent_site/db/alembic/versions/024_001_workspace_lifecycle.py",
}
EXPECTED_SDIST_FILES = {
    "alembic.ini",
    "LICENSE",
    "NOTICE",
    "PKG-INFO",
    "README.md",
    "pyproject.toml",
    "pyproject.toml.orig",
    "services/backend/src/slaif_agent_site/__init__.py",
    "services/backend/src/slaif_agent_site/agent_state/__init__.py",
    "services/backend/src/slaif_agent_site/agent_state/foundation.py",
    "services/backend/src/slaif_agent_site/content_model/__init__.py",
    "services/backend/src/slaif_agent_site/content_model/primitives.py",
    "services/backend/src/slaif_agent_site/content_model/models.py",
    "services/backend/src/slaif_agent_site/content_model/service.py",
    "services/backend/src/slaif_agent_site/content_model/component_catalog.py",
    "services/backend/src/slaif_agent_site/content_model/design_system.py",
    "services/backend/src/slaif_agent_site/content_model/theme.py",
    "services/backend/src/slaif_agent_site/content_model/validators.py",
    "services/backend/src/slaif_agent_site/content_model/query_dsl.py",
    "services/backend/src/slaif_agent_site/content_model/site_data_models.py",
    "services/backend/src/slaif_agent_site/content_model/site_data_validators.py",
    "services/backend/src/slaif_agent_site/content_model/item_models.py",
    "services/backend/src/slaif_agent_site/editor_api/content_http.py",
    "services/backend/src/slaif_agent_site/editor_api/domain_http.py",
    "services/backend/src/slaif_agent_site/editor_api/site_data_http.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/018_001_content_item_functions.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/019_001_collection_view_functions.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/020_001_nav_theme_functions.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/021_001_page_functions.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/022_001_composition_functions.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/023_001_media_functions.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/024_001_workspace_lifecycle.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/027_001_qualify_content_function_columns.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/028_001_human_editor_workspace_envelope.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/029_001_agent_semantic_read_surface.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/030_001_media_service_surface.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/031_001_media_security_hardening.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/032_001_render_preview_authorization.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/033_001_render_preview_recheck.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/034_001_render_preview_lock_order.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/035_001_browser_run_control_plane.py",
    "services/backend/src/slaif_agent_site/browser_contracts.py",
    "services/backend/src/slaif_agent_site/render_api/projection.py",
    "services/backend/src/slaif_agent_site/agent_state/workspace_models.py",
    "services/backend/src/slaif_agent_site/agent_state/audit.py",
    "services/backend/src/slaif_agent_site/agent_state/promotion.py",
    "services/backend/src/slaif_agent_site/agent_state/idempotency.py",
    "services/backend/src/slaif_agent_site/agent_state/capability.py",
    "services/backend/src/slaif_agent_site/agent_state/capability_auth.py",
    "services/backend/src/slaif_agent_site/browser_worker/__init__.py",
    "services/backend/src/slaif_agent_site/browser_preview_credentials.py",
    "services/backend/src/slaif_agent_site/browser_worker_client.py",
    "services/backend/src/slaif_agent_site/agent_api/browser_http.py",
    "services/backend/src/slaif_agent_site/agent_api/browser_service.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/036_001_render_browser_preview_authority.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/037_001_browser_artifact_worker_binding.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/038_001_human_agent_session_control_plane.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/039_001_complete_session_authority_and_proof.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/040_001_editable_domain_substrate.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/041_001_agent_semantic_audit.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/041_001_collection_query_contract.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/042_001_site_data_substrate.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/044_001_agent_resource_constraints.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/045_001_agent_semantic_audit_delete_quota.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/046_001_complete_agent_content_item_crud.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/047_001_repair_item_semantics_and_translations.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/048_001_agent_relations_and_collection_views.py",
    "services/backend/src/slaif_agent_site/mcp_adapter/mcp_http.py",
    "services/backend/src/slaif_agent_site/mcp_adapter/app.py",
    "services/backend/src/slaif_agent_site/control_api/workspace_http.py",
    "services/backend/src/slaif_agent_site/control_api/capability_http.py",
    "services/backend/src/slaif_agent_site/agent_api/models.py",
    "services/backend/src/slaif_agent_site/agent_api/config.py",
    "services/backend/src/slaif_agent_site/agent_api/agent_http.py",
    "services/backend/src/slaif_agent_site/editor_api/composition_http.py",
    "services/backend/src/slaif_agent_site/editor_api/media_http.py",
    "services/backend/src/slaif_agent_site/content_model/media_models.py",
    "services/backend/src/slaif_agent_site/content_model/composition_models.py",
    "services/backend/src/slaif_agent_site/editor_api/page_http.py",
    "services/backend/src/slaif_agent_site/content_model/page_models.py",
    "services/backend/src/slaif_agent_site/content_model/page_style.py",
    "services/backend/src/slaif_agent_site/content_model/region_models.py",
    "services/backend/src/slaif_agent_site/editor_api/nav_theme_http.py",
    "services/backend/src/slaif_agent_site/content_model/nav_models.py",
    "services/backend/src/slaif_agent_site/editor_api/view_http.py",
    "services/backend/src/slaif_agent_site/content_model/view_models.py",
    "services/backend/src/slaif_agent_site/editor_api/item_http.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/017_001_content_model_functions.py",
    "migrations/alembic/README.md",
    "migrations/alembic/__init__.py",
    "migrations/bootstrap/README.md",
    "services/backend/src/slaif_agent_site/db/alembic/versions/010_001_human_session.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/011_001_local_authentication.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/012_001_control_auth_http.py",
    "services/backend/src/slaif_agent_site/db/alembic/versions/013_001_site_foundation.py",
    "services/backend/src/slaif_agent_site/control_api/auth_http.py",
    "services/backend/src/slaif_agent_site/control_api/current_human_http.py",
    "services/backend/src/slaif_agent_site/control_api/membership_http.py",
    "services/backend/src/slaif_agent_site/control_api/route_policy.py",
    "services/backend/src/slaif_agent_site/control_api/site_authority.py",
    "services/backend/src/slaif_agent_site/control_api/site_http.py",
} | {f"services/backend/src/{path}" for path in NEW_PACKAGE_FILES}


def _load_toml(relative: str) -> dict[str, object]:
    with (REPOSITORY_ROOT / relative).open("rb") as handle:
        return tomllib.load(handle)


def _package_record(lock: dict[str, object], name: str) -> dict[str, object]:
    packages = lock["package"]
    assert isinstance(packages, list)
    matches = [
        package
        for package in packages
        if isinstance(package, dict) and package.get("name") == name
    ]
    assert len(matches) == 1
    return matches[0]


def test_exact_distribution_and_public_imports() -> None:
    assert importlib.metadata.version("agent-cow-postgresql") == FOUNDATION_VERSION
    assert importlib.import_module("agentcow")
    public_module = importlib.import_module("agentcow.postgres")
    assert EXPECTED_PUBLIC_API <= set(public_module.__all__)
    assert set(foundation.QUALIFIED_PUBLIC_API) == EXPECTED_PUBLIC_API
    assert foundation.FOUNDATION_DISTRIBUTION == "agent-cow-postgresql"
    assert foundation.FOUNDATION_VERSION == FOUNDATION_VERSION
    for symbol in EXPECTED_PUBLIC_API:
        assert getattr(foundation, symbol) is getattr(public_module, symbol)


def test_adapter_is_only_a_documented_public_import_boundary() -> None:
    source_path = Path(foundation.__file__)
    source = source_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports = [node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    foundation_imports = [
        node for node in imports if node.module == "agentcow.postgres"
    ]

    assert len(foundation_imports) == 1
    assert {alias.name for alias in foundation_imports[0].names} == EXPECTED_PUBLIC_API
    assert all(not alias.name.startswith("_") for alias in foundation_imports[0].names)
    assert all(node.module in {"__future__", "agentcow.postgres"} for node in imports)
    assert not re.search(
        r"\b(?:SELECT|INSERT|UPDATE|DELETE|CREATE|ALTER|DROP)\b", source
    )
    assert "_base" not in source
    assert "_changes" not in source
    assert "native" not in source


def test_python_and_package_metadata_ranges_are_coherent() -> None:
    project = _load_toml("pyproject.toml")["project"]
    assert isinstance(project, dict)
    assert project["name"] == "slaif-agent-site"
    assert project["version"] == "0.0.0"
    assert project["requires-python"] == ">=3.12,<3.15"
    assert project["license"] == "Apache-2.0"
    assert project["readme"] == "README.md"
    assert project["dependencies"] == [
        "agent-cow-postgresql==0.2.1",
        "alembic==1.19.1",
        "argon2-cffi==25.1.0",
        "asyncpg==0.32.0",
        "fastapi==0.141.1",
        "pydantic==2.13.4",
        "pydantic-settings==2.15.0",
        "sqlalchemy==2.0.52",
        "uvicorn==0.52.3",
    ]

    build_system = _load_toml("pyproject.toml")["build-system"]
    assert isinstance(build_system, dict)
    assert build_system == {
        "requires": ["uv_build==0.12.5"],
        "build-backend": "uv_build",
    }

    foundation_metadata = importlib.metadata.metadata("agent-cow-postgresql")
    assert foundation_metadata["License-Expression"] == "MIT"
    foundation_python = SpecifierSet(foundation_metadata["Requires-Python"])
    product_python = SpecifierSet(str(project["requires-python"]))
    for version in (Version("3.12"), Version("3.13"), Version("3.14")):
        assert version in product_python
        assert version in foundation_python

    product_metadata = importlib.metadata.metadata("slaif-agent-site")
    assert product_metadata["Version"] == "0.0.0"
    assert SpecifierSet(product_metadata["Requires-Python"]) == product_python
    assert product_metadata["License-Expression"] == "Apache-2.0"
    assert product_metadata["Description-Content-Type"] == "text/markdown"


def test_lock_uses_exact_verified_registry_artifacts() -> None:
    lock = _load_toml("uv.lock")
    package = _package_record(lock, "agent-cow-postgresql")

    assert package["version"] == FOUNDATION_VERSION
    assert package["source"] == {"registry": "https://pypi.org/simple"}
    sdist = package["sdist"]
    wheels = package["wheels"]
    assert isinstance(sdist, dict)
    assert isinstance(wheels, list)
    assert sdist["hash"] == f"sha256:{FOUNDATION_SDIST_SHA256}"
    wheel_hashes = {
        wheel["hash"] for wheel in wheels if isinstance(wheel, dict) and "hash" in wheel
    }
    assert f"sha256:{FOUNDATION_WHEEL_SHA256}" in wheel_hashes

    serialized = repr(package).lower()
    assert "git+" not in serialized
    assert "editable" not in serialized
    assert "'git'" not in serialized
    assert "'path'" not in serialized
    assert "'url':" not in repr(package["source"]).lower()


def test_migration_dependencies_are_exact_registry_artifacts() -> None:
    lock = _load_toml("uv.lock")
    expectations = {
        "alembic": (
            ALEMBIC_VERSION,
            ALEMBIC_SDIST_SHA256,
            ALEMBIC_WHEEL_SHA256,
        ),
        "sqlalchemy": (
            SQLALCHEMY_VERSION,
            SQLALCHEMY_SDIST_SHA256,
            SQLALCHEMY_PY3_WHEEL_SHA256,
        ),
    }
    for name, (version, sdist_hash, wheel_hash) in expectations.items():
        package = _package_record(lock, name)
        assert package["version"] == version
        assert package["source"] == {"registry": "https://pypi.org/simple"}
        assert package["sdist"]["hash"] == f"sha256:{sdist_hash}"  # type: ignore[index]
        wheels = package["wheels"]
        assert isinstance(wheels, list)
        assert f"sha256:{wheel_hash}" in {
            wheel["hash"] for wheel in wheels if isinstance(wheel, dict)
        }
        serialized = repr(package).casefold()
        assert not any(
            marker in serialized for marker in ("git+", "editable", "'path'")
        )

    licenses = {
        "alembic": ("MIT", None),
        "SQLAlchemy": (None, "MIT"),
        "greenlet": ("MIT AND PSF-2.0", None),
        "Mako": ("MIT", None),
        "MarkupSafe": ("BSD-3-Clause", None),
    }
    for name, (expression, legacy) in licenses.items():
        metadata = importlib.metadata.metadata(name)
        assert metadata.get("License-Expression") == expression
        assert metadata.get("License") == legacy


def test_built_distributions_have_bounded_contents_and_metadata(
    tmp_path: Path,
) -> None:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "build",
            "--no-isolation",
            "--outdir",
            str(tmp_path),
        ],
        cwd=REPOSITORY_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    wheel = next(tmp_path.glob("slaif_agent_site-0.0.0-*.whl"))
    sdist = tmp_path / "slaif_agent_site-0.0.0.tar.gz"
    assert sdist.is_file()

    with zipfile.ZipFile(wheel) as archive:
        wheel_names = set(archive.namelist())
        package_files = {
            name
            for name in wheel_names
            if name.startswith("slaif_agent_site/") and not name.endswith("/")
        }
        assert package_files == EXPECTED_PACKAGE_FILES
        metadata_name = next(
            name for name in wheel_names if name.endswith(".dist-info/METADATA")
        )
        metadata_bytes = archive.read(metadata_name)

    with tarfile.open(sdist, mode="r:gz") as archive:
        sdist_names = {member.name for member in archive.getmembers()}
        sdist_files = {
            member.name.split("/", maxsplit=1)[1]
            for member in archive.getmembers()
            if member.isfile()
        }
        assert sdist_files == EXPECTED_SDIST_FILES

    all_names = wheel_names | sdist_names
    forbidden_parts = (
        "/.env",
        "/.git/",
        "/__pycache__/",
        "/oap/",
        "/tests/",
        ".coverage",
        ".pem",
        ".pyc",
    )
    assert not any(part in name for name in all_names for part in forbidden_parts)
    assert not any("secret" in name.lower() for name in all_names)
    assert all(
        name.startswith("slaif_agent_site-0.0.0.dist-info/")
        for name in wheel_names
        if not name.startswith("slaif_agent_site/")
    )

    metadata = email.parser.BytesParser().parsebytes(metadata_bytes)
    assert metadata["Name"] == "slaif-agent-site"
    assert metadata["Version"] == "0.0.0"
    assert metadata["License-Expression"] == "Apache-2.0"
    assert SpecifierSet(metadata["Requires-Python"]) == SpecifierSet(">=3.12,<3.15")
    assert metadata.get_all("Requires-Dist") == [
        "agent-cow-postgresql==0.2.1",
        "alembic==1.19.1",
        "argon2-cffi==25.1.0",
        "asyncpg==0.32.0",
        "fastapi==0.141.1",
        "pydantic==2.13.4",
        "pydantic-settings==2.15.0",
        "sqlalchemy==2.0.52",
        "uvicorn==0.52.3",
    ]


def test_locked_foundation_artifact_hash_constants_are_sha256() -> None:
    for digest in (FOUNDATION_WHEEL_SHA256, FOUNDATION_SDIST_SHA256):
        assert len(digest) == hashlib.sha256().digest_size * 2
        assert re.fullmatch(r"[0-9a-f]{64}", digest)


def test_alembic_graph_and_offline_sql_need_no_locator_or_network() -> None:
    assert migration_heads() == ("087_001",)
    assert migration_history() == (
        "087_001",
        "086_001",
        "085_001",
        "084_001",
        "083_001",
        "082_001",
        "081_001",
        "080_001",
        "079_001",
        "078_001",
        "077_001",
        "076_001",
        "075_001",
        "074_001",
        "073_001",
        "072_001",
        "071_001",
        "070_001",
        "069_001",
        "068_001",
        "067_001",
        "066_001",
        "065_001",
        "064_001",
        "063_001",
        "062_001",
        "061_001",
        "060_001",
        "059_001",
        "058_001",
        "057_001",
        "056_001",
        "055_001",
        "054_001",
        "053_001",
        "052_001",
        "051_001",
        "050_001",
        "049_001",
        "048_001",
        "047_001",
        "046_001",
        "045_001",
        "044_001",
        "043_001",
        "042_001",
        "041_001",
        "040_001",
        "039_001",
        "038_001",
        "037_001",
        "036_001",
        "035_001",
        "034_001",
        "033_001",
        "032_001",
        "031_001",
        "030_001",
        "029_001",
        "028_001",
        "027_001",
        "026_001",
        "025_001",
        "024_001",
        "023_001",
        "022_001",
        "021_001",
        "020_001",
        "019_001",
        "018_001",
        "017_001",
        "016_001",
        "015_001",
        "014_001",
        "013_001",
        "012_001",
        "011_001",
        "010_001",
        "009_001",
        "008_001",
        "007_001",
        "006_001",
    )
    config = (REPOSITORY_ROOT / "alembic.ini").read_text(encoding="utf-8")
    assert "sqlalchemy.url" not in config
    assert "://" not in config
    assert "password" not in config.casefold()

    environment = {
        "PGHOST": "unreachable.invalid",
        "PGPORT": "1",
        "PGDATABASE": "must_not_connect",
    }
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            "alembic.ini",
            "upgrade",
            "head",
            "--sql",
        ],
        cwd=REPOSITORY_ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert "006_001" in completed.stdout
    assert "007_001" in completed.stdout
    assert "008_001" in completed.stdout
    assert "010_001" in completed.stdout
    assert 'CREATE SCHEMA IF NOT EXISTS "control"' in completed.stdout
    assert 'CREATE FUNCTION "control"."slaif_control_readiness"()' in completed.stdout
    assert 'CREATE TABLE "control"."user_account"' in completed.stdout
    assert 'CREATE TABLE "control"."platform_administrator"' in completed.stdout


def test_pre_070_migration_history_is_byte_immutable() -> None:
    base_hashes = (
        (
            "006_001_postgres_bootstrap.py",
            "88d2b71a4f8748dc83d371c9aa9d5d4ebc34f27c9431482cc5adb2a2eafb6a82",
        ),
        (
            "007_001_control_readiness.py",
            "ea6ce130fab1ae6981ccc38c4fb6f9c269bdcab96a2877d772e5386f0a2c67e0",
        ),
        (
            "008_001_installation_state.py",
            "68ca17407ab53a6508a55d0c2aff9d710bd2413efd893a059c6eb8521e86ba14",
        ),
        (
            "009_001_local_identity.py",
            "9df5ef7151d63f70f6321a7ee18ea0eac96771a03903e9a694683b1078ebc57e",
        ),
        (
            "010_001_human_session.py",
            "4f48ee3f0923fc1cfe38430375c89937883ebfe37199ca7b5371903a1555026f",
        ),
        (
            "011_001_local_authentication.py",
            "54abe6b20506f0ee394ac36b7c985f1ca1b67320c80ab85d9f4767a17d9a6c9c",
        ),
        (
            "012_001_control_auth_http.py",
            "76b4c3279c8c523400222684f376673cd57998eee0d85444cd472245548e523e",
        ),
        (
            "013_001_site_foundation.py",
            "08a690bb22e339b414e14b5c87d5f5d0972932ee1ddf4f694ced21b1cac03e82",
        ),
        (
            "014_001_human_rbac.py",
            "1eba3c39054580f89b41a3f21e1bfab3f3c0d278384c2de8bb70770667199f4b",
        ),
        (
            "015_001_admin_read_model.py",
            "6e941f643bf90d1bdb9259cc65b47824159cb6b5189aa3b8fb42aa3870686997",
        ),
        (
            "016_001_content_model_tables.py",
            "09005811b885f0b41626acb5b3f9c2e8e815338cf5174ac30e6754db7eea9bb5",
        ),
        (
            "017_001_content_model_functions.py",
            "5a91db98d3309fea3fd7d2ead03fa43ae402645e204672fde78bea10b18608c9",
        ),
        (
            "018_001_content_item_functions.py",
            "c5b2be8b90fe6b8bd8acaf7b86d26e5b26607deedd5a51427c129393654db731",
        ),
        (
            "019_001_collection_view_functions.py",
            "2e0aeefdbc770a873bf927d659bf75dc8ca54dfa7b3e39e15f7b3ec5c507fc7a",
        ),
        (
            "020_001_nav_theme_functions.py",
            "f4f27281b88d94ad56efdae0eb91e94192a5b54b60c9ddf61061032688dcc731",
        ),
        (
            "021_001_page_functions.py",
            "5d9ad307aacc234c3e782eedb80be77d01df516baf0c841790446f68d31d7aba",
        ),
        (
            "022_001_composition_functions.py",
            "e84cb4f3e3653f1971cd7c08ded35b20000cff6b385867224502974cbf3b8f2b",
        ),
        (
            "023_001_media_functions.py",
            "353deb00671debb5caee92bf79d0a7803534df4ea9497cb0d3827fff2da8f68b",
        ),
        (
            "024_001_workspace_lifecycle.py",
            "dda56c023f76e9614a14188f26d1d0e5d98ec1c3d81cc17c1228a090a9372623",
        ),
        (
            "025_001_agent_mutation_surface.py",
            "c1cade20c6d96450c85881e0ab3e1ea7624a28723db23330f1c4b55ef629e55a",
        ),
        (
            "026_001_agent_site_binding.py",
            "0d5bc7d5b1a9064ae4bee831c6173774a27d6502e7f21a4f44ab452f1cee766a",
        ),
        (
            "027_001_qualify_content_function_columns.py",
            "1a966cd729741701a84e203019acddb1dbdf1ec102352311bfde48436d83be40",
        ),
        (
            "028_001_human_editor_workspace_envelope.py",
            "9a3083fe2bcba7e871c4fddbb560f154181ba0968884f2c11205246d9d870eb3",
        ),
        (
            "029_001_agent_semantic_read_surface.py",
            "42d041e36224fa1410dfec5409ca0c6697c7d9612bf3e6fb8284f6664f9803af",
        ),
    )
    directory = (
        REPOSITORY_ROOT / "services/backend/src/slaif_agent_site/db/alembic/versions"
    )
    for name, expected in base_hashes:
        actual = hashlib.sha256((directory / name).read_bytes()).hexdigest()
        assert actual == expected, name


def test_database_source_uses_public_foundation_boundary_and_no_domain_ddl() -> None:
    package = REPOSITORY_ROOT / "services/backend/src/slaif_agent_site"
    database_source = "\n".join(
        path.read_text(encoding="utf-8")
        for root in (package / "bootstrap", package / "db")
        for path in sorted(root.rglob("*.py"))
    )
    assert "from agentcow" not in database_source
    assert "import agentcow" not in database_source
    assert "allow_unsafe_canonical_writes=False" in database_source
    assert "allow_deferred_fks=True" in database_source
    assert "Schema 'content' has no COW-enabled tables" not in database_source
    assert "EMPTY_SAFE" in database_source
    assert "HARDENED" in database_source
    assert not any(
        marker in database_source.casefold()
        for marker in ("psycopg", "boto3", "supabase", "cloud sql")
    )

    revision = (
        package / "db/alembic/versions/006_001_postgres_bootstrap.py"
    ).read_text(encoding="utf-8")
    assert revision.count("CREATE TABLE") == 1
    assert '"control"."bootstrap_readiness"' in revision
    assert '"readiness_state" text' in revision
    assert "'PENDING'" in revision
    assert "'EMPTY_SAFE'" in revision
    assert "'HARDENED'" in revision
    forbidden_tables = (
        "workspace",
        "capability",
        "content_item",
        "page_composition",
        "audit_event",
        "media_asset",
        "site_membership",
        "user_account",
        "user_session",
    )
    assert not any(f'CREATE TABLE "{name}"' in revision for name in forbidden_tables)

    control_revision = (
        package / "db/alembic/versions/007_001_control_readiness.py"
    ).read_text(encoding="utf-8")
    assert "CREATE TABLE" not in control_revision
    assert control_revision.count("CREATE FUNCTION") == 1
    assert "SECURITY DEFINER" in control_revision
    assert "SET search_path = pg_catalog" in control_revision
    assert "REVOKE ALL ON FUNCTION" in control_revision
    assert 'TO "slaif_control"' in control_revision

    installation_revision = (
        package / "db/alembic/versions/008_001_installation_state.py"
    ).read_text(encoding="utf-8")
    assert installation_revision.count("CREATE TABLE") == 1
    assert '"control"."installation_state"' in installation_revision
    assert "CREATE FUNCTION" not in installation_revision
    assert not any(
        f'CREATE TABLE "{name}"' in installation_revision for name in forbidden_tables
    )

    identity_revision = (
        package / "db/alembic/versions/009_001_local_identity.py"
    ).read_text(encoding="utf-8")
    assert identity_revision.count("CREATE TABLE") == 2
    assert identity_revision.count("CREATE FUNCTION") == 2
    assert '"control"."user_account"' in identity_revision
    assert '"control"."platform_administrator"' in identity_revision
    assert "SECURITY DEFINER" in identity_revision
    assert "SET search_path = pg_catalog" in identity_revision
    assert 'TO "slaif_control"' in identity_revision
    assert "p_expected_generation IS NULL" in identity_revision
    assert "p_presented_digest IS NULL" in identity_revision
    assert (
        "pg_catalog.octet_length(p_presented_digest)\n"
        "                    IS DISTINCT FROM 32"
    ) in identity_revision
    assert (
        "installation.setup_token_generation\n"
        "                    IS DISTINCT FROM p_expected_generation"
    ) in identity_revision
    assert (
        "installation.setup_token_digest\n"
        "                    IS DISTINCT FROM p_presented_digest"
    ) in identity_revision
    assert "setup_token_generation <> p_expected_generation" not in identity_revision
    assert "setup_token_digest <> p_presented_digest" not in identity_revision

    session_revision = (
        package / "db/alembic/versions/010_001_human_session.py"
    ).read_text(encoding="utf-8")
    assert session_revision.count("CREATE TABLE") == 1
    assert session_revision.count("CREATE FUNCTION") == 5
    assert '"control"."slaif_inspect_human_session"' in session_revision
    assert '"control"."slaif_finalize_human_session"' in session_revision
    assert '"control"."slaif_finalize_state_changing_human_session"' in session_revision
    assert '"control"."slaif_revoke_human_session"' in session_revision
    assert '"control"."user_session"' in session_revision
    assert '"secret_digest" bytea NOT NULL' in session_revision
    assert '"csrf_secret_digest" bytea NOT NULL' in session_revision
    assert 'octet_length("secret_digest") = 32' in session_revision
    assert 'octet_length("csrf_secret_digest") = 32' in session_revision
    assert "SECURITY DEFINER" in session_revision
    assert "SET search_path = pg_catalog" in session_revision
    assert (
        'REVOKE ALL ON TABLE "control"."user_session" FROM PUBLIC' in session_revision
    )
    assert session_revision.count("GRANT EXECUTE ON FUNCTION") == 1
    assert session_revision.count('TO "slaif_control"') == 1
    downgrade = session_revision.split("def downgrade()", maxsplit=1)[1]
    for function_name in (
        '"control"."slaif_inspect_human_session"',
        '"control"."slaif_finalize_human_session"',
        '"control"."slaif_finalize_state_changing_human_session"',
        '"control"."slaif_create_human_session"',
        '"control"."slaif_revoke_human_session"',
    ):
        assert f"DROP FUNCTION {function_name}" in downgrade
    assert session_revision.count('UPDATE "control"."user_session" AS "session"') == 3
    assert 'WHERE "id" = "candidate"."id"' not in session_revision
    assert 'AND "revoked_at" IS NULL' not in session_revision
    assert 'AND "absolute_expires_at" > "now_at"' not in session_revision

    authentication_revision = (
        package / "db/alembic/versions/011_001_local_authentication.py"
    ).read_text(encoding="utf-8")
    assert authentication_revision.count("CREATE FUNCTION") == 2
    assert authentication_revision.count("GRANT EXECUTE ON FUNCTION") == 1
    assert '"control"."user_account"' in authentication_revision
    assert "SECURITY DEFINER" in authentication_revision
    assert "SET search_path = pg_catalog" in authentication_revision
    assert "p_expected_password_hash" in authentication_revision
    assert "p_new_password_hash" in authentication_revision
    assert "REVOKE ALL ON FUNCTION" in authentication_revision
