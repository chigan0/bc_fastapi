from fastapi import Depends, HTTPException, status

from bc_fastapi.api.di import auth_manager
from bc_fastapi.common.security.dto import AccessTokenPayload


current_user: AccessTokenPayload = Depends(auth_manager.require_access_token)
current_service = Depends(auth_manager.require_service)


class BcPermRem:
	"""Wraps a permission string with arbitrary metadata.

	When the permission matches, metadata is stored in user["meta"].

	Example::

		BcPermRem(CounterpartiesPerms.REVIEW_SECURITY, role=ReviewRole.SECURITY)
		# if matched: user["meta"]["role"] == ReviewRole.SECURITY
	"""
	def __init__(self, permission: str, **meta):
		self.permission = permission
		self.meta = meta

	def __str__(self) -> str:
		return self.permission


def _resolve_perms(required: tuple) -> list[BcPermRem]:
	return [r if isinstance(r, BcPermRem) else BcPermRem(r) for r in required]


class RequirePermission:
	"""Passes if the user has ALL of the required permissions.
	Meta from all matched BcPermRem entries is merged into user["meta"].

	Example::

		@router.delete("/{id}", dependencies=[Depends(RequirePermission(TicketPerms.DELETE))])
	"""
	def __init__(self, *required_permissions):
		self.required = _resolve_perms(required_permissions)

	async def __call__(
		self,
		token_payload: AccessTokenPayload = Depends(auth_manager.require_access_token),
	) -> AccessTokenPayload:
		user_perms = set(token_payload["permissions"])
		missing = [r for r in self.required if r.permission not in user_perms]

		print(token_payload)

		if missing:
			raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

		merged_meta = {}
		for r in self.required:
			merged_meta.update(r.meta)

		return {**token_payload, "meta": merged_meta} if merged_meta else token_payload


class RequireAnyPermission:
	"""Passes if the user has at least one of the required permissions.
	Meta from the first matched BcPermRem is stored in user["meta"].

	Example::

		user: AccessTokenPayload = Depends(RequireAnyPermission(
			BcPermRem(CounterpartiesPerms.REVIEW_SECURITY, role=ReviewRole.SECURITY),
			BcPermRem(CounterpartiesPerms.REVIEW_ACCOUNTING, role=ReviewRole.ACCOUNTING),
			BcPermRem(CounterpartiesPerms.REVIEW_LEGAL, role=ReviewRole.LEGAL),
		))
		# user["meta"]["role"] — роль того кто проголосовал
	"""
	def __init__(self, *required_permissions):
		self.required = _resolve_perms(required_permissions)

	async def __call__(
		self,
		token_payload: AccessTokenPayload = Depends(auth_manager.require_access_token),
	) -> AccessTokenPayload:
		user_perms = set(token_payload["permissions"])

		for ref in self.required:
			if ref.permission in user_perms:
				return {**token_payload, "meta": ref.meta} if ref.meta else token_payload

		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


class RequireExactOnePermission:
	"""Passes if the user has exactly one of the listed permissions.
	Raises 400 if multiple match (misconfigured roles), 403 if none match.
	Meta from the matched BcPermRem is stored in user["meta"].

	Example::

		user: AccessTokenPayload = Depends(RequireExactOnePermission(
			BcPermRem(CounterpartiesPerms.REVIEW_SECURITY, role=ReviewRole.SECURITY),
			BcPermRem(CounterpartiesPerms.REVIEW_ACCOUNTING, role=ReviewRole.ACCOUNTING),
			BcPermRem(CounterpartiesPerms.REVIEW_LEGAL, role=ReviewRole.LEGAL),
		))
		# user["meta"]["role"] — единственная роль ревьюера
	"""
	def __init__(self, *required_permissions):
		self.required = _resolve_perms(required_permissions)

	async def __call__(
		self,
		token_payload: AccessTokenPayload = Depends(auth_manager.require_access_token),
	) -> AccessTokenPayload:
		user_perms = set(token_payload["permissions"])
		matched = [ref for ref in self.required if ref.permission in user_perms]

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
			BcPermRem(CounterpartiesPerms.REVIEW_SECURITY, role=ReviewRole.SECURITY),
			BcPermRem(CounterpartiesPerms.REVIEW_ACCOUNTING, role=ReviewRole.ACCOUNTING),
			BcPermRem(CounterpartiesPerms.REVIEW_LEGAL, role=ReviewRole.LEGAL),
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
		user_perms = set(token_payload["permissions"])

		for ref in self.required:
			if ref.permission in user_perms:
				return {**token_payload, "meta": ref.meta} if ref.meta else token_payload

		return token_payload
