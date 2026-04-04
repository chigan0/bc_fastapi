from bc_fastapi.common.crud import BaseCrudService
from .models import {{MODULE_NAME.capitalize}}Model
from .dto.api import {{MODULE_NAME.capitalize}}Create, {{MODULE_NAME.capitalize}}Update


class {{MODULE_NAME.capitalize}}Service(
    BaseCrudService[{{MODULE_NAME.capitalize}}Model, {{MODULE_NAME.capitalize}}Create, {{MODULE_NAME.capitalize}}Update]
):
    model = {{MODULE_NAME.capitalize}}Model
