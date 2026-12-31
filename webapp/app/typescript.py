"""The types of the API for the frontend, made from the schema that FastAPI knows anyway. bin/types
writes them. This knows what the routes use so far, and stops at everything else."""

import json

from fastapi.openapi.utils import get_openapi

from app.config import ROOT_DIR
from app.main import ROUTERS

FILE = ROOT_DIR / "frontend" / "src" / "api" / "schema.ts"
HEADER = "// Made by bin/types from the routes of the webapp. Do not edit it by hand."
JSON = "application/json"
PRIMITIVES = {
    "string": "string",
    "integer": "number",
    "number": "number",
    "boolean": "boolean",
    "null": "null",
}


def _type(schema: dict) -> str:
    if "$ref" in schema:
        return schema["$ref"].rpartition("/")[2]
    if "enum" in schema:
        return " | ".join(json.dumps(value) for value in schema["enum"])
    if "anyOf" in schema:
        return " | ".join(_type(option) for option in schema["anyOf"])
    if schema["type"] == "array":
        item = _type(schema["items"])
        return f"({item})[]" if " | " in item else f"{item}[]"
    if schema["type"] == "object":
        return f"Record<string, {_type(schema['additionalProperties'])}>"
    return PRIMITIVES[schema["type"]]


def _interface(name: str, schema: dict) -> str:
    required = schema.get("required", ())
    fields = [
        f"  {field}{'' if field in required else '?'}: {_type(value)};"
        for field, value in schema["properties"].items()
    ]
    return "\n".join([f"export interface {name} {{", *fields, "}"])


def _route(method: str, path: str, operation: dict) -> str:
    fields = [
        f"{parameter['name']}: {_type(parameter['schema'])}"
        for parameter in operation.get("parameters", ())
    ]
    body = operation.get("requestBody")
    answer = operation["responses"]["200"]["content"][JSON]["schema"]
    parts = [
        f"path: {{ {'; '.join(fields)} }}" if fields else "path: undefined",
        f"body: {_type(body['content'][JSON]['schema']) if body else 'undefined'}",
        f"answer: {_type(answer)}",
    ]
    return f'  "{method.upper()} {path}": {{ {"; ".join(parts)} }};'


def written() -> str:
    routes = [route for router in ROUTERS for route in router.routes]
    schema = get_openapi(title="contentgun-webapp", version="1", routes=routes)
    models = {
        name: model
        for name, model in schema["components"]["schemas"].items()
        if name not in ("HTTPValidationError", "ValidationError")
    }
    lines = [
        _route(method, path, operation)
        for path, methods in schema["paths"].items()
        for method, operation in methods.items()
    ]
    parts = [HEADER, *(_interface(name, model) for name, model in models.items())]
    parts.append("\n".join(["export interface Routes {", *lines, "}"]))
    return "\n\n".join(parts) + "\n"


if __name__ == "__main__":
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(written(), encoding="utf-8")
