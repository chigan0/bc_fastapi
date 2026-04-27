from typing import Annotated

from fastapi import Depends

from .settings import AppSettings, get_app_settings

AppDep = Annotated[AppSettings, Depends(get_app_settings)]
