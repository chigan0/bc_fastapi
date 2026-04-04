from abc import ABC, ABCMeta, abstractmethod

class BaseCommandMeta(ABCMeta):
	registry = []
 
	def __new__(cls, name, bases, attrs):
		new_cls = super().__new__(cls, name, bases, attrs)
  
		if not attrs.get("__abstract__", False):
			cls.registry.append(new_cls())
   
		return new_cls
	
	
class BaseCommand(ABC, metaclass=BaseCommandMeta):
	__abstract__ = True
    
	@property
	@abstractmethod
	def name(self) -> str:
		""" Command name """
		...

	@property
	@abstractmethod
	def description(self) -> str:
		""" Command description """
		...
  
	@property
	@abstractmethod
	def command(self) -> str:
		"Callback command"
		...
 
	@abstractmethod
	async def run_command(self, data: dict) -> dict:
		pass

	@staticmethod
	def all_coomands() -> list["BaseCommand"]:
		return BaseCommandMeta.registry
