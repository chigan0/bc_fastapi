from bc_fastapi.api.bc_router import BCRouter
from bc_fastapi.common.crud import CrudRouter
from .services import {{MODULE_NAME.capitalize}}Service
from .dto.api import {{MODULE_NAME.capitalize}}Create, {{MODULE_NAME.capitalize}}Update, {{MODULE_NAME.capitalize}}Public


class {{MODULE_NAME.capitalize}}Router(CrudRouter):
    prefix          = "/{{MODULE_NAME}}"
    tags            = ["{{MODULE_NAME.capitalize}}"]
    service_class   = {{MODULE_NAME.capitalize}}Service
    create_schema   = {{MODULE_NAME.capitalize}}Create
    update_schema   = {{MODULE_NAME.capitalize}}Update
    response_schema = {{MODULE_NAME.capitalize}}Public


module_router = BCRouter()
module_router.include_router({{MODULE_NAME.capitalize}}Router().build())
