from fastapi import Depends, HTTPException, status

from bc_fastapi.api.di import auth_manager
from bc_fastapi.modules.auth.dto import AccessTokenPayload


current_user: AccessTokenPayload = Depends(auth_manager.require_access_token)
current_service = Depends(auth_manager.require_service)


class RequirePermission:
    """Dependency для проверки permission в JWT payload.

    Использование::

        @router.delete("/{id}", dependencies=[Depends(RequirePermission(TicketPerms.DELETE))])
    """
    def __init__(self, required_permission: str):
        self.required_permission = required_permission

    async def __call__(
        self,
        token_payload: AccessTokenPayload = Depends(
            auth_manager.require_access_token
        ),
    ) -> AccessTokenPayload:
        if token_payload.get("is_superuser") is True:
            return token_payload

        user_permissions = token_payload.get("permissions", [])

        if self.required_permission not in user_permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied",
            )

        return token_payload
