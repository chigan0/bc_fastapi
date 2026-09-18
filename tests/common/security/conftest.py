import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from bc_fastapi.common.security.registry import PermissionRegistry


def generate_ec_keypair() -> tuple[str, str]:
	"""(private_pem, public_pem) — свежая пара ES256-ключей для тестов JWT."""
	private_key = ec.generate_private_key(ec.SECP256R1())
	private_pem = private_key.private_bytes(
		encoding=serialization.Encoding.PEM,
		format=serialization.PrivateFormat.PKCS8,
		encryption_algorithm=serialization.NoEncryption(),
	).decode()
	public_pem = (
		private_key.public_key()
		.public_bytes(
			encoding=serialization.Encoding.PEM,
			format=serialization.PublicFormat.SubjectPublicKeyInfo,
		)
		.decode()
	)
	return private_pem, public_pem


@pytest.fixture
def keypair() -> tuple[str, str]:
	return generate_ec_keypair()


@pytest.fixture(autouse=True)
def reset_permission_registry():
	"""Изолирует PermissionRegistry (глобальный singleton) между тестами этого пакета —
	autouse, чтобы каждый новый файл в tests/common/security/ получал это бесплатно."""
	permissions_snapshot = {
		g: set(p) for g, p in PermissionRegistry._permissions.items()
	}
	index_snapshot = dict(PermissionRegistry._index)
	yield
	PermissionRegistry._permissions.clear()
	PermissionRegistry._permissions.update(permissions_snapshot)
	PermissionRegistry._index.clear()
	PermissionRegistry._index.update(index_snapshot)
