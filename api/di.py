from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime, timezone, timedelta
from typing import AsyncGenerator, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from bc_fastapi.modules.auth.dto import AccessTokenPayload
from bc_fastapi.common.security import AuthManager
from bc_fastapi.infrastructure.http.entra import EntraIDClient
from bc_fastapi.infrastructure.code_registry import CodeRegistry
from bc_fastapi.infrastructure.llm.openai import AzureTextModel, OpenAITextModel, OpenAiModelEnum, LLMConfig
from bc_fastapi.infrastructure.storage import LocalStorage, FileStorage
from bc_fastapi.core.settings import get_settings
from bc_fastapi.core.database import async_session_factory


settings = get_settings()
TZ_ALMATY = timezone(timedelta(hours=5))
auth_manager = AuthManager[AccessTokenPayload]()
product_name = settings.product
project_name = settings.project_name

ms_config = settings.microsoft
entra_client = EntraIDClient(
	client_id=ms_config.client_id,
	client_secret=ms_config.client_secret.get_secret_value(),
	tenant_id=ms_config.tenant_id,
	redirect_uri=ms_config.redirect_uri,
)

auth_code_registry = CodeRegistry(ttl=60)

# Единственный инстанс хранилища для всего приложения
storage: FileStorage = LocalStorage(
    base_dir=settings.media_path,
    base_url=settings.media_url,
)


def get_now() -> datetime:
	"""Возвращает текущее время по Алматы (UTC+5)."""
	return datetime.now(TZ_ALMATY)


def get_azure_text(
	model_name: OpenAiModelEnum,
	config: Optional[LLMConfig] = None,
) -> AzureTextModel:
	if config is None:
		config = LLMConfig(model_name=model_name)
	else:
		config = replace(config, model_name=model_name)
	return AzureTextModel(config)


def get_openai_text(
	model_name: OpenAiModelEnum,
	config: Optional[LLMConfig] = None,
) -> OpenAITextModel:
	if config is None:
		config = LLMConfig(model_name=model_name)
	else:
		config = replace(config, model_name=model_name)
	return OpenAITextModel(config)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
	async with async_session_factory() as session:
		try:
			yield session
		except Exception:
			await session.rollback()
			raise

