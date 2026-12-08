from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from fastapi import FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, TypeAdapter


def _extract_params(dependant: Dependant, input_kwargs: dict[str, Any]) -> dict[str, Any]:
    extracted: dict[str, Any] = {}
    errors: list[Any] = []
    for param in dependant.query_params + dependant.path_params:
        if param.name in input_kwargs:
            raw_value = input_kwargs[param.name]
        elif not param.field_info.is_required():
            raw_value = param.default
        else:
            continue

        value, param_errors = param.validate(raw_value, {}, loc=(param.field_info.in_.value, param.alias))
        if param_errors:
            errors.extend(param_errors)
        else:
            extracted[param.name] = value

    if errors:
        raise RequestValidationError(errors)
    return extracted


def _resolve_dependant(
    dependant: Dependant,
    request: Any,
    overrides: dict[Any, Any],
    input_kwargs: dict[str, Any],
) -> dict[str, Any]:
    resolved: dict[str, Any] = {}
    for sub in dependant.dependencies:
        call = overrides.get(sub.call, sub.call)
        sub_kwargs = _resolve_dependant(sub, request, overrides, input_kwargs)
        sub_kwargs.update(_extract_params(sub, input_kwargs))
        if sub.request_param_name:
            sub_kwargs[sub.request_param_name] = request
        resolved[sub.name] = call(**sub_kwargs)
    return resolved


def _iter_api_routes(routes: Any) -> Any:
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router"):
            yield from _iter_api_routes(route.original_router.routes)


def call_route(app: FastAPI, method: str, path: str, **kwargs: Any) -> Any:
    """Invoca uma rota FastAPI de forma síncrona resolvendo `Depends`, `Query` e `response_model`.

    Evita abrir sockets/event loop de loopback em ambientes restritos mantendo validação real de DI,
    constraints de Query/Path e schemas Pydantic.
    """
    target: APIRoute | None = None
    for route in _iter_api_routes(app.routes):
        if route.path == path and method.upper() in route.methods:
            target = route
            break
    if target is None:
        raise AssertionError(f"Rota não encontrada: {method} {path}")

    fake_request = SimpleNamespace(app=app)
    dep_kwargs = _resolve_dependant(target.dependant, fake_request, app.dependency_overrides, kwargs)
    route_params = _extract_params(target.dependant, kwargs)

    # Encaminha body params (ex.: payload) sem duplicar chaves já resolvidas por Depends ou Query/Path
    consumed = set(dep_kwargs.keys()) | set(route_params.keys())
    sub_param_names = {
        p.name
        for sub in target.dependant.dependencies
        for p in (sub.query_params + sub.path_params)
    }
    extra_kwargs = {
        k: v for k, v in kwargs.items() if k not in consumed and k not in sub_param_names
    }

    result = target.endpoint(**dep_kwargs, **route_params, **extra_kwargs)

    if target.response_model is not None:
        validated = TypeAdapter(target.response_model).validate_python(result)
        if isinstance(validated, BaseModel):
            return validated.model_dump(mode="json")
        return validated
    return result
