import contextlib
import inspect
from typing import Any, Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.dependencies.utils import get_dependant, solve_dependencies
from fastapi.params import Depends as DependsModel

from bc_fastapi.api.di import auth_manager
from bc_fastapi.common.security.dto import AccessTokenPayload
from bc_fastapi.common.security.permissions import permission_matches, granted_permissions


def _unwrap_dep(dep: Any) -> Callable:
    if isinstance(dep, DependsModel):
        return dep.dependency
    return dep


def dep_or(*deps: Any) -> Callable:
    """Try each dep in order; return first success, re-raise last exception if all fail.

    Uses FastAPI's own DI to resolve sub-dependencies for each candidate.
    Accepts callables or Depends(...) objects.

    Example::

        auth = Depends(dep_or(
            Depends(auth_manager.require_access_token),
            m2m_scope(),
        ))
    """
    callables = [_unwrap_dep(d) for d in deps]

    async def _dep(request: Request) -> Any:
        last_exc: Exception | None = None
        for fn in callables:
            try:
                async with contextlib.AsyncExitStack() as stack:
                    dependant = get_dependant(path=request.scope.get("path", ""), call=fn)
                    solved = await solve_dependencies(
                        request=request,
                        dependant=dependant,
                        async_exit_stack=stack,
                        embed_body_fields=False,
                    )
                    if solved.errors:
                        last_exc = HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(solved.errors))
                        continue
                    result = fn(**solved.values)
                    if inspect.isawaitable(result):
                        result = await result
                    return result
            except Exception as exc:
                last_exc = exc
        raise last_exc  # type: ignore[misc]

    return _dep


current_user: AccessTokenPayload = Depends(auth_manager.require_access_token)
current_service = Depends(auth_manager.require_service)


class BcPermRem:
	"""Wraps a permission string with arbitrary metadata.

	When the permission matches, metadata is stored in user["meta"].

	Example::

		BcPermRem(CorePerms.REVIEW_SECURITY, role=ReviewRole.SECURITY)
		# if matched: user["meta"]["role"] == ReviewRole.SECURITY
	"""
	def __init__(self, permission: str, **meta):
		self.permission = permission
		self.meta = meta

	def __str__(self) -> str:
		return self.permission


def _resolve_perms(required: tuple) -> list[BcPermRem]:
	return [r if isinstance(r, BcPermRem) else BcPermRem(r) for r in required]


_NO_MATCH = object()


class ClaimScope:
	"""Ограничивает вызывающего значением claim из его токена.

	bc_fastapi не знает, что это за claim (тенант, организация, ...) — только
	достаёт его из токена и, если задан match, сверяет с ресурсом запроса.

	- суперюзер (is_superuser=True) не ограничен: scope = None;
	- не-суперюзер без claim в токене — 403;
	- match — обычная FastAPI-зависимость приложения (может брать path/query/
	  body-параметры, сессию БД и т.п.), возвращающая значение или коллекцию
	  значений, которым должен принадлежать claim. Не принадлежит (или match
	  вернул None) — not_found_status (404 по умолчанию: не подтверждаем, что
	  чужой ресурс существует). Сравнение — по str(), UUID и строки равны.
	  match для несуществующего ресурса должен вернуть None, а НЕ бросать
	  404 сам: FastAPI вычисляет его раньше проверки прав, и свой 404 дал бы
	  юзеру без права отличать "нет ресурса" (404) от "есть, но не твой" (403).

	Результат кладётся в token["scope"].

	Example::

		# список — сервис сам фильтрует по token["scope"]
		token = Depends(RequirePermission(UserPerms.VIEW_ALL, scope=ClaimScope("tenant_uuid")))

		# конкретный ресурс — сверка ещё до входа в ручку
		async def user_tenant_uuids(user_uuid: UUID, service = Depends(Service)) -> set[UUID]:
			return await service.get_user_tenant_uuids(user_uuid)

		token = Depends(RequirePermission(
			UserPerms.UPDATE,
			scope=ClaimScope("tenant_uuid", match=user_tenant_uuids),
		))
	"""
	def __init__(
		self,
		claim: str,
		*,
		match: Callable | None = None,
		not_found_status: int = status.HTTP_404_NOT_FOUND,
	):
		self.claim = claim
		self.match = match
		self.not_found_status = not_found_status

	def resolve(self, token_payload: AccessTokenPayload, matched: Any = _NO_MATCH) -> str | None:
		if token_payload.get("is_superuser") is True:
			return None

		value = token_payload.get(self.claim)
		if value is None:
			raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

		value = str(value)

		if self.match is None:
			return value

		if matched is _NO_MATCH:
			# match задан, но значение не пришло (вызов мимо DI FastAPI) —
			# ошибка конфигурации; падаем, а не пропускаем без проверки.
			raise RuntimeError(f"ClaimScope({self.claim!r}): match was not resolved")

		if not self._belongs(value, matched):
			detail = "Not found" if self.not_found_status == status.HTTP_404_NOT_FOUND else "Access denied"
			raise HTTPException(status_code=self.not_found_status, detail=detail)

		return value

	@staticmethod
	def _belongs(value: str, matched: Any) -> bool:
		if matched is None:
			return False
		if isinstance(matched, (set, frozenset, list, tuple)):
			return value in {str(m) for m in matched}
		return value == str(matched)


class RequirePermission:
	"""Passes if the user has ALL of the required permissions.
	Meta from all matched BcPermRem entries is merged into user["meta"].

	scope — опциональное ограничение значением claim из токена (см. ClaimScope),
	результат в user["scope"].

	Example::

		@router.delete("/{id}", dependencies=[Depends(RequirePermission(TicketPerms.DELETE))])
	"""
	def __init__(self, *required_permissions, scope: ClaimScope | None = None):
		self.required = _resolve_perms(required_permissions)
		self.scope = scope

		# FastAPI читает сигнатуру зависимости через inspect.signature, а тот
		# уважает __signature__ — так match разрешается штатным DI FastAPI
		# (со своими path/body-параметрами и под-зависимостями), как и в
		# FilterSet.as_dependency.
		params = [
			inspect.Parameter(
				"token_payload",
				inspect.Parameter.POSITIONAL_OR_KEYWORD,
				default=Depends(auth_manager.require_access_token),
				annotation=AccessTokenPayload,
			)
		]
		if scope is not None and scope.match is not None:
			params.append(
				inspect.Parameter(
					"scope_match",
					inspect.Parameter.KEYWORD_ONLY,
					default=Depends(scope.match),
				)
			)
		self.__signature__ = inspect.Signature(params)

	async def __call__(
		self,
		token_payload: AccessTokenPayload = Depends(auth_manager.require_access_token),
		*,
		scope_match: Any = _NO_MATCH,
	) -> AccessTokenPayload:
		user_perms, wildcard_enabled = granted_permissions(token_payload)
		missing = [r for r in self.required if not permission_matches(r.permission, user_perms, wildcard_enabled)]

		if missing:
			raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

		merged_meta = {}
		for r in self.required:
			merged_meta.update(r.meta)

		result = {**token_payload, "meta": merged_meta} if merged_meta else token_payload

		if self.scope is not None:
			result = {**result, "scope": self.scope.resolve(token_payload, scope_match)}

		return result


class RequireAnyPermission:
	"""Passes if the user has at least one of the required permissions.
	Meta from the first matched BcPermRem is stored in user["meta"].

	Example::

		user: AccessTokenPayload = Depends(RequireAnyPermission(
			BcPermRem(CorePerms.REVIEW_SECURITY, role=ReviewRole.SECURITY),
			BcPermRem(CorePerms.REVIEW_ACCOUNTING, role=ReviewRole.ACCOUNTING),
			BcPermRem(CorePerms.REVIEW_LEGAL, role=ReviewRole.LEGAL),
		))
		# user["meta"]["role"] — роль того кто проголосовал
	"""
	def __init__(self, *required_permissions):
		self.required = _resolve_perms(required_permissions)

	async def __call__(
		self,
		token_payload: AccessTokenPayload = Depends(auth_manager.require_access_token),
	) -> AccessTokenPayload:
		user_perms, wildcard_enabled = granted_permissions(token_payload)

		for ref in self.required:
			if permission_matches(ref.permission, user_perms, wildcard_enabled):
				return {**token_payload, "meta": ref.meta} if ref.meta else token_payload

		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


class RequireExactOnePermission:
	"""Passes if the user has exactly one of the listed permissions.
	Raises 400 if multiple match (misconfigured roles), 403 if none match.
	Meta from the matched BcPermRem is stored in user["meta"].

	Example::

		user: AccessTokenPayload = Depends(RequireExactOnePermission(
			BcPermRem(CorePerms.REVIEW_SECURITY, role=ReviewRole.SECURITY),
			BcPermRem(CorePerms.REVIEW_ACCOUNTING, role=ReviewRole.ACCOUNTING),
			BcPermRem(CorePerms.REVIEW_LEGAL, role=ReviewRole.LEGAL),
		))
		# user["meta"]["role"] — единственная роль ревьюера
	"""
	def __init__(self, *required_permissions):
		self.required = _resolve_perms(required_permissions)

	async def __call__(
		self,
		token_payload: AccessTokenPayload = Depends(auth_manager.require_access_token),
	) -> AccessTokenPayload:
		user_perms, wildcard_enabled = granted_permissions(token_payload)
		matched = [ref for ref in self.required if permission_matches(ref.permission, user_perms, wildcard_enabled)]

		if not matched:
			raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

		if len(matched) > 1:
			raise HTTPException(
				status_code=status.HTTP_400_BAD_REQUEST,
				detail="Конфликт прав: назначено несколько взаимоисключающих ролей. Обратитесь к администратору.",
			)

		ref = matched[0]
		return {**token_payload, "meta": ref.meta} if ref.meta else token_payload


class EnrichPermission:
	"""Always passes if authenticated. If one of the permissions matches,
	its meta is stored in user["meta"]. Otherwise user["meta"] is absent.

	Use when the endpoint is accessible to all users but behaviour differs
	depending on whether the user holds a specific role.

	Example::

		user: AccessTokenPayload = Depends(EnrichPermission(
			BcPermRem(CorePerms.REVIEW_SECURITY, role=ReviewRole.SECURITY),
			BcPermRem(CorePerms.REVIEW_ACCOUNTING, role=ReviewRole.ACCOUNTING),
			BcPermRem(CorePerms.REVIEW_LEGAL, role=ReviewRole.LEGAL),
		))
		# reviewer:     user["meta"]["role"] is set  → show all requests
		# regular user: user["meta"] is absent        → show own requests only
	"""
	def __init__(self, *required_permissions):
		self.required = _resolve_perms(required_permissions)

	async def __call__(
		self,
		token_payload: AccessTokenPayload = Depends(auth_manager.require_access_token),
	) -> AccessTokenPayload:
		user_perms, wildcard_enabled = granted_permissions(token_payload)

		for ref in self.required:
			if permission_matches(ref.permission, user_perms, wildcard_enabled):
				return {**token_payload, "meta": ref.meta} if ref.meta else token_payload

		return token_payload
