import base64

import httpx
from cryptography.hazmat.primitives.asymmetric.ec import EllipticCurvePublicNumbers, SECP256R1
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def _b64url_to_int(s: str) -> int:
	s += "=" * (4 - len(s) % 4)
	return int.from_bytes(base64.urlsafe_b64decode(s), "big")


def jwk_to_pem(jwk: dict) -> str:
	numbers = EllipticCurvePublicNumbers(
		x=_b64url_to_int(jwk["x"]),
		y=_b64url_to_int(jwk["y"]),
		curve=SECP256R1(),
	)
	public_key = numbers.public_key()
	return public_key.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo).decode()


async def fetch_public_key_pem(jwks_url: str, alg: str = "ES256") -> str:
	async with httpx.AsyncClient(timeout=10) as client:
		resp = await client.get(jwks_url)
		resp.raise_for_status()
		keys = resp.json()["keys"]

	for jwk in keys:
		if jwk.get("alg") == alg or (jwk.get("kty") == "EC" and not jwk.get("alg")):
			return jwk_to_pem(jwk)

	raise RuntimeError(f"No suitable {alg} key found in JWKS at {jwks_url}")
