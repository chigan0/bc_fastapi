from abc import ABC

from bc_fastapi.common.enums import LabeledEnum


class DraftProvider(ABC):
	entity_type: str
	label: LabeledEnum

	def get_title(self, data: dict) -> str | None:
		return None

	def get_lookup_1(self, data: dict) -> str | None:
		return None

	def get_lookup_2(self, data: dict) -> str | None:
		return None

	def get_lookup_3(self, data: dict) -> str | None:
		return None

	def get_lookup_4(self, data: dict) -> str | None:
		return None

	def get_lookup_5(self, data: dict) -> str | None:
		return None


class DraftRegistry:
	_providers: dict[str, DraftProvider] = {}

	@classmethod
	def register(cls, provider: DraftProvider) -> None:
		cls._providers[provider.entity_type] = provider

	@classmethod
	def get(cls, entity_type: str) -> DraftProvider:
		provider = cls._providers.get(entity_type)
		if provider is None:
			raise KeyError(f"Draft provider '{entity_type}' not registered")
		return provider

	@classmethod
	def extract_meta(cls, entity_type: str, data: dict) -> dict:
		p = cls.get(entity_type)
		return {
			"title":    p.get_title(data),
			"lookup_1": p.get_lookup_1(data),
			"lookup_2": p.get_lookup_2(data),
			"lookup_3": p.get_lookup_3(data),
			"lookup_4": p.get_lookup_4(data),
			"lookup_5": p.get_lookup_5(data),
		}


def register(provider: DraftProvider) -> None:
	DraftRegistry.register(provider)
