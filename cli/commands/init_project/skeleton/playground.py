import asyncio

from app.main import app 

async def main():
	async with app.router.lifespan_context(app):
		...


if __name__ == "__main__":
	asyncio.run(main())
