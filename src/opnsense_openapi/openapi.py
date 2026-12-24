"""Wrapper for openapi based API."""

import json
import logging
from typing import (
    Any,
    Literal,
    TypedDict,
    cast,
)
from urllib.parse import urlencode, urlparse

import httpx
from jsonschema import ValidationError, validate

from opnsense_openapi.utils import encode_path_segment


class EndpointInfo(TypedDict):
    """Information about an API endpoint."""

    path: str
    method: str
    summary: str | None


class ParameterInfo(TypedDict, total=False):
    """Information about an API parameter.

    Note: 'in_field' is used to avoid Python keyword conflict with 'in'.
    """

    name: str | None
    in_field: str | None  # Renamed from 'in'
    type: str | None
    required: bool
    description: str | None
    enum: list[Any] | None
    format: str | None


class SuggestedParameters(TypedDict):
    """Complete parameter information for an endpoint."""

    path: str
    method: str
    summary: str | None
    path_params: list[ParameterInfo]
    query_params: list[ParameterInfo]
    headers: dict[str, str]
    body_sample: Any


class FieldInfo(TypedDict):
    """Information about a schema field."""

    type: str
    required: bool
    description: str | None
    enum: list[Any] | None


class SchemaDescription(TypedDict):
    """Human-readable schema description."""

    type: str
    fields: dict[str, FieldInfo]
    sample: Any


class APIWrapper:
    """Tiny OpenAPI wrapper client for path/param discovery + calling endpoints."""

    # Constants
    CONTENT_TYPE_JSON: Literal["application/json"] = "application/json"

    def __init__(
        self,
        api_json_file: str,
        base_url: str,
        auth_header: dict[str, str] | None = None,
        api_key: str | None = None,
        api_secret: str | None = None,
        timeout: float = 30.0,
        session: httpx.Client | None = None,
        base_api_path: str = "",
        verify_ssl: bool = False,
    ) -> None:
        """Initialize the APIWrapper client.

        Args:
            api_json_file: The API JSON file to parse
            base_url: The base URL for the API
            auth_header: The auth header to use (alternative to api_key/api_secret)
            api_key: OPNsense API key for basic auth
            api_secret: OPNsense API secret for basic auth
            timeout: The timeout value in seconds
            session: An already existing httpx.Client session to use
            base_api_path: The base path of all API paths
            verify_ssl: Whether to verify SSL certificates (default False for
                        self-signed certs)
        """
        # Load the API spec
        with open(api_json_file, encoding="utf-8") as f:
            self.api_spec: dict[str, Any] = json.load(f)

        self.base_api_path = base_api_path
        if not base_api_path:
            # Try OpenAPI 2.0 basePath
            if "basePath" in self.api_spec:
                self.base_api_path = self.api_spec["basePath"]
            # Try OpenAPI 3.0 servers array
            elif self.api_spec.get("servers"):
                server_url = self.api_spec["servers"][0].get("url", "")
                # Extract path portion from server URL (e.g., "https://{host}/api"
                # -> "/api")
                if "/" in server_url:
                    parsed = urlparse(server_url)
                    if parsed.path:
                        self.base_api_path = parsed.path

        # Networking defaults
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.verify_ssl = verify_ssl
        self.session = session or httpx.Client(verify=verify_ssl)

        # Set up authentication
        if api_key and api_secret:
            self.session.auth = (api_key, api_secret)
        elif auth_header:
            self.session.headers.update(auth_header)

        # Default headers (can be extended per request)
        self.session.headers.update({"Content-Type": self.CONTENT_TYPE_JSON})

        # Cache for operation lookups
        self._operation_cache: dict[tuple[str, str], dict[str, Any]] = {}

    # -------------------------- Internal helpers ---------------------------

    def _get_operation(self, api_path: str, method: str) -> dict[str, Any]:
        """Get the operation for an API path (cached)."""
        method = method.lower()
        cache_key: tuple[str, str] = (api_path, method)

        if cache_key in self._operation_cache:
            return self._operation_cache[cache_key]

        if api_path not in self.api_spec["paths"]:
            available_paths: list[str] = list(self.api_spec["paths"].keys())
            raise KeyError(
                f"Path not found in API spec: {api_path}. "
                f"Available paths: {', '.join(available_paths[:5])}"
                + (f" ... ({len(available_paths) - 5} more)" if len(available_paths) > 5 else "")
            )
        path_item: dict[str, Any] = self.api_spec["paths"][api_path]
        if method not in path_item:
            available_methods: list[str] = [m.upper() for m in path_item]
            raise KeyError(
                f"Method '{method.upper()}' not found for path: {api_path}. "
                f"Available methods: {', '.join(available_methods)}"
            )
        operation: dict[str, Any] = path_item[method]

        self._operation_cache[cache_key] = operation
        return operation

    def _resolve_ref(self, ref: str) -> dict[str, Any]:
        """Resolve refs like '#/components/schemas/SomeSchema' against the api_spec."""
        if not ref.startswith("#"):
            return {}

        keys: list[str] = ref.split("/")[1:]  # Skip the # at the beginning

        resolved_ref: dict[str, Any] = self.api_spec
        for key in keys:
            resolved_ref = resolved_ref[key]
        return resolved_ref

    def _resolve_refs(self, schema: Any) -> Any:
        """Deep-resolve $ref in the provided schema dict/list/primitive."""
        if isinstance(schema, dict):
            if "$ref" in schema:
                target: dict[str, Any] = self._resolve_ref(schema["$ref"])
                return self._resolve_refs(target)
            return {k: self._resolve_refs(v) for k, v in schema.items()}
        if isinstance(schema, list):
            return [self._resolve_refs(item) for item in schema]
        return schema

    def _format_path(self, path_template: str, path_params: dict[str, Any] | None) -> str:
        """Replace placeholders like {id} with values, each sent as one encoded path segment."""
        base: str = self.base_api_path.rstrip("/")
        # Specs written before the server URL dropped its "/api" suffix repeat the prefix in
        # every path; request it once.
        if base and (path_template == base or path_template.startswith(f"{base}/")):
            base = ""
        path: str = f"{base}{path_template}"
        if path_params:
            for k, v in path_params.items():
                path = path.replace(f"{{{k}}}", encode_path_segment(v, f"path parameter {k!r}"))
        return path

    def _extract_parameters(
        self, path_template: str, method: str
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Return (path_params, query_params) lists from the spec entry."""
        op: dict[str, Any] = self._get_operation(path_template, method)
        params: list[dict[str, Any]] = op.get("parameters", []) or []
        path_params: list[dict[str, Any]] = [p for p in params if p.get("in") == "path"]
        query_params: list[dict[str, Any]] = [p for p in params if p.get("in") == "query"]
        return path_params, query_params

    def _get_request_schema(self, path_template: str, method: str) -> dict[str, Any] | None:
        """Return the resolved JSON Schema dict for the request body if present."""
        op: dict[str, Any] = self._get_operation(path_template, method)
        request_body: dict[str, Any] = op.get("requestBody") or {}
        content: dict[str, Any] = request_body.get("content", {}).get(self.CONTENT_TYPE_JSON, {})
        schema: dict[str, Any] | None = content.get("schema")
        if not schema:
            return None
        return cast(dict[str, Any], self._resolve_refs(schema))

    def _build_sample_from_schema(self, schema: dict[str, Any]) -> Any:
        """Heuristic sample generator for a JSON Schema object."""
        t: str | None = schema.get("type")
        if not t and "oneOf" in schema:
            return self._build_sample_from_schema(schema["oneOf"][0])
        if t == "object" or ("properties" in schema):
            props: dict[str, Any] = schema.get("properties", {})
            sample: dict[str, Any] = {}
            for name, sub in props.items():
                sub = self._resolve_refs(sub)
                subtype: str | None = sub.get("type")
                enum: list[Any] | None = sub.get("enum")
                if enum:
                    value: Any = enum[0]
                elif subtype == "string" or subtype is None:
                    value = f"<{name}>"
                elif subtype == "integer":
                    value = 0
                elif subtype == "number":
                    value = 0.0
                elif subtype == "boolean":
                    value = False
                elif subtype == "array":
                    value = [self._build_sample_from_schema(sub.get("items", {}))]
                elif subtype == "object":
                    value = self._build_sample_from_schema(sub)
                else:
                    value = None
                sample[name] = value
            return sample
        if t == "array":
            return [self._build_sample_from_schema(schema.get("items", {}))]
        if t == "string":
            return "<string>"
        if t == "integer":
            return 0
        if t == "number":
            return 0.0
        if t == "boolean":
            return False
        # Default fallback:
        return {}

    def _describe_schema(self, schema: dict[str, Any]) -> SchemaDescription:
        """Convert a JSON Schema into a human-readable description."""
        props: dict[str, Any] = schema.get("properties", {})
        required_fields: set[str] = set(schema.get("required", []))
        fields: dict[str, FieldInfo] = {}
        for name, sub in props.items():
            sub = self._resolve_refs(sub)
            fields[name] = FieldInfo(
                type=sub.get("type", "object" if "properties" in sub else "unknown"),
                required=name in required_fields,
                description=sub.get("description"),
                enum=list(sub["enum"]) if "enum" in sub else None,
            )
        return SchemaDescription(
            type=schema.get("type", "object"),
            fields=fields,
            sample=self._build_sample_from_schema(schema),
        )

    # ------------------------------ Public API ------------------------------

    def list_endpoints(self) -> list[tuple[str, str, str]]:
        """Return list of (path, METHOD, summary) triples for quick discovery."""
        items: list[tuple[str, str, str]] = []
        for path_str, path_item in self.api_spec["paths"].items():
            for m_str, op_item in path_item.items():
                summary: str = op_item.get("summary", "")
                if summary == "":
                    summary = op_item.get("description")
                    if isinstance(summary, str) and "." in summary:
                        summary = summary.split(".")[0]
                items.append((path_str, m_str.upper(), summary))

        return items

    def get_request_schema_for_endpoint(
        self, path_template: str, method: str = "GET", human_readable: bool = True
    ) -> SchemaDescription | dict[str, Any] | None:
        """Return the requestBody schema for the given endpoint.

        If human_readable=True, return a compact dict describing fields
        (type/required/enum/description),
        plus a 'sample' field with a minimal example body.
        """
        resolved: dict[str, Any] | None = self._get_request_schema(path_template, method)

        if not resolved:
            return None

        if not human_readable:
            return resolved

        return self._describe_schema(resolved)

    def get_response_schema_for_endpoint(
        self,
        path_template: str,
        method: str = "GET",
        status_code: str = "200",
        human_readable: bool = True,
    ) -> SchemaDescription | dict[str, Any] | None:
        """Return the response schema for the given endpoint.

        If human_readable=True, return a compact dict describing fields
        (type/required/enum/description), plus a 'sample' field with a minimal example.
        """
        resolved: dict[str, Any] | None = self._get_response_schema(
            path_template, method, status_code
        )

        if not resolved:
            return None

        if not human_readable:
            return resolved

        return self._describe_schema(resolved)

    def _get_response_schema(
        # Equivalent mutant: the only caller passes status_code.
        self,
        path_template: str,
        method: str,
        status_code: str = "200",  # pragma: no mutate
    ) -> dict[str, Any]:
        """Return the resolved JSON Schema dict for the response if present."""
        op: dict[str, Any] = self._get_operation(path_template, method)
        responses: dict[str, Any] = op.get("responses", {})
        response_item: dict[str, Any] = responses.get(status_code, {})
        content: dict[str, Any] = response_item.get("content", {}).get(self.CONTENT_TYPE_JSON, {})
        schema: dict[str, Any] = content.get("schema", {})
        if not schema:
            return {}
        return cast(dict[str, Any], self._resolve_refs(schema))

    def validate_body(
        self,
        path_template: str,
        method: str = "GET",
        body: dict[str, Any] | None = None,
    ) -> bool:
        """Validate 'body' against the endpoint's resolved schema (if any)."""
        if body is None:
            return True
        schema: dict[str, Any] | None = self._get_request_schema(path_template, method)
        if not schema:
            return True
        try:
            validate(instance=body, schema=schema)
            return True
        except ValidationError as e:
            field_path: str = ".".join(str(p) for p in e.path) if e.path else "root"
            schema_path: str = ".".join(str(p) for p in e.schema_path) if e.schema_path else "N/A"
            logging.error(
                f"Request body validation error at '{field_path}': {e.message}. "
                f"Schema path: {schema_path}"
            )
            return False

    def suggest_parameters(self, path_template: str, method: str = "GET") -> SuggestedParameters:
        """Return a human-readable structure.

        - path_params: name, type, required, description
        - query_params: name, type, required, description
        - headers: default headers this client will send
        - body: sample JSON body (if any)
        - summary: brief endpoint summary from spec
        """
        method = method.upper()
        op: dict[str, Any] = self._get_operation(path_template, method)
        path_params_raw: list[dict[str, Any]]
        query_params_raw: list[dict[str, Any]]
        path_params_raw, query_params_raw = self._extract_parameters(path_template, method)

        def simplify(param: dict[str, Any]) -> ParameterInfo:
            sch: dict[str, Any] = param.get("schema", {})
            return ParameterInfo(
                name=param.get("name"),
                in_field=param.get("in"),  # Use 'in_field'
                type=sch.get("type"),
                required=param.get("required", False),
                description=param.get("description"),
                enum=sch.get("enum"),
                format=sch.get("format"),
            )

        path_list: list[ParameterInfo] = [simplify(p) for p in path_params_raw]
        query_list: list[ParameterInfo] = [simplify(p) for p in query_params_raw]

        schema: dict[str, Any] | None = self._get_request_schema(path_template, method)
        body_sample: Any = self._build_sample_from_schema(schema) if schema else None

        return SuggestedParameters(
            path=path_template,
            method=method,
            summary=op.get("summary"),
            path_params=path_list,
            query_params=query_list,
            headers=dict(self.session.headers),
            body_sample=body_sample,
        )

    def call_endpoint(
        self,
        path_template: str,
        method: str = "GET",
        path_params: dict[str, Any] | None = None,
        query_params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        additional_headers: dict[str, str] | None = None,
    ) -> Any:
        """Make the HTTP call.

        Validates body (if schema exists) and raises for HTTP errors.
        """
        method = method.upper()
        # path_template = f"{self.base_api_path}{path_template}"

        # Validate body against the schema for the *template* path
        if not self.validate_body(path_template, method, body):
            raise ValueError("Request body validation failed.")

        # Build URL (formatting path placeholders)
        path: str = self._format_path(path_template, path_params)
        logging.debug(f"API Path: {path}")
        url: str = f"{self.base_url}{path}"
        logging.debug(f"API URL: {url}")

        # Encode query params
        if query_params:
            url += "?" + urlencode(query_params, doseq=True)

        # Merge headers
        headers: dict[str, str] = dict(self.session.headers)
        if additional_headers:
            headers.update(additional_headers)

        logging.debug(f"Calling {method} {url} {headers}")
        resp: httpx.Response = self.session.request(
            method, url, json=body, headers=headers, timeout=self.timeout
        )
        logging.debug(f"Response Status Code: {resp.status_code}")
        resp.raise_for_status()

        # Try JSON, else return text
        try:
            logging.debug(f"Response Text: {resp.text}")
            return resp.json()
        except json.JSONDecodeError as e:
            logging.debug(
                f"Response is not valid JSON (line {e.lineno}, col {e.colno}): {e.msg}. "
                f"Returning as text."
            )
            return resp.text
