from fastapi import Depends

from bc_fastapi.api.di import auth_manager
from bc_fastapi.common.crud.dto import RouteConfig
from bc_fastapi.common.crud.utils import has_scope_permission
from bc_fastapi.common.security.dto import AccessTokenPayload


def build_scope_dependency(model, cfg: RouteConfig):
    """
    Build a FastAPI dependency that returns scope filter clauses.

    Returns [] if user has scope_permission, otherwise [owner.has(uuid=sub)].
    Same pattern as build_filter_dependency / build_ordering_dependency.
    """
    _owner_field = cfg.owner_field
    _scope_perm  = cfg.scope_permission

    def _scope_dep(
        token: AccessTokenPayload = Depends(auth_manager.require_access_token),
    ) -> list:
        if has_scope_permission(token, _scope_perm):
            return []
        rel = getattr(model, _owner_field)
        return [rel.has(uuid=token["sub"])]

    return _scope_dep
