from starlette import status
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from starlette.responses import RedirectResponse

from bc_fastapi.api.di import auth_manager, auth_code_registry
from bc_fastapi.core.settings import get_settings
from bc_fastapi.modules.iam.services import IamService
from ..services import AuthService, SSOService
from ..dto import LoginRequest, Token, ExchangeCodeRequest

router = APIRouter(
	prefix="/auth",
	tags=["Authentication"]
)

def set_token_cookie(response: Response, token: str):
	settings = get_settings()
	cookie = settings.cookie
	response.set_cookie(
		key="refresh_token",
		value=token,
		httponly=cookie.httponly,
		samesite=cookie.samesite,
		path=cookie.path,
		domain=cookie.domain,
		secure=cookie.secure,
		max_age=int(settings.oauth.refresh_expire.total_seconds()),
	)


async def issue_tokens(
	response: Response, 
	user, 
	auth_service: AuthService, 
	iam_service: IamService
) -> str:
	if user.is_blocked:
		raise HTTPException(
			status_code=status.HTTP_403_FORBIDDEN,
			detail="Account is blocked",
		)

	await auth_service.touch_activity(user)

	permissions = await iam_service.get_user_permissions(user.id)

	access_token = auth_manager.create_access_token(
		sub=str(user.uuid),
		username=user.username,
		email=user.email,
		is_superuser=user.is_superuser,
		permissions=permissions,
	)
	set_token_cookie(response, auth_manager.create_refresh_token(sub=str(user.uuid)))
	return access_token


@router.post("/login/", response_model=Token)
async def login(
	response: Response,
	auth_data: LoginRequest,
	auth_service: AuthService = Depends(),
	iam_service: IamService = Depends(),
):
	user = await auth_service.authenticate_user(auth_data)

	if not user:
		raise HTTPException(
			status_code=status.HTTP_401_UNAUTHORIZED,
			detail="Incorrect login address or password",
		)

	access_token = await issue_tokens(response, user, auth_service, iam_service)
	return {"access_token": access_token}


@router.post("/refresh/", response_model=Token)
async def refresh_token(
	response: Response,
	current_user: dict = Depends(auth_manager.require_refresh),
	auth_service: AuthService = Depends(),
	iam_service: IamService = Depends(),
):
	user = await auth_service.get_user(current_user["sub"], auto_except=False)

	if not user:
		raise HTTPException(
			status_code=status.HTTP_401_UNAUTHORIZED,
			detail="User not found",
		)

	access_token = await issue_tokens(response, user, auth_service, iam_service)
	return {"access_token": access_token}


@router.get("/microsoft/authorize/")
async def microsoft_authorize(sso_service: SSOService = Depends()):
	return { "authorization_url": sso_service.get_authorization_url() }


@router.get("/microsoft/callback/")
async def microsoft_callback(
	response: Response,
	code: str = Query(None),
	state: str = Query(None),
	error: str = Query(None),
	sso_service: SSOService = Depends(),
	auth_service: AuthService = Depends(),
	iam_service: IamService = Depends(),
):
	ms_config = get_settings().microsoft

	if error:
		return RedirectResponse(url=f"{ms_config.frontend_url}{ms_config.error_path}?error={error}")

	if not code or not state:
		raise HTTPException(status_code=400, detail="Missing required parameters")

	if not sso_service.validate_state(state):
		raise HTTPException(status_code=400, detail="Invalid state")

	try:
		token_data = await sso_service.exchange_code(code)

	except RuntimeError:
		raise HTTPException(status_code=502, detail="Failed to exchange code with Microsoft")

	try:
		profile = await sso_service.get_profile(token_data["access_token"])
		
	except RuntimeError:
		raise HTTPException(status_code=502, detail="Failed to fetch Microsoft profile")

	user = await sso_service.authenticate_or_register(profile, token_data["access_token"])
	exchange_code = auth_code_registry.issue(payload=str(user.uuid))

	return RedirectResponse(
		url=f"{ms_config.frontend_url}{ms_config.success_path}?code={exchange_code}"
	)


@router.post("/exchange/", response_model=Token)
async def exchange_code(
	response: Response,
	body: ExchangeCodeRequest,
	auth_service: AuthService = Depends(),
	iam_service: IamService = Depends(),
):
	user_uuid = auth_code_registry.consume(body.code)

	if user_uuid is None:
		raise HTTPException(
			status_code=status.HTTP_400_BAD_REQUEST,
			detail="Invalid or expired code",
		)

	user = await auth_service.get_user(user_uuid, auto_except=False)

	if not user:
		raise HTTPException(
			status_code=status.HTTP_401_UNAUTHORIZED,
			detail="User not found",
		)

	access_token = await issue_tokens(response, user, auth_service, iam_service)
	return {"access_token": access_token}