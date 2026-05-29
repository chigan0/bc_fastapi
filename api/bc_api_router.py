from __future__ import annotations

import inspect
from typing import Any, Callable, get_type_hints

from fastapi import APIRouter
from fastapi import params as fastapi_params
from pydantic import BaseModel, TypeAdapter

from bc_fastapi.common.rate_limit import StatusBlockConfig, make_status_block_route


def _detect_body(func: Callable) -> type[BaseModel] | None:
    try:
        hints = get_type_hints(func)
    except Exception:
        return None

    for name, param in inspect.signature(func).parameters.items():
        if isinstance(param.default, fastapi_params.Depends):
            continue
        ann = hints.get(name, inspect.Parameter.empty)
        if ann is inspect.Parameter.empty:
            continue
        if isinstance(ann, type) and issubclass(ann, BaseModel):
            return ann
    return None


def _build_method_schema(
    func: Callable,
    response_model: Any = None,
    query: type[BaseModel] | None = None,
    headers: type[BaseModel] | None = None,
    filter_class=None,
) -> dict:
    schema: dict = {}
    body = _detect_body(func)

    if body:
        schema["request"] = body.model_json_schema()

    if query:
        schema["query"] = query.model_json_schema()

    if headers:
        schema["headers"] = headers.model_json_schema()

    if filter_class is not None:
        schema["filters"] = filter_class.options_schema()

    if response_model is not None:
        try:
            schema["response"] = TypeAdapter(response_model).json_schema()
        except Exception:
            pass
        
    return schema


class BCApiRouter(APIRouter):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._schema_map: dict[str, dict] = {}

    def _register_options(self, path: str, method: str, schema: dict) -> None:
        if not schema:
            return

        if path not in self._schema_map:
            self._schema_map[path] = {}

        self._schema_map[path][method.upper()] = schema

        already = any(
            getattr(r, "path", None) == path and "OPTIONS" in getattr(r, "methods", set())
            for r in self.routes
        )
        if already:
            return

        _map = self._schema_map
        _path = path

        async def _handler() -> dict:
            return _map[_path]

        super().add_api_route(path, _handler, methods=["OPTIONS"], include_in_schema=False)

    def _wrap(self, method: str, path: str, query, headers, filter_class, **kwargs) -> Callable:
        response_model = kwargs.get("response_model")

        status_blocks: list[StatusBlockConfig] | None = kwargs.pop("status_blocks", None)
        if status_blocks:
            kwargs["route_class_override"] = make_status_block_route(status_blocks)

        _super = super()

        def decorator(func: Callable) -> Callable:
            _super.add_api_route(path, func, methods=[method.upper()], **kwargs)
            schema = _build_method_schema(func, response_model, query, headers, filter_class)
            self._register_options(path, method, schema)
            return func

        return decorator

    def get(self, path: str, *, query: type[BaseModel] | None = None, headers: type[BaseModel] | None = None, filter_class=None, **kwargs):
        return self._wrap("get", path, query, headers, filter_class, **kwargs)

    def post(self, path: str, *, query: type[BaseModel] | None = None, headers: type[BaseModel] | None = None, filter_class=None, **kwargs):
        return self._wrap("post", path, query, headers, filter_class, **kwargs)

    def put(self, path: str, *, query: type[BaseModel] | None = None, headers: type[BaseModel] | None = None, filter_class=None, **kwargs):
        return self._wrap("put", path, query, headers, filter_class, **kwargs)

    def patch(self, path: str, *, query: type[BaseModel] | None = None, headers: type[BaseModel] | None = None, filter_class=None, **kwargs):
        return self._wrap("patch", path, query, headers, filter_class, **kwargs)

    def delete(self, path: str, *, query: type[BaseModel] | None = None, headers: type[BaseModel] | None = None, filter_class=None, **kwargs):
        return self._wrap("delete", path, query, headers, filter_class, **kwargs)
