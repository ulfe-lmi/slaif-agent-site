"""Immutable auditable policy declarations for Control and Editor HTTP routes."""

# ruff: noqa: E501 -- route templates remain directly auditable

from __future__ import annotations

import inspect
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final

from fastapi.routing import APIRoute

from slaif_agent_site.authority import ProcessKind
from slaif_agent_site.content_model.design_system import (
    component_property_scope_metadata,
)
from slaif_agent_site.content_model.theme import THEME_TOKEN_KEYS
from slaif_agent_site.human_authorization.catalog import (
    L1_SCOPES,
    L2_SCOPES,
    L3_SCOPES,
    L4_SCOPES,
    PERMISSION_BY_KEY,
    READ_SCOPES,
)

_AGENT_DELEGATABLE_SCOPES = frozenset(
    READ_SCOPES | L1_SCOPES | L2_SCOPES | L3_SCOPES | L4_SCOPES
)
_CONDITIONAL_SCOPE_EXTENSION = "x-slaif-conditional-scopes"
_COMPONENT_PROPERTY_SCOPE_EXTENSION = "x-slaif-component-property-scopes"
_COMPONENT_AUTHORITY_EXTENSION = "x-slaif-component-authority"
_PAGE_STYLE_AUTHORITY_EXTENSION = "x-slaif-page-style-authority"


class RouteMutationClass(StrEnum):
    READ = "READ"
    MUTATION = "MUTATION"


class RouteAuthorityKind(StrEnum):
    SYSTEM_EXEMPTION = "SYSTEM_EXEMPTION"
    PUBLIC = "PUBLIC"
    AUTHENTICATED_SESSION = "AUTHENTICATED_SESSION"
    PLATFORM_ADMINISTRATOR = "PLATFORM_ADMINISTRATOR"
    SITE_PERMISSION = "SITE_PERMISSION"
    AGENT_CAPABILITY = "AGENT_CAPABILITY"


class RoutePolicyKind(StrEnum):
    SYSTEM_HEALTH = "SYSTEM_HEALTH"
    PUBLIC_SETUP_STATUS = "PUBLIC_SETUP_STATUS"
    ONE_TIME_SETUP = "ONE_TIME_SETUP"
    PUBLIC_LOGIN = "PUBLIC_LOGIN"
    AUTHENTICATED_SESSION_READ = "AUTHENTICATED_SESSION_READ"
    BOUND_SESSION_CSRF = "BOUND_SESSION_CSRF"
    PLATFORM_ADMINISTRATOR = "PLATFORM_ADMINISTRATOR"
    AUTHENTICATED_CATALOG_READ = "AUTHENTICATED_CATALOG_READ"
    CURRENT_HUMAN_READ = "CURRENT_HUMAN_READ"
    SITE_PERMISSION = "SITE_PERMISSION"
    AGENT_CAPABILITY = "AGENT_CAPABILITY"


@dataclass(frozen=True, slots=True)
class RouteConditionalScope:
    """Additional capability scopes required when request fields are supplied."""

    when_fields: tuple[str, ...]
    required_scopes: tuple[str, ...]
    component_types: tuple[str, ...] = ()
    condition: str = "present"

    def __post_init__(self) -> None:
        if not self.when_fields or not self.required_scopes:
            raise ValueError("conditional scope declaration cannot be empty")
        if any(
            field != field.strip()
            or not field
            or any(not part.isidentifier() for part in field.split("."))
            for field in self.when_fields
        ):
            raise ValueError("conditional scope field is not normalized")
        if len(set(self.when_fields)) != len(self.when_fields):
            raise ValueError("conditional scope repeats a request field")
        if len(set(self.required_scopes)) != len(self.required_scopes):
            raise ValueError("conditional scope repeats a scope")
        if any(
            scope != scope.strip() or scope not in _AGENT_DELEGATABLE_SCOPES
            for scope in self.required_scopes
        ):
            raise ValueError("conditional scope names an invalid Agent scope")
        if any(
            component_type != component_type.strip() or not component_type
            for component_type in self.component_types
        ):
            raise ValueError("conditional scope component type is not normalized")
        if len(set(self.component_types)) != len(self.component_types):
            raise ValueError("conditional scope repeats a component type")
        if self.condition not in {"present", "changed"}:
            raise ValueError("conditional scope condition is not explicit")


@dataclass(frozen=True, slots=True)
class RoutePolicy:
    process: ProcessKind
    method: str
    path_template: str
    mutation_class: RouteMutationClass
    session_required: bool
    csrf_required: bool
    authority_kind: RouteAuthorityKind
    policy_kind: RoutePolicyKind
    required_permissions: tuple[str, ...] = ()
    required_scopes: tuple[str, ...] = ()
    conditional_scopes: tuple[RouteConditionalScope, ...] = ()
    page_style_authority: bool = False

    def __post_init__(self) -> None:
        if self.process not in {
            ProcessKind.CONTROL_API,
            ProcessKind.EDITOR_API,
            ProcessKind.AGENT_API,
        }:
            raise ValueError("route policy process is not registered")
        if self.method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
            raise ValueError("route policy method is not explicit")
        if not self.path_template.startswith("/") or "//" in self.path_template:
            raise ValueError("route policy path is not normalized")
        if self.csrf_required and (
            not self.session_required
            or self.mutation_class is not RouteMutationClass.MUTATION
        ):
            raise ValueError("CSRF policy requires a bound session mutation")
        if self.required_permissions and (
            self.authority_kind is not RouteAuthorityKind.SITE_PERMISSION
            or not self.session_required
        ):
            raise ValueError("permission policy requires site session authority")
        if len(set(self.required_permissions)) != len(self.required_permissions):
            raise ValueError("route policy repeats a permission")
        if len(set(self.required_scopes)) != len(self.required_scopes):
            raise ValueError("route policy repeats a scope")
        page_style_key = (
            ProcessKind.AGENT_API,
            "PATCH",
            "/api/agent/v1/pages/{page_id}/style",
        )
        if self.page_style_authority and (
            self.key != page_style_key
            or self.required_scopes != ("page:read",)
            or self.conditional_scopes
        ):
            raise ValueError("page-style authority policy shape is invalid")
        if self.key == page_style_key and not self.page_style_authority:
            raise ValueError("page-style authority metadata is required")
        if len(self.conditional_scopes) != len(
            {
                (
                    condition.when_fields,
                    condition.required_scopes,
                    condition.component_types,
                )
                for condition in self.conditional_scopes
            }
        ):
            raise ValueError("route policy repeats a conditional scope")
        if self.conditional_scopes and (
            self.authority_kind is not RouteAuthorityKind.AGENT_CAPABILITY
            or self.mutation_class is not RouteMutationClass.MUTATION
        ):
            raise ValueError("conditional scope requires an Agent mutation")
        for index, condition in enumerate(self.conditional_scopes):
            condition_types = set(condition.component_types)
            for other in self.conditional_scopes[index + 1 :]:
                if set(condition.when_fields).isdisjoint(other.when_fields):
                    continue
                other_types = set(other.component_types)
                if (
                    not condition_types
                    or not other_types
                    or condition_types & other_types
                ):
                    raise ValueError("conditional scopes overlap request fields")
        all_scopes = set(self.required_scopes) | {
            scope
            for condition in self.conditional_scopes
            for scope in condition.required_scopes
        }
        if self.authority_kind is RouteAuthorityKind.AGENT_CAPABILITY:
            if not all_scopes <= _AGENT_DELEGATABLE_SCOPES:
                raise ValueError("route policy names an invalid Agent scope")
        elif all_scopes:
            raise ValueError("non-Agent route policy names capability scopes")
        if not set(self.required_permissions) <= set(PERMISSION_BY_KEY):
            raise ValueError("route policy names an unknown permission")
        if any(
            not PERMISSION_BY_KEY[permission].site_assignable
            for permission in self.required_permissions
        ):
            raise ValueError("route policy names non-site authority")
        if (self.authority_kind is RouteAuthorityKind.SITE_PERMISSION) is not bool(
            self.required_permissions
        ):
            raise ValueError("site authority requires explicit permissions")
        expected_authority = {
            RoutePolicyKind.SYSTEM_HEALTH: RouteAuthorityKind.SYSTEM_EXEMPTION,
            RoutePolicyKind.PUBLIC_SETUP_STATUS: RouteAuthorityKind.PUBLIC,
            RoutePolicyKind.ONE_TIME_SETUP: RouteAuthorityKind.PUBLIC,
            RoutePolicyKind.PUBLIC_LOGIN: RouteAuthorityKind.PUBLIC,
            RoutePolicyKind.AUTHENTICATED_SESSION_READ: (
                RouteAuthorityKind.AUTHENTICATED_SESSION
            ),
            RoutePolicyKind.BOUND_SESSION_CSRF: (
                RouteAuthorityKind.AUTHENTICATED_SESSION
            ),
            RoutePolicyKind.PLATFORM_ADMINISTRATOR: (
                RouteAuthorityKind.PLATFORM_ADMINISTRATOR
            ),
            RoutePolicyKind.AUTHENTICATED_CATALOG_READ: (
                RouteAuthorityKind.AUTHENTICATED_SESSION
            ),
            RoutePolicyKind.CURRENT_HUMAN_READ: (
                RouteAuthorityKind.AUTHENTICATED_SESSION
            ),
            RoutePolicyKind.SITE_PERMISSION: RouteAuthorityKind.SITE_PERMISSION,
            RoutePolicyKind.AGENT_CAPABILITY: RouteAuthorityKind.AGENT_CAPABILITY,
        }[self.policy_kind]
        if self.authority_kind is not expected_authority:
            raise ValueError("route policy kind and authority mismatch")
        expected_session = self.authority_kind not in {
            RouteAuthorityKind.SYSTEM_EXEMPTION,
            RouteAuthorityKind.PUBLIC,
            RouteAuthorityKind.AGENT_CAPABILITY,
        }
        if self.session_required is not expected_session:
            raise ValueError("route policy session shape mismatch")
        expected_csrf = self.policy_kind is RoutePolicyKind.BOUND_SESSION_CSRF or (
            self.authority_kind
            in {
                RouteAuthorityKind.PLATFORM_ADMINISTRATOR,
                RouteAuthorityKind.SITE_PERMISSION,
            }
            and self.mutation_class is RouteMutationClass.MUTATION
        )
        if self.csrf_required is not expected_csrf:
            raise ValueError("route policy CSRF shape mismatch")

    @property
    def key(self) -> tuple[ProcessKind, str, str]:
        return self.process, self.method, self.path_template


def _policy(
    process: ProcessKind,
    method: str,
    path: str,
    mutation: RouteMutationClass,
    session: bool,
    csrf: bool,
    authority: RouteAuthorityKind,
    kind: RoutePolicyKind,
    *permissions: str,
) -> RoutePolicy:
    return RoutePolicy(
        process=process,
        method=method,
        path_template=path,
        mutation_class=mutation,
        session_required=session,
        csrf_required=csrf,
        authority_kind=authority,
        policy_kind=kind,
        required_permissions=tuple(permissions),
    )


def _agent_policy(
    method: str,
    path: str,
    mutation: RouteMutationClass,
    *scopes: str,
    conditional_scopes: tuple[RouteConditionalScope, ...] = (),
    page_style_authority: bool = False,
) -> RoutePolicy:
    return RoutePolicy(
        process=_AGENT,
        method=method,
        path_template=path,
        mutation_class=mutation,
        session_required=False,
        csrf_required=False,
        authority_kind=RouteAuthorityKind.AGENT_CAPABILITY,
        policy_kind=RoutePolicyKind.AGENT_CAPABILITY,
        required_scopes=tuple(scopes),
        conditional_scopes=conditional_scopes,
        page_style_authority=page_style_authority,
    )


def _component_conditional_scopes() -> tuple[RouteConditionalScope, ...]:
    return tuple(
        RouteConditionalScope(
            when_fields=(f"props.{item['property']}",),
            required_scopes=tuple(item["scalar_required_scopes"]),
            component_types=(item["component_type"],),
            condition="changed",
        )
        for item in component_property_scope_metadata()
        if item["supported"]
    )


_R = RouteMutationClass.READ
_M = RouteMutationClass.MUTATION
_CONTROL = ProcessKind.CONTROL_API
_EDITOR = ProcessKind.EDITOR_API
_AGENT = ProcessKind.AGENT_API
_HEALTH = RouteAuthorityKind.SYSTEM_EXEMPTION
_PUBLIC = RouteAuthorityKind.PUBLIC
_SESSION = RouteAuthorityKind.AUTHENTICATED_SESSION
_ADMIN = RouteAuthorityKind.PLATFORM_ADMINISTRATOR
_SITE = RouteAuthorityKind.SITE_PERMISSION

ROUTE_POLICIES: Final[tuple[RoutePolicy, ...]] = (
    *(
        _policy(
            process,
            "GET",
            path,
            _R,
            False,
            False,
            _HEALTH,
            RoutePolicyKind.SYSTEM_HEALTH,
        )
        for process in (_CONTROL, _EDITOR, _AGENT)
        for path in ("/health/live", "/health/ready")
    ),
    _policy(
        _CONTROL,
        "GET",
        "/api/control/v1/setup/status",
        _R,
        False,
        False,
        _PUBLIC,
        RoutePolicyKind.PUBLIC_SETUP_STATUS,
    ),
    _policy(
        _CONTROL,
        "POST",
        "/api/control/v1/setup",
        _M,
        False,
        False,
        _PUBLIC,
        RoutePolicyKind.ONE_TIME_SETUP,
    ),
    _policy(
        _CONTROL,
        "POST",
        "/api/control/v1/login",
        _M,
        False,
        False,
        _PUBLIC,
        RoutePolicyKind.PUBLIC_LOGIN,
    ),
    _policy(
        _CONTROL,
        "GET",
        "/api/control/v1/session",
        _R,
        True,
        False,
        _SESSION,
        RoutePolicyKind.AUTHENTICATED_SESSION_READ,
    ),
    _policy(
        _CONTROL,
        "POST",
        "/api/control/v1/logout",
        _M,
        True,
        True,
        _SESSION,
        RoutePolicyKind.BOUND_SESSION_CSRF,
    ),
    *(
        _policy(
            _CONTROL,
            method,
            path,
            mutation,
            True,
            mutation is _M,
            _ADMIN,
            RoutePolicyKind.PLATFORM_ADMINISTRATOR,
        )
        for method, path, mutation in (
            ("GET", "/api/control/v1/sites", _R),
            ("POST", "/api/control/v1/sites", _M),
            ("POST", "/api/control/v1/sites/{site_id}/archive", _M),
        )
    ),
    *(
        _policy(
            _CONTROL,
            method,
            path,
            mutation,
            True,
            mutation is _M,
            _SITE,
            RoutePolicyKind.SITE_PERMISSION,
            permission,
        )
        for method, path, mutation, permission in (
            (
                "POST",
                "/api/control/v1/sites/{site_id}/workspaces/",
                _M,
                "workspace:create",
            ),
            (
                "GET",
                "/api/control/v1/sites/{site_id}/workspaces/",
                _R,
                "workspace:read-all",
            ),
            (
                "GET",
                "/api/control/v1/sites/{site_id}/workspaces/{workspace_id}",
                _R,
                "workspace:read-all",
            ),
            (
                "GET",
                "/api/control/v1/sites/{site_id}/workspaces/{workspace_id}/review/",
                _R,
                "workspace:read-all",
            ),
            (
                "GET",
                "/api/control/v1/sites/{site_id}/workspaces/{workspace_id}/review/heading-effects/",
                _R,
                "workspace:read-all",
            ),
            (
                "GET",
                "/api/control/v1/sites/{site_id}/workspaces/{workspace_id}/review/collection-projection-inputs/",
                _R,
                "workspace:read-all",
            ),
            (
                "GET",
                "/api/control/v1/sites/{site_id}/workspaces/{workspace_id}/review/field-definition-patch-effects/",
                _R,
                "workspace:read-all",
            ),
            (
                "POST",
                "/api/control/v1/sites/{site_id}/workspaces/{workspace_id}/freeze/",
                _M,
                "workspace:freeze",
            ),
            (
                "POST",
                "/api/control/v1/sites/{site_id}/workspaces/{workspace_id}/re-review/",
                _M,
                "workspace:freeze",
            ),
            (
                "POST",
                "/api/control/v1/sites/{site_id}/workspaces/{workspace_id}/capabilities/",
                _M,
                "capability:create",
            ),
            (
                "GET",
                "/api/control/v1/sites/{site_id}/workspaces/{workspace_id}/capabilities/",
                _R,
                "workspace:read-all",
            ),
            (
                "POST",
                "/api/control/v1/sites/{site_id}/workspaces/{workspace_id}/capabilities/{capability_id}/revoke",
                _M,
                "capability:revoke",
            ),
        )
    ),
    # Real human accept: one policy line encoding the dual-permission
    # requirement (workspace:accept AND site:publish), 083/1.
    _policy(
        _CONTROL,
        "POST",
        "/api/control/v1/sites/{site_id}/workspaces/{workspace_id}/accept/",
        _M,
        True,
        True,
        _SITE,
        RoutePolicyKind.SITE_PERMISSION,
        "workspace:accept",
        "site:publish",
    ),
    # Real human discard: one policy line for the workspace:discard
    # gate (L4 high-delete action; recent auth enforced in the handler),
    # 083/2.
    _policy(
        _CONTROL,
        "POST",
        "/api/control/v1/sites/{site_id}/workspaces/{workspace_id}/discard/",
        _M,
        True,
        True,
        _SITE,
        RoutePolicyKind.SITE_PERMISSION,
        "workspace:discard",
    ),
    *(
        _policy(
            _CONTROL,
            method,
            path,
            mutation,
            True,
            mutation is _M,
            _SITE,
            RoutePolicyKind.SITE_PERMISSION,
            permission,
        )
        for method, path, mutation, permission in (
            ("GET", "/api/control/v1/sites/{site_id}", _R, "site:read"),
            ("PATCH", "/api/control/v1/sites/{site_id}", _M, "site-policy:manage"),
            ("GET", "/api/control/v1/sites/{site_id}/domains", _R, "site:read"),
            (
                "POST",
                "/api/control/v1/sites/{site_id}/domains",
                _M,
                "site-domain:manage",
            ),
            (
                "PUT",
                "/api/control/v1/sites/{site_id}/domains/{domain_id}",
                _M,
                "site-domain:manage",
            ),
            (
                "DELETE",
                "/api/control/v1/sites/{site_id}/domains/{domain_id}",
                _M,
                "site-domain:manage",
            ),
        )
    ),
    *(
        _policy(
            _CONTROL,
            "GET",
            path,
            _R,
            True,
            False,
            _SESSION,
            RoutePolicyKind.AUTHENTICATED_CATALOG_READ,
        )
        for path in ("/api/control/v1/roles", "/api/control/v1/permissions")
    ),
    *(
        _policy(
            _CONTROL,
            "GET",
            path,
            _R,
            True,
            False,
            _SESSION,
            RoutePolicyKind.CURRENT_HUMAN_READ,
        )
        for path in (
            "/api/control/v1/me/sites",
            "/api/control/v1/sites/{site_id}/my-authority",
        )
    ),
    *(
        _policy(
            _CONTROL,
            method,
            path,
            mutation,
            True,
            mutation is _M,
            _SITE,
            RoutePolicyKind.SITE_PERMISSION,
            "membership:manage",
            "role:manage",
        )
        for method, path, mutation in (
            ("GET", "/api/control/v1/sites/{site_id}/memberships", _R),
            ("GET", "/api/control/v1/sites/{site_id}/memberships/{user_id}", _R),
            ("POST", "/api/control/v1/sites/{site_id}/memberships", _M),
            ("PATCH", "/api/control/v1/sites/{site_id}/memberships/{user_id}", _M),
            ("DELETE", "/api/control/v1/sites/{site_id}/memberships/{user_id}", _M),
        )
    ),
    *(
        _policy(
            _EDITOR,
            method,
            path,
            mutation,
            True,
            csrf,
            _SITE,
            RoutePolicyKind.SITE_PERMISSION,
            permission,
        )
        for method, path, mutation, csrf, permission in (
            (
                "POST",
                "/api/editor/v1/sites/{site_id}/content-model/types",
                _M,
                True,
                "content-model:create",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/content-model/types",
                _R,
                False,
                "content-model:read",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/content-model/types/{type_id}",
                _R,
                False,
                "content-model:read",
            ),
            (
                "PATCH",
                "/api/editor/v1/sites/{site_id}/content-model/types/{type_id}",
                _M,
                True,
                "content-model:write",
            ),
            (
                "DELETE",
                "/api/editor/v1/sites/{site_id}/content-model/types/{type_id}",
                _M,
                True,
                "content-model:delete",
            ),
            (
                "POST",
                "/api/editor/v1/sites/{site_id}/content-model/types/{type_id}/fields",
                _M,
                True,
                "field-definition:create",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/content-model/types/{type_id}/fields",
                _R,
                False,
                "content-model:read",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/content-model/fields/{field_id}",
                _R,
                False,
                "content-model:read",
            ),
            (
                "PATCH",
                "/api/editor/v1/sites/{site_id}/content-model/fields/{field_id}",
                _M,
                True,
                "field-definition:write",
            ),
            (
                "DELETE",
                "/api/editor/v1/sites/{site_id}/content-model/fields/{field_id}",
                _M,
                True,
                "field-definition:delete",
            ),
        )
    ),
    *(
        _policy(
            _EDITOR,
            method,
            path,
            mutation,
            True,
            csrf,
            _SITE,
            RoutePolicyKind.SITE_PERMISSION,
            permission,
        )
        for method, path, mutation, csrf, permission in (
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/content-items/{item_id}/translations",
                _R,
                False,
                "translation:read",
            ),
            (
                "POST",
                "/api/editor/v1/sites/{site_id}/content-items/{item_id}/translations",
                _M,
                True,
                "translation:write",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/content-items/{item_id}/translations/{translation_id}",
                _R,
                False,
                "translation:read",
            ),
            (
                "PATCH",
                "/api/editor/v1/sites/{site_id}/content-items/{item_id}/translations/{translation_id}",
                _M,
                True,
                "translation:write",
            ),
            (
                "DELETE",
                "/api/editor/v1/sites/{site_id}/content-items/{item_id}/translations/{translation_id}",
                _M,
                True,
                "translation:write",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/content-items/{item_id}/relations",
                _R,
                False,
                "content-item:read",
            ),
            (
                "POST",
                "/api/editor/v1/sites/{site_id}/content-items/{item_id}/relations",
                _M,
                True,
                "relationship:write",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/content-items/{item_id}/relations/{relation_id}",
                _R,
                False,
                "content-item:read",
            ),
            (
                "PATCH",
                "/api/editor/v1/sites/{site_id}/content-items/{item_id}/relations/{relation_id}",
                _M,
                True,
                "relationship:write",
            ),
            (
                "DELETE",
                "/api/editor/v1/sites/{site_id}/content-items/{item_id}/relations/{relation_id}",
                _M,
                True,
                "relationship:write",
            ),
        )
    ),
    *(
        _policy(
            _EDITOR,
            method,
            path,
            mutation,
            True,
            csrf,
            _SITE,
            RoutePolicyKind.SITE_PERMISSION,
            permission,
        )
        for method, path, mutation, csrf, permission in (
            (
                "POST",
                "/api/editor/v1/sites/{site_id}/content-items/",
                _M,
                True,
                "content-item:create",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/content-items/types/{type_id}",
                _R,
                False,
                "content-item:read",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/content-items/{item_id}",
                _R,
                False,
                "content-item:read",
            ),
            (
                "PATCH",
                "/api/editor/v1/sites/{site_id}/content-items/{item_id}",
                _M,
                True,
                "content-item:write",
            ),
            (
                "DELETE",
                "/api/editor/v1/sites/{site_id}/content-items/{item_id}",
                _M,
                True,
                "content-item:delete",
            ),
        )
    ),
    *(
        _policy(
            _EDITOR,
            method,
            path,
            mutation,
            True,
            csrf,
            _SITE,
            RoutePolicyKind.SITE_PERMISSION,
            permission,
        )
        for method, path, mutation, csrf, permission in (
            (
                "POST",
                "/api/editor/v1/sites/{site_id}/collection-views/types/{type_id}",
                _M,
                True,
                "collection-view:create",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/collection-views/types/{type_id}",
                _R,
                False,
                "collection-view:read",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/collection-views/{view_id}",
                _R,
                False,
                "collection-view:read",
            ),
            (
                "PATCH",
                "/api/editor/v1/sites/{site_id}/collection-views/{view_id}",
                _M,
                True,
                "collection-view:write",
            ),
            (
                "DELETE",
                "/api/editor/v1/sites/{site_id}/collection-views/{view_id}",
                _M,
                True,
                "collection-view:delete",
            ),
        )
    ),
    *(
        _policy(
            _EDITOR,
            method,
            path,
            mutation,
            True,
            csrf,
            _SITE,
            RoutePolicyKind.SITE_PERMISSION,
            permission,
        )
        for method, path, mutation, csrf, permission in (
            (
                "POST",
                "/api/editor/v1/sites/{site_id}/navigation",
                _M,
                True,
                "navigation:create",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/navigation",
                _R,
                False,
                "navigation:read",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/navigation/{nav_id}",
                _R,
                False,
                "navigation:read",
            ),
            (
                "PATCH",
                "/api/editor/v1/sites/{site_id}/navigation/{nav_id}",
                _M,
                True,
                "navigation:write",
            ),
            (
                "DELETE",
                "/api/editor/v1/sites/{site_id}/navigation/{nav_id}",
                _M,
                True,
                "navigation:delete",
            ),
            (
                "POST",
                "/api/editor/v1/sites/{site_id}/navigation/{navigation_id}/items",
                _M,
                True,
                "navigation:write",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/navigation/{navigation_id}/items",
                _R,
                False,
                "navigation:read",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/navigation-items/{item_id}",
                _R,
                False,
                "navigation:read",
            ),
            (
                "PATCH",
                "/api/editor/v1/sites/{site_id}/navigation-items/{item_id}",
                _M,
                True,
                "navigation:write",
            ),
            (
                "POST",
                "/api/editor/v1/sites/{site_id}/navigation-items/{item_id}/move",
                _M,
                True,
                "navigation:write",
            ),
            (
                "DELETE",
                "/api/editor/v1/sites/{site_id}/navigation-items/{item_id}",
                _M,
                True,
                "navigation:delete",
            ),
            *(
                (method, path, mutation, csrf, permission)
                for method, path, mutation, csrf, permission in (
                    (
                        "POST",
                        "/api/editor/v1/sites/{site_id}/locales",
                        _M,
                        True,
                        "locale:configure",
                    ),
                    (
                        "GET",
                        "/api/editor/v1/sites/{site_id}/locales",
                        _R,
                        False,
                        "site:read",
                    ),
                    (
                        "GET",
                        "/api/editor/v1/sites/{site_id}/locales/{locale_id}",
                        _R,
                        False,
                        "site:read",
                    ),
                    (
                        "PATCH",
                        "/api/editor/v1/sites/{site_id}/locales/{locale_id}",
                        _M,
                        True,
                        "locale:configure",
                    ),
                    (
                        "DELETE",
                        "/api/editor/v1/sites/{site_id}/locales/{locale_id}",
                        _M,
                        True,
                        "locale:configure",
                    ),
                    (
                        "POST",
                        "/api/editor/v1/sites/{site_id}/redirects",
                        _M,
                        True,
                        "redirect:create",
                    ),
                    (
                        "GET",
                        "/api/editor/v1/sites/{site_id}/redirects",
                        _R,
                        False,
                        "redirect:read",
                    ),
                    (
                        "GET",
                        "/api/editor/v1/sites/{site_id}/redirects/{redirect_id}",
                        _R,
                        False,
                        "redirect:read",
                    ),
                    (
                        "PATCH",
                        "/api/editor/v1/sites/{site_id}/redirects/{redirect_id}",
                        _M,
                        True,
                        "redirect:write",
                    ),
                    (
                        "DELETE",
                        "/api/editor/v1/sites/{site_id}/redirects/{redirect_id}",
                        _M,
                        True,
                        "redirect:delete",
                    ),
                )
            ),
            ("GET", "/api/editor/v1/sites/{site_id}/theme", _R, False, "theme:read"),
            (
                "PATCH",
                "/api/editor/v1/sites/{site_id}/theme",
                _M,
                True,
                "theme-global:write",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/global-regions",
                _R,
                False,
                "global-region:read",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/global-regions/{region_id}",
                _R,
                False,
                "global-region:read",
            ),
            (
                "PATCH",
                "/api/editor/v1/sites/{site_id}/global-regions/{region_id}",
                _M,
                True,
                "global-region:write",
            ),
        )
    ),
    *(
        _policy(
            _EDITOR,
            method,
            path,
            mutation,
            True,
            csrf,
            _SITE,
            RoutePolicyKind.SITE_PERMISSION,
            permission,
        )
        for method, path, mutation, csrf, permission in (
            ("POST", "/api/editor/v1/sites/{site_id}/pages/", _M, True, "page:create"),
            ("GET", "/api/editor/v1/sites/{site_id}/pages/", _R, False, "page:read"),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/pages/{page_id}",
                _R,
                False,
                "page:read",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/pages/{page_id}/style",
                _R,
                False,
                "page:read",
            ),
            (
                "PATCH",
                "/api/editor/v1/sites/{site_id}/pages/{page_id}",
                _M,
                True,
                "page:write",
            ),
            (
                "PATCH",
                "/api/editor/v1/sites/{site_id}/pages/{page_id}/style",
                _M,
                True,
                "page-style:write",
            ),
            (
                "DELETE",
                "/api/editor/v1/sites/{site_id}/pages/{page_id}",
                _M,
                True,
                "page:delete",
            ),
        )
    ),
    *(
        _policy(
            _EDITOR,
            method,
            path,
            mutation,
            True,
            csrf,
            _SITE,
            RoutePolicyKind.SITE_PERMISSION,
            permission,
        )
        for method, path, mutation, csrf, permission in (
            (
                "POST",
                "/api/editor/v1/sites/{site_id}/pages/{page_id}/composition/components",
                _M,
                True,
                "component-structure:create",
            ),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/pages/{page_id}/composition/",
                _R,
                False,
                "composition:read",
            ),
            (
                "PATCH",
                "/api/editor/v1/sites/{site_id}/pages/{page_id}/composition/components/{node_id}",
                _M,
                True,
                "component-content-props:write",
            ),
            (
                "POST",
                "/api/editor/v1/sites/{site_id}/pages/{page_id}/composition/components/{node_id}/move",
                _M,
                True,
                "component-structure:move",
            ),
            (
                "DELETE",
                "/api/editor/v1/sites/{site_id}/pages/{page_id}/composition/components/{node_id}",
                _M,
                True,
                "component-structure:delete",
            ),
        )
    ),
    *(
        _policy(
            _EDITOR,
            method,
            path,
            mutation,
            True,
            csrf,
            _SITE,
            RoutePolicyKind.SITE_PERMISSION,
            permission,
        )
        for method, path, mutation, csrf, permission in (
            ("GET", "/api/editor/v1/sites/{site_id}/media/", _R, False, "media:read"),
            (
                "GET",
                "/api/editor/v1/sites/{site_id}/media/{media_id}",
                _R,
                False,
                "media:read",
            ),
            (
                "PATCH",
                "/api/editor/v1/sites/{site_id}/media/{media_id}",
                _M,
                True,
                "media-metadata:write",
            ),
            (
                "DELETE",
                "/api/editor/v1/sites/{site_id}/media/{media_id}",
                _M,
                True,
                "media-reference:delete",
            ),
        )
    ),
    _agent_policy("GET", "/api/agent/v1/openapi.json", _R),
    *(
        _agent_policy(method, path, _R, *scopes)
        for method, path, scopes in (
            ("GET", "/api/agent/v1/session", ()),
            ("GET", "/api/agent/v1/permissions", ("site:read",)),
            (
                "GET",
                "/api/agent/v1/component-catalog",
                ("component-catalog:read",),
            ),
            (
                "GET",
                "/api/agent/v1/design-system",
                ("theme:read",),
            ),
            ("GET", "/api/agent/v1/theme-schema", ("theme:read",)),
            ("GET", "/api/agent/v1/theme", ("theme:read",)),
            ("GET", "/api/agent/v1/global-regions", ("global-region:read",)),
            (
                "GET",
                "/api/agent/v1/content-model/primitives",
                ("validation:read",),
            ),
            ("GET", "/api/agent/v1/content-model/types", ("content-model:read",)),
            (
                "GET",
                "/api/agent/v1/content-model/types/{type_id}",
                ("content-model:read",),
            ),
            (
                "GET",
                "/api/agent/v1/content-model/types/{type_id}/fields",
                ("content-model:read",),
            ),
            (
                "GET",
                "/api/agent/v1/content-model/types/{type_id}/fields/{field_id}",
                ("content-model:read",),
            ),
            (
                "GET",
                "/api/agent/v1/content-items/types/{type_id}",
                ("content-item:read",),
            ),
            (
                "GET",
                "/api/agent/v1/content-items/{item_id}",
                ("content-item:read",),
            ),
            (
                "GET",
                "/api/agent/v1/content-items/{item_id}/translations",
                ("translation:read",),
            ),
            (
                "GET",
                "/api/agent/v1/content-items/{item_id}/translations/{translation_id}",
                ("translation:read",),
            ),
            (
                "GET",
                "/api/agent/v1/content-items/{item_id}/relations",
                ("content-item:read",),
            ),
            (
                "GET",
                "/api/agent/v1/content-items/{item_id}/relations/{relation_id}",
                ("content-item:read",),
            ),
            (
                "GET",
                "/api/agent/v1/collection-views/types/{type_id}",
                ("collection-view:read",),
            ),
            (
                "GET",
                "/api/agent/v1/collection-views/{view_id}",
                ("collection-view:read",),
            ),
            ("GET", "/api/agent/v1/pages", ("page:read",)),
            ("GET", "/api/agent/v1/pages/", ("page:read",)),
            ("GET", "/api/agent/v1/pages/{page_id}", ("page:read",)),
            (
                "GET",
                "/api/agent/v1/pages/{page_id}/style",
                ("page:read",),
            ),
            ("GET", "/api/agent/v1/pages/{page_id}/components", ("composition:read",)),
            ("GET", "/api/agent/v1/components/{component_id}", ("composition:read",)),
            ("GET", "/api/agent/v1/media/", ("media:read",)),
            (
                "GET",
                "/api/agent/v1/media/assets/{media_id}/content",
                ("media:read",),
            ),
            ("GET", "/api/agent/v1/locales", ("site:read",)),
            ("GET", "/api/agent/v1/locales/{locale_id}", ("site:read",)),
            ("GET", "/api/agent/v1/redirects", ("redirect:read",)),
            ("GET", "/api/agent/v1/redirects/{redirect_id}", ("redirect:read",)),
            ("GET", "/api/agent/v1/navigation", ("navigation:read",)),
            ("GET", "/api/agent/v1/navigation/{navigation_id}", ("navigation:read",)),
            (
                "GET",
                "/api/agent/v1/navigation/{navigation_id}/items",
                ("navigation:read",),
            ),
            ("GET", "/api/agent/v1/navigation-items/{item_id}", ("navigation:read",)),
        )
    ),
    *(
        _agent_policy(method, path, _M, scope)
        for method, path, scope in (
            ("POST", "/api/agent/v1/content-model/types", "content-model:create"),
            (
                "POST",
                "/api/agent/v1/content-model/types/{type_id}/fields",
                "field-definition:create",
            ),
            (
                "PATCH",
                "/api/agent/v1/content-model/types/{type_id}",
                "content-model:write",
            ),
            (
                "PATCH",
                "/api/agent/v1/content-model/types/{type_id}/fields/{field_id}",
                "field-definition:write",
            ),
            (
                "DELETE",
                "/api/agent/v1/content-model/types/{type_id}",
                "content-model:delete",
            ),
            (
                "DELETE",
                "/api/agent/v1/content-model/types/{type_id}/fields/{field_id}",
                "field-definition:delete",
            ),
            (
                "POST",
                "/api/agent/v1/content-items/types/{type_id}",
                "content-item:create",
            ),
            (
                "PATCH",
                "/api/agent/v1/content-items/{item_id}",
                "content-item:write",
            ),
            (
                "DELETE",
                "/api/agent/v1/content-items/{item_id}",
                "content-item:delete",
            ),
            (
                "POST",
                "/api/agent/v1/content-items/{item_id}/translations",
                "translation:write",
            ),
            (
                "PATCH",
                "/api/agent/v1/content-items/{item_id}/translations/{translation_id}",
                "translation:write",
            ),
            (
                "DELETE",
                "/api/agent/v1/content-items/{item_id}/translations/{translation_id}",
                "translation:write",
            ),
            (
                "POST",
                "/api/agent/v1/content-items/{item_id}/relations",
                "relationship:write",
            ),
            (
                "PATCH",
                "/api/agent/v1/content-items/{item_id}/relations/{relation_id}",
                "relationship:write",
            ),
            (
                "DELETE",
                "/api/agent/v1/content-items/{item_id}/relations/{relation_id}",
                "relationship:write",
            ),
            (
                "POST",
                "/api/agent/v1/collection-views/types/{type_id}",
                "collection-view:create",
            ),
            (
                "PATCH",
                "/api/agent/v1/collection-views/{view_id}",
                "collection-view:write",
            ),
            (
                "DELETE",
                "/api/agent/v1/collection-views/{view_id}",
                "collection-view:delete",
            ),
            ("POST", "/api/agent/v1/pages", "page:create"),
            ("POST", "/api/agent/v1/pages/", "page:create"),
            ("DELETE", "/api/agent/v1/pages/{page_id}", "page:delete"),
            ("POST", "/api/agent/v1/pages/{page_id}:restore", "page:restore"),
            (
                "POST",
                "/api/agent/v1/pages/{page_id}/components",
                "component-structure:create",
            ),
            (
                "POST",
                "/api/agent/v1/components/{component_id}/move",
                "component-structure:move",
            ),
            (
                "DELETE",
                "/api/agent/v1/components/{component_id}",
                "component-structure:delete",
            ),
            ("POST", "/api/agent/v1/locales", "locale:configure"),
            ("PATCH", "/api/agent/v1/locales/{locale_id}", "locale:configure"),
            ("DELETE", "/api/agent/v1/locales/{locale_id}", "locale:configure"),
            ("POST", "/api/agent/v1/redirects", "redirect:create"),
            ("PATCH", "/api/agent/v1/redirects/{redirect_id}", "redirect:write"),
            ("DELETE", "/api/agent/v1/redirects/{redirect_id}", "redirect:delete"),
            ("POST", "/api/agent/v1/navigation", "navigation:create"),
            ("PATCH", "/api/agent/v1/navigation/{navigation_id}", "navigation:write"),
            ("DELETE", "/api/agent/v1/navigation/{navigation_id}", "navigation:delete"),
            (
                "POST",
                "/api/agent/v1/navigation/{navigation_id}/items",
                "navigation:write",
            ),
            ("PATCH", "/api/agent/v1/navigation-items/{item_id}", "navigation:write"),
            (
                "POST",
                "/api/agent/v1/navigation-items/{item_id}:move",
                "navigation:write",
            ),
            ("DELETE", "/api/agent/v1/navigation-items/{item_id}", "navigation:delete"),
            ("POST", "/api/agent/v1/media/assets", "media:upload"),
        )
    ),
    _agent_policy(
        "PATCH",
        "/api/agent/v1/components/{component_id}",
        _M,
        conditional_scopes=_component_conditional_scopes(),
    ),
    _agent_policy(
        "PATCH",
        "/api/agent/v1/theme",
        _M,
        "theme:read",
        conditional_scopes=(
            RouteConditionalScope(
                when_fields=("palette", "typography", "layout", "shape"),
                required_scopes=("theme-tokens:write",),
                condition="changed",
            ),
        ),
    ),
    _agent_policy(
        "PATCH",
        "/api/agent/v1/global-regions/{region_id}",
        _M,
        "global-region:read",
        conditional_scopes=(
            RouteConditionalScope(
                when_fields=("content",),
                required_scopes=("global-region:write",),
                condition="changed",
            ),
            RouteConditionalScope(
                when_fields=("variant",),
                required_scopes=("global-region:write", "header-footer:write"),
                condition="changed",
            ),
        ),
    ),
    _agent_policy(
        "PATCH",
        "/api/agent/v1/pages/{page_id}",
        _M,
        "page:write",
        conditional_scopes=(
            RouteConditionalScope(
                when_fields=("slug", "locale", "route_template"),
                required_scopes=("route:write",),
            ),
        ),
    ),
    _agent_policy(
        "PATCH",
        "/api/agent/v1/pages/{page_id}/style",
        _M,
        "page:read",
        page_style_authority=True,
    ),
    _agent_policy(
        "POST",
        "/api/agent/v1/pages/{page_id}:move",
        _M,
        "page:move",
        "route:write",
    ),
    *(
        _agent_policy(method, path, mutation, "preview:inspect")
        for method, path, mutation in (
            ("POST", "/api/agent/v1/preview-runs", _M),
            ("GET", "/api/agent/v1/preview-runs/{run_id}", _R),
            ("GET", "/api/agent/v1/preview-runs/{run_id}/artifacts", _R),
            ("GET", "/api/agent/v1/preview-runs/{run_id}/artifacts/{artifact_id}", _R),
        )
    ),
)

_POLICY_BY_KEY = MappingProxyType({policy.key: policy for policy in ROUTE_POLICIES})
if len(_POLICY_BY_KEY) != len(ROUTE_POLICIES):
    raise RuntimeError("duplicate Control/Editor route policy")


def route_policies_for(process: ProcessKind) -> tuple[RoutePolicy, ...]:
    return tuple(policy for policy in ROUTE_POLICIES if policy.process is process)


def conditional_scopes_for_fields(
    process: ProcessKind,
    method: str,
    path_template: str,
    supplied_fields: set[str] | frozenset[str],
) -> tuple[str, ...]:
    """Return policy-declared additional scopes for supplied request fields."""

    policy = _POLICY_BY_KEY.get((process, method, path_template))
    if policy is None:
        raise KeyError(f"unregistered route policy: {method} {path_template}")
    result: list[str] = []
    for condition in policy.conditional_scopes:
        if supplied_fields.isdisjoint(condition.when_fields):
            continue
        for scope in condition.required_scopes:
            if scope not in result:
                result.append(scope)
    return tuple(result)


def _schema_fields(schema: Any, definitions: dict[str, Any] | None = None) -> set[str]:
    if not isinstance(schema, dict):
        return set()
    reference = schema.get("$ref")
    if isinstance(reference, str) and definitions:
        name = reference.removeprefix("#/$defs/")
        if name in definitions:
            return _schema_fields(definitions[name], definitions)
    properties = schema.get("properties")
    fields = set(properties) if isinstance(properties, dict) else set()
    for key in ("allOf", "anyOf", "oneOf"):
        alternatives = schema.get(key)
        if isinstance(alternatives, list):
            for alternative in alternatives:
                fields.update(_schema_fields(alternative, definitions))
    return fields


def _request_body_fields(route: APIRoute) -> set[str]:
    body_field = getattr(route, "body_field", None)
    adapter = getattr(body_field, "_type_adapter", None)
    if adapter is None:
        body_params = getattr(getattr(route, "dependant", None), "body_params", ())
        adapter = (
            getattr(body_params[0], "_type_adapter", None) if body_params else None
        )
    if adapter is None:
        return set()
    schema = adapter.json_schema()
    definitions = schema.get("$defs", {}) if isinstance(schema, dict) else {}
    return _schema_fields(
        schema, definitions if isinstance(definitions, dict) else None
    )


def validate_conditional_scope_schema(route: APIRoute, policy: RoutePolicy) -> None:
    """Prove conditional trigger fields belong to the typed request body."""

    if not policy.conditional_scopes:
        return
    if policy.authority_kind is not RouteAuthorityKind.AGENT_CAPABILITY:
        raise RuntimeError("conditional scope is not an Agent capability policy")
    if policy.mutation_class is not RouteMutationClass.MUTATION:
        raise RuntimeError("conditional scope is not a mutation policy")
    body_fields = _request_body_fields(route)
    if not body_fields:
        raise RuntimeError("conditional scope requires a typed request body")
    for condition in policy.conditional_scopes:
        missing = {
            field.split(".", 1)[0] for field in condition.when_fields
        } - body_fields
        if missing:
            raise RuntimeError(
                "conditional scope names a field absent from the request schema: "
                + ",".join(sorted(missing))
            )


def conditional_scope_metadata(policy: RoutePolicy) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for condition in policy.conditional_scopes:
        metadata = {
            "when_fields": list(condition.when_fields),
            "required_scopes": list(condition.required_scopes),
            "condition": condition.condition,
        }
        if condition.component_types:
            metadata["component_types"] = list(condition.component_types)
        result.append(metadata)
    return result


def component_property_scope_metadata_for_policy(
    policy: RoutePolicy,
) -> list[dict[str, Any]]:
    """Return the component PATCH scope table owned by its route policy."""
    expected_key = (
        ProcessKind.AGENT_API,
        "PATCH",
        "/api/agent/v1/components/{component_id}",
    )
    if policy.key != expected_key:
        raise KeyError(f"not the component PATCH policy: {policy.key}")
    expected_conditions = _component_conditional_scopes()
    if policy.conditional_scopes != expected_conditions:
        raise RuntimeError("component route policy/design authority drift")
    return [dict(item) for item in component_property_scope_metadata()]


def component_authority_metadata_for_policy(
    policy: RoutePolicy,
) -> dict[str, Any]:
    """Publish one explicit authority table for component CREATE and PATCH."""
    expected_keys = {
        (
            ProcessKind.AGENT_API,
            "POST",
            "/api/agent/v1/pages/{page_id}/components",
        ),
        (
            ProcessKind.AGENT_API,
            "PATCH",
            "/api/agent/v1/components/{component_id}",
        ),
    }
    if policy.key not in expected_keys:
        raise KeyError(f"not a component authority policy: {policy.key}")
    return {
        "properties": [dict(item) for item in component_property_scope_metadata()],
        "operations": {
            "CREATE": {
                "selection": "caller-present-properties",
                "responsive_transition": "responsive-map-add",
            },
            "PATCH": {
                "selection": "value-changed-properties",
                "removal": ["whole-document-absent", "json-null"],
                "responsive_transition": [
                    "map-add",
                    "map-change",
                    "map-remove",
                    "map-to-scalar",
                ],
            },
        },
    }


def page_style_authority_metadata_for_policy(
    policy: RoutePolicy,
) -> dict[str, Any]:
    """Publish the raw-state rule for the deferred page-style write scope."""

    expected_key = (
        ProcessKind.AGENT_API,
        "PATCH",
        "/api/agent/v1/pages/{page_id}/style",
    )
    if policy.key != expected_key or not policy.page_style_authority:
        raise KeyError(f"not a page-style authority policy: {policy.key}")
    if policy.required_scopes != ("page:read",) or policy.conditional_scopes:
        raise RuntimeError("page-style authority route policy drift")
    return {
        "base_scopes": ["page:read"],
        "changed_scope": "page-style:write",
        "change_basis": "raw_override_inheritance_state",
        "no_effect": {
            "allowed_with": ["page:read"],
            "requires_changed_scope": False,
            "mutation_quota": False,
            "semantic_audit": False,
            "cow_operation": False,
        },
        "set_tokens": list(THEME_TOKEN_KEYS),
        "reset_field": "reset_tokens",
        "reset_tokens": list(THEME_TOKEN_KEYS),
        "overlap": "exact_token_key_intersection_rejected",
    }


def validate_page_style_authority_openapi_document(
    document: dict[str, Any], policies: tuple[RoutePolicy, ...]
) -> None:
    """Require the page-style raw-state authority extension to be exact."""

    path = "/api/agent/v1/pages/{page_id}/style"
    policy = next(
        (
            item
            for item in policies
            if item.key == (ProcessKind.AGENT_API, "PATCH", path)
        ),
        None,
    )
    paths_value = document.get("paths")
    operation = (
        paths_value.get(path, {}).get("patch")
        if isinstance(paths_value, dict) and isinstance(paths_value.get(path), dict)
        else None
    )
    if policy is None or not isinstance(operation, dict):
        raise RuntimeError("page-style authority policy is missing")
    actual = operation.get(_PAGE_STYLE_AUTHORITY_EXTENSION)
    if actual != page_style_authority_metadata_for_policy(policy):
        raise RuntimeError("page-style authority metadata mismatch")


def validate_component_property_scope_openapi_document(
    document: dict[str, Any], policies: tuple[RoutePolicy, ...]
) -> None:
    """Require the component property scope extension to match route policy."""
    path = "/api/agent/v1/components/{component_id}"
    policy = next(
        (
            item
            for item in policies
            if item.key == (ProcessKind.AGENT_API, "PATCH", path)
        ),
        None,
    )
    paths_value = document.get("paths")
    if not isinstance(paths_value, dict):
        raise RuntimeError("component property scope paths are missing")
    paths: dict[str, Any] = paths_value
    operations_value = paths.get(path)
    operation = (
        operations_value.get("patch") if isinstance(operations_value, dict) else None
    )
    if policy is None or not isinstance(operation, dict):
        raise RuntimeError("component property scope policy is missing")
    actual = operation.get(_COMPONENT_PROPERTY_SCOPE_EXTENSION)
    expected = component_property_scope_metadata_for_policy(policy)
    if actual != expected:
        raise RuntimeError("component property scope metadata mismatch")
    for other_path, operations in paths.items():
        if not isinstance(operations, dict):
            continue
        for other_operation in operations.values():
            if not isinstance(other_operation, dict):
                continue
            if (
                other_path != path or other_operation is not operation
            ) and _COMPONENT_PROPERTY_SCOPE_EXTENSION in other_operation:
                raise RuntimeError("component property scope extension is misplaced")


def validate_component_authority_openapi_document(
    document: dict[str, Any], policies: tuple[RoutePolicy, ...]
) -> None:
    """Require the shared CREATE/PATCH component authority table in both directions."""
    expected_keys = {
        "POST": "/api/agent/v1/pages/{page_id}/components",
        "PATCH": "/api/agent/v1/components/{component_id}",
    }
    paths_value = document.get("paths")
    if not isinstance(paths_value, dict):
        raise RuntimeError("component authority paths are missing")
    allowed_operations: set[int] = set()
    for method, path in expected_keys.items():
        policy = next(
            (
                item
                for item in policies
                if item.key == (ProcessKind.AGENT_API, method, path)
            ),
            None,
        )
        operations = paths_value.get(path)
        operation = (
            operations.get(method.lower()) if isinstance(operations, dict) else None
        )
        if policy is None or not isinstance(operation, dict):
            raise RuntimeError("component authority policy is missing")
        expected = component_authority_metadata_for_policy(policy)
        if operation.get(_COMPONENT_AUTHORITY_EXTENSION) != expected:
            raise RuntimeError("component authority metadata mismatch")
        allowed_operations.add(id(operation))
    for _path, operations in paths_value.items():
        if not isinstance(operations, dict):
            continue
        for operation in operations.values():
            if not isinstance(operation, dict):
                continue
            if (
                _COMPONENT_AUTHORITY_EXTENSION in operation
                and id(operation) not in allowed_operations
            ):
                raise RuntimeError("component authority extension is misplaced")


def validate_conditional_scope_openapi_document(
    document: dict[str, Any], policies: tuple[RoutePolicy, ...]
) -> None:
    """Compare every published conditional extension in both directions."""

    paths = document.get("paths")
    if not isinstance(paths, dict):
        raise RuntimeError("Agent OpenAPI paths are malformed")
    expected = {
        (policy.method, policy.path_template): policy
        for policy in policies
        if policy.process is ProcessKind.AGENT_API
        and policy.path_template.startswith("/api/agent/v1/")
    }
    seen: set[tuple[str, str]] = set()
    for path, operations in paths.items():
        if not isinstance(operations, dict) or not path.startswith("/api/agent/v1/"):
            continue
        for method, operation in operations.items():
            if method.upper() not in {"GET", "POST", "PATCH", "DELETE"}:
                continue
            key = (method.upper(), path)
            policy = expected.get(key)
            if policy is None or not isinstance(operation, dict):
                raise RuntimeError(
                    "Agent OpenAPI conditional policy inventory mismatch"
                )
            actual = operation.get(_CONDITIONAL_SCOPE_EXTENSION)
            if actual != conditional_scope_metadata(policy):
                raise RuntimeError("Agent OpenAPI conditional scope metadata mismatch")
            seen.add(key)
    if seen != set(expected):
        raise RuntimeError("Agent OpenAPI conditional policy inventory mismatch")


def _api_routes(routes: list[Any]) -> tuple[APIRoute, ...]:
    found: list[APIRoute] = []
    for route in routes:
        if isinstance(route, APIRoute):
            found.append(route)
            continue
        original = getattr(route, "original_router", None)
        if original is not None:
            found.extend(_api_routes(list(original.routes)))
    return tuple(found)


def validate_route_policy_coverage(app: Any, process: ProcessKind) -> None:
    """Fail closed on missing, stale, duplicate, or handler-shape policy."""

    declared = {policy.key: policy for policy in route_policies_for(process)}
    actual: dict[tuple[ProcessKind, str, str], APIRoute] = {}
    for route in _api_routes(list(app.routes)):
        for method in sorted(route.methods or set()):
            key = (process, method, route.path)
            if key in actual:
                raise RuntimeError("duplicate actual Control/Editor route")
            actual[key] = route
    if actual.keys() != declared.keys():
        raise RuntimeError("Control/Editor route policy coverage mismatch")
    for key, route in actual.items():
        policy = declared[key]
        if (
            policy.session_required
            and "request" not in inspect.signature(route.endpoint).parameters
        ):
            raise RuntimeError("session route lacks a request-bound handler")
        if policy.method in {"GET"} and policy.mutation_class is not _R:
            raise RuntimeError("safe method declared as mutation")
        if policy.method in {"POST", "PUT", "PATCH", "DELETE"} and (
            policy.mutation_class is not _M
        ):
            raise RuntimeError("mutating method declared as read")
        validate_conditional_scope_schema(route, policy)
    app.state.route_policies = route_policies_for(process)


__all__ = [
    "ROUTE_POLICIES",
    "RouteAuthorityKind",
    "RouteMutationClass",
    "RouteConditionalScope",
    "RoutePolicy",
    "RoutePolicyKind",
    "conditional_scope_metadata",
    "component_authority_metadata_for_policy",
    "component_property_scope_metadata_for_policy",
    "route_policies_for",
    "conditional_scopes_for_fields",
    "validate_conditional_scope_openapi_document",
    "validate_component_property_scope_openapi_document",
    "validate_component_authority_openapi_document",
    "validate_conditional_scope_schema",
    "validate_route_policy_coverage",
]
