"""Read operations out of a bundled OpenAPI spec.

This module only reads: it never sends a request. :class:`OPNsenseClient` uses it for
``list_endpoints``, ``describe_endpoint`` and the body check of ``call_endpoint``.

The reader accepts the specs as they are bundled: a ``null`` ``requestBody``, a ``$ref``
placed directly under the media type, and a server URL that already ends in ``/api``
(paths always carry the ``/api`` prefix, so the server URL is not used).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from jsonschema import ValidationError
from jsonschema.validators import validator_for

JSON_MEDIA_TYPE = "application/json"
_MAX_REF_DEPTH = 64


@dataclass(frozen=True)
class ParameterDescription:
    """One path or query parameter of an operation.

    Attributes:
        name: Parameter name.
        location: ``"path"`` or ``"query"``.
        required: Whether the spec marks it as required.
        schema: The parameter's schema with references resolved, or ``None``.
        description: The spec's description, or ``None``.
    """

    name: str
    location: str
    required: bool
    schema: dict[str, Any] | None
    description: str | None


@dataclass(frozen=True)
class EndpointDescription:
    """What a spec says about one endpoint and method.

    The dataclass is frozen, but the schema dictionaries are plain copies owned by the
    caller; changing them does not affect the cached spec.

    Attributes:
        path: The spec's path template, e.g. ``/api/firewall/alias/getItem/{uuid}``.
        method: Uppercase HTTP method.
        summary: The spec's summary, or ``None``.
        description: The spec's description, or ``None``.
        path_parameters: Path parameters in the order the spec lists them.
        query_parameters: Query parameters in the order the spec lists them.
        request_schema: JSON request body schema, or ``None`` if the operation has no body.
        response_schema: JSON schema of the ``200`` response, or ``None``.
    """

    path: str
    method: str
    summary: str | None
    description: str | None
    path_parameters: tuple[ParameterDescription, ...]
    query_parameters: tuple[ParameterDescription, ...]
    request_schema: dict[str, Any] | None
    response_schema: dict[str, Any] | None


@cache
def _load_document(spec_path: Path) -> dict[str, Any]:
    """Load a spec file once per process. Callers must not modify the result."""
    with spec_path.open(encoding="utf-8") as handle:
        document: dict[str, Any] = json.load(handle)
    return document


def _follow(document: dict[str, Any], ref: str) -> Any:
    """Return what a local ``#/...`` reference points at, or ``None`` if it points nowhere."""
    node: Any = document
    for raw in ref[2:].split("/"):
        key = raw.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return node


def _resolve(document: dict[str, Any], node: Any, active: tuple[str, ...] = ()) -> Any:
    """Copy ``node`` with every local ``$ref`` replaced by its target.

    A reference that is already being resolved higher up (a recursive schema), that
    points outside the document or nowhere, or that is nested deeper than a fixed limit
    stays as ``{"$ref": ...}``. Nothing is fetched. The result shares no containers with
    the document.
    """
    if isinstance(node, list):
        return [_resolve(document, item, active) for item in node]
    if not isinstance(node, dict):
        return node
    ref = node.get("$ref")
    if not isinstance(ref, str):
        return {key: _resolve(document, value, active) for key, value in node.items()}
    target = _follow(document, ref) if ref.startswith("#/") else None
    if target is None or ref in active or len(active) >= _MAX_REF_DEPTH:
        return {"$ref": ref}
    resolved = _resolve(document, target, (*active, ref))
    siblings = {k: _resolve(document, v, active) for k, v in node.items() if k != "$ref"}
    if siblings and isinstance(resolved, dict):
        return {**resolved, **siblings}
    return resolved


def _json_schema(document: dict[str, Any], container: Any) -> Any:
    """Return the unresolved JSON schema of a request body or response, or ``None``.

    The schema is normally under ``content/application/json/schema``; a ``$ref`` placed
    directly under the media type is read as the schema itself.
    """
    if isinstance(container, dict) and "$ref" in container:
        container = (
            _follow(document, container["$ref"]) if container["$ref"].startswith("#/") else None
        )
    if not isinstance(container, dict):
        return None
    media = container.get("content", {}).get(JSON_MEDIA_TYPE)
    if not isinstance(media, dict):
        return None
    if "schema" in media:
        return media["schema"] or None
    if "$ref" in media:
        return {"$ref": media["$ref"]}
    return None


def _operation(spec_path: Path, path: str, method: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return ``(document, operation)`` for an exact spec path and method."""
    document = _load_document(spec_path)
    operation = document.get("paths", {}).get(path, {}).get(method.lower())
    if not isinstance(operation, dict):
        raise KeyError(f"{method.upper()} {path} is not in {spec_path.name}")
    return document, operation


def _parameters(
    document: dict[str, Any], operation: dict[str, Any], path_item: dict[str, Any]
) -> list[ParameterDescription]:
    """Collect the parameters of an operation, with path-level ones first."""
    raw: list[Any] = [*(path_item.get("parameters") or []), *(operation.get("parameters") or [])]
    found: list[ParameterDescription] = []
    for entry in raw:
        item = _resolve(document, entry)
        if not isinstance(item, dict) or item.get("in") not in {"path", "query"}:
            continue
        schema = item.get("schema")
        found.append(
            ParameterDescription(
                name=str(item.get("name", "")),
                location=item["in"],
                required=bool(item.get("required", item["in"] == "path")),
                schema=schema if isinstance(schema, dict) else None,
                description=item.get("description"),
            )
        )
    return found


def describe_operation(spec_path: Path, path: str, method: str) -> EndpointDescription:
    """Describe one operation of a spec.

    Args:
        spec_path: Spec file.
        path: Exact spec path template.
        method: HTTP method, any case.

    Returns:
        The description.

    Raises:
        KeyError: If the spec has no such path and method.
    """
    document, operation = _operation(spec_path, path, method)
    path_item = document["paths"][path]
    parameters = _parameters(document, operation, path_item)
    request = _json_schema(document, operation.get("requestBody"))
    response = _json_schema(document, (operation.get("responses") or {}).get("200"))
    return EndpointDescription(
        path=path,
        method=method.upper(),
        summary=operation.get("summary"),
        description=operation.get("description"),
        path_parameters=tuple(p for p in parameters if p.location == "path"),
        query_parameters=tuple(p for p in parameters if p.location == "query"),
        request_schema=_resolve(document, request) if request else None,
        response_schema=_resolve(document, response) if response else None,
    )


def list_operations(spec_path: Path) -> list[tuple[str, str, str]]:
    """List ``(path, METHOD, summary)`` for every operation in a spec.

    The summary falls back to the first sentence of the description, then to ``""``.
    """
    items: list[tuple[str, str, str]] = []
    for path, path_item in _load_document(spec_path).get("paths", {}).items():
        for method, operation in path_item.items():
            if not isinstance(operation, dict):
                continue
            summary = operation.get("summary") or ""
            if not summary:
                description = operation.get("description")
                if isinstance(description, str):
                    summary = description.split(".")[0]
            items.append((path, method.upper(), summary))
    return items


def check_body(spec_path: Path, path: str, method: str, body: Any) -> None:
    """Check a request body against the operation's JSON schema.

    Nothing is checked if the operation declares no JSON body. The spec's components
    travel with the schema so that recursive references resolve. The error message names
    the location and the failed keyword but never repeats values from the body.

    Args:
        spec_path: Spec file.
        path: Exact spec path template.
        method: HTTP method, any case.
        body: The JSON-serialisable body.

    Raises:
        KeyError: If the spec has no such path and method.
        ValueError: If the body does not match the schema.
    """
    document, operation = _operation(spec_path, path, method)
    schema = _json_schema(document, operation.get("requestBody"))
    if not isinstance(schema, dict):
        return
    components = document.get("components")
    if components is not None:
        schema = {**schema, "components": components}
    validator = validator_for(schema)(schema)
    error: ValidationError | None = next(iter(validator.iter_errors(body)), None)
    if error is None:
        return
    where = ".".join(str(part) for part in error.absolute_path) or "the body"
    raise ValueError(
        f"Request body does not match the schema of {method.upper()} {path} at {where}: "
        f"failed the {error.validator!r} check"
    )
