"""
Определение системных ролей и их permissions.
"""

SYSTEM_ROLES: dict[str, list[str]] = {
    "viewer": [
        "tickets:view",
        "users:view",
    ],
    "ticket_creator": [
        "tickets:view",
        "tickets:create",
    ],
    "ticket_operator": [
        "tickets:view",
        "tickets:view_all",
        "tickets:manage",
        "tickets:reject",
    ],
    "ticket_manager": [
        "tickets:view",
        "tickets:view_all",
        "tickets:create",
        "tickets:update",
        "tickets:delete",
        "tickets:manage",
        "tickets:reject",
    ],
    "user_viewer": [
        "users:view",
        "users:view_all",
    ],
    "user_manager": [
        "users:view",
        "users:view_all",
        "users:create",
        "users:update",
        "users:delete",
        "users:block",
    ],
    "role_viewer": [
        "roles:view",
        "roles:view_all",
        "permissions:view_all",
    ],
    "role_manager": [
        "roles:view",
        "roles:view_all",
        "roles:create",
        "roles:update",
        "roles:delete",
        "permissions:view_all",
        "users:view_roles",
        "users:assign_role",
        "users:revoke_role",
    ],
    "org_manager": [
        "org:create",
        "org:read",
        "org:update",
        "org:delete",
    ],
    "admin": None,  # все permissions
}
