from passlib.context import CryptContext

pwd_context = CryptContext(
	schemes=["argon2"], 
	deprecated="auto", 
	bcrypt__rounds=14
)

def hash_password(password: str) -> str:
	return pwd_context.hash(password)

def verify_password(plain: str, hashed: str) -> bool:
	return pwd_context.verify(plain, hashed)