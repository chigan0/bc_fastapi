from typing import Optional

from starlette import status
from fastapi import APIRouter, Depends, HTTPException

from bc_fastapi.core.settings import get_settings
from bc_fastapi.api.di import auth_manager
from bc_fastapi.api.deps import current_user
from ..services import AuthService, ApiKeysService
from ..dto import (
	APIKeyCreate, 
	APIKeyCreateResponse, 
	GrantType, 
	TokenRequest,
	APIKeyToken,
)

oauth_settings = get_settings().oauth
router = APIRouter(
	prefix="/service",
	tags=["API Service"]
)

@router.post("/api-key/", response_model=APIKeyCreateResponse)
async def create_api_key(
	api_key_data: APIKeyCreate,
	user = current_user,
	service: ApiKeysService = Depends(ApiKeysService),
	auth_service: AuthService = Depends(AuthService),
):	
	user = await auth_service.get_user(user["sub"])
	return await service.create_api_key(user, api_key_data)


@router.post("/token/", response_model=APIKeyToken, tags=["OAuth2"])
async def issue_token(
    data: TokenRequest, 
    service: ApiKeysService = Depends(ApiKeysService)
):
	api_key: Optional[dict] = None
	
	if data.grant_type == GrantType.CLIENT_CREDENTIALS:
		if not data.client_id or not data.client_secret:
			raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="client_id and client_secret are required")

		api_key = await service.authenticate_service(data.client_id, data.client_secret)

	elif data.grant_type == GrantType.REFRESH_TOKEN and data.access_token:
		payload = auth_manager.validate_service_token(data.access_token)
		api_key = await service.refresh_token(payload["client_id"], payload["sub"])
		
	else:
		raise HTTPException(
			status_code=status.HTTP_400_BAD_REQUEST,
			detail="Unsupported grant type or missing required parameters"
		)

	return APIKeyToken(
		expires_in=oauth_settings.access_expire.seconds,
		access_token=auth_manager.create_service_token(
			sub=api_key.uuid,
			expires_delta=oauth_settings.access_expire,
			client_id=api_key.client_id,
	))


# @router.get("/projects", response_model=ListResponse)
# async def projects_list(
# 	filter_query: Annotated[ProjectFilterQuery, Query()],
# 	current_service = current_service,
# 	service: ProjectService = Depends(ProjectService)
# ):
# 	project_list = await service.project_list(filter_query)
# 	return ListResponse(data=project_list, meta=PaginationMeta(total_items=len(project_list)))


# @router.get("/projects/layouts", response_model=ListResponse)
# async def layouts_list(
# 	filter_query: Annotated[LayoutFilterQuery, Query()],
# 	current_service = current_service,
# 	service: ProjectService = Depends(ProjectService)
# ):
# 	current_page, total_items, total_pages, layouts_list = await service.layouts_list(filter_query)
# 	return ListResponse(
# 		data=layouts_list, 
# 		meta=PaginationMeta(total_items=total_items, current_page=current_page, total_pages=total_pages)
# 	)


# @router.get("/projects/{project_uuid}", response_model=ProjectResponseDto)
# async def project_details(project_uuid: UUID, _ = current_service, service: ProjectService = Depends(ProjectService)):
# 	project = await service.project_by_uuid(project_uuid)
 
# 	if not project:
# 		raise HTTPException(status_code=404, detail="Project not found")
 
# 	return service.get_project_response_dto(project)


# @router.get("/projects/layouts/{layout_uuid}", response_model=LayoutResponseDto)
# async def layout_details(layout_uuid: UUID, _ = current_service, service: ProjectService = Depends(ProjectService)):
# 	layout = await service.layout_by_uuid(layout_uuid)
 
# 	if not layout:
# 		raise HTTPException(status_code=404, detail="Layout not found")
 
# 	return service.get_layout_response_dto(layout)


# @router.post("/projects/layouts/book", status_code=status.HTTP_200_OK)
# async def book_layout(
# 	booking_data: ReservationRequest, 
# 	background_tasks: BackgroundTasks,
# 	_ = current_service, 
# 	service: ReservationService = Depends(ReservationService)
# ):
# 	new_task = await service.create_bg_task(booking_data)
	
# 	background_tasks.add_task(run_booking_task, new_task.id, booking_data)
# 	return BookingTaskCreatedResponse(
#      	task_id=new_task.uuid, 
#     	status=TaskStatus.PENDING,
# 		created_at=new_task.created_at
# 	)
 
 
# @router.get("/projects/layouts/book/status/{task_id}")
# async def get_booking_status(
# 	task_id: UUID,
# 	_ = current_service, 
# 	service: ReservationService = Depends(ReservationService)
# ):
# 	task = await service.get_task_by_uuid(task_id)
 
# 	if not task:
# 		raise HTTPException(status_code=404, detail="Task not found")


# 	return BookingStatusResponse(
# 		task_id=task.uuid,
# 		status=task.status,
# 		created_at=task.created_at,
# 		result=task.result
# 	)
 

# @router.post("/projects/layouts/unbook", status_code=status.HTTP_204_NO_CONTENT)
# async def unbook_layout(
# 	unbook_data: ReservationRemovalRequest, 
# 	_ = current_service, 
# 	service: ReservationService = Depends(ReservationService)
# ):
# 	body, status = await service.unbook_layout(unbook_data)
# 	return JSONResponse(content=body, status_code=status)


