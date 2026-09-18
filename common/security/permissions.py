from bc_fastapi.core.settings import get_settings

SEPARATOR = ":"
WILDCARD = "*"


def permission_matches(
	required: str, granted: set[str], wildcard_enabled: bool
) -> bool:
	""" "module:action" матчит "module:action" точно, либо "module:*" — если wildcard включён в настройках."""
	if required in granted:
		return True

	if not wildcard_enabled:
		return False

	prefix = required.split(SEPARATOR, 1)[0]
	return f"{prefix}{SEPARATOR}{WILDCARD}" in granted


def granted_permissions(token_payload: dict) -> tuple[set[str], bool]:
	"""Набор permissions из токена + флаг wildcard из настроек — общая пара для всех проверок."""
	return set(
		token_payload.get("permissions", [])
	), get_settings().permissions.wildcard_enabled


def superuser_permissions(all_names) -> list[str]:
	"""Права "видит всё": джокер на каждый префикс среди all_names, если wildcard
	включён в настройках. Если выключен — деградирует до всех прав поштучно,
	иначе суперюзер с wildcard_enabled=False остался бы без единого права."""
	names = list(all_names)

	if not get_settings().permissions.wildcard_enabled:
		return names

	prefixes = sorted({n.split(SEPARATOR, 1)[0] for n in names})
	return [f"{p}{SEPARATOR}{WILDCARD}" for p in prefixes]
