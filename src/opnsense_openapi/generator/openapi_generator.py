"Generate OpenAPI JSON specification from parsed API controllers."

import copy
import json
import logging
import re
import xml.etree.ElementTree as ET  # nosec B405  # parses local OPNsense source model XML files
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from ..parser import ApiController, ApiEndpoint
from ..utils import name_has_word, to_snake_case

logger = logging.getLogger(__name__)


def _get_xml_tag_text(elem: ET.Element, tag_name: str) -> str | None:
    """Safely extract text from a child XML element."""
    child = elem.find(tag_name)
    return child.text if child is not None else None


INFERRED_METHOD = "x-opnsense-inferred"
"""Operation extension: the method is a guess from the action name (the PHP states none)."""

INFERRED_BODY_KEY = "x-opnsense-inferred-body-key"
"""Operation extension: the request body is wrapped under the controller name, a guess."""

# Define reusable schema components for OptionField variants
OPTION_FIELD_ENUM_SCHEMA = {
    "type": "string",
    "description": "Selected option value (string from enum).",
}

OPTION_FIELD_OBJECT_SCHEMA = {
    "type": "object",
    "additionalProperties": {
        "type": "object",
        "properties": {"value": {"type": "string"}, "selected": {"type": "integer"}},
    },
    "description": (
        "Map of available options. Keys are the option values/IDs, values contain the "
        "display name and selection state."
    ),
    "example": {
        "default": {"value": "Default Option", "selected": 0},
        "custom": {"value": "Custom Option", "selected": 1},
    },
}

# ================= TYPE MAPPING =================
TYPE_MAP: dict[str, dict[str, Any]] = {
    "IntegerField": {
        "type": "string",
        "description": "Integer value (represented as string)",
    },  # OPNsense often serializes ints as strings
    "TextField": {"type": "string"},
    "BooleanField": {
        "type": "string",
        "enum": ["0", "1"],
        "description": "Boolean (0=false, 1=true)",
    },
    "NetworkField": {"type": "string", "format": "ipv4"},
    "OptionField": OPTION_FIELD_ENUM_SCHEMA,  # Default to enum string in TYPE_MAP
    "AuthGroupField": OPTION_FIELD_ENUM_SCHEMA,  # Behaves like OptionField
    "CharonLogLevelField": OPTION_FIELD_ENUM_SCHEMA,  # Behaves like OptionField
    "ModelRelationField": {"type": "string", "description": "UUID reference"},
    "CSVListField": {"type": "string", "description": "Comma separated values"},
    "CertificateField": {"type": "string", "description": "Certificate Data"},
    "EmailField": {"type": "string", "format": "email"},
    "ArrayField": {"type": "array", "items": {"type": "object"}},
    "InterfaceField": {
        "type": "object",
        "additionalProperties": {
            "type": "object",
            "properties": {"value": {"type": "string"}, "selected": {"type": "integer"}},
        },
        "description": (
            "Interface selection. Keys are Interface IDs (e.g., 'lan', 'wan', 'opt1'). "
            "Returns a map of interfaces on read, expects a comma-separated string of "
            "Interface IDs on write."
        ),
        "example": {"lan": {"value": "LAN", "selected": 0}, "wan": {"value": "WAN", "selected": 1}},
    },
}


@dataclass(frozen=True)
class _ItemFacts:
    """What the PHP of an action says about the item it works on."""

    base_call: str | None = None  # "add", "set", "get" or "search"
    body_key: str | None = None  # key the request body is read under
    response_key: str | None = None  # key a get action returns the item under
    schema: str | None = None  # schema of the item inside the model, when the path resolved

    @classmethod
    def of(cls, endpoint: ApiEndpoint, schema: str | None) -> "_ItemFacts":
        """Read the facts off a parsed endpoint."""
        return cls(
            base_call=getattr(endpoint, "base_call", None),
            body_key=getattr(endpoint, "body_key", None),
            response_key=getattr(endpoint, "response_key", None),
            schema=schema,
        )


class OpenApiGenerator:
    """Generate OpenAPI 3.0 specification from parsed API controllers."""

    def __init__(self, output_dir: Path) -> None:
        """Initialize OpenAPI generator.

        Args:
            output_dir: Directory to write generated files
        """
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        # Equivalent mutant: replaced in generate() before use.
        self.spec: dict[str, Any] = {}  # pragma: no mutate
        # Equivalent mutant: set in generate() before use.
        self.models_dir: Path | None = None  # pragma: no mutate
        # Item schema made for each (model schema, item path)
        self._item_names: dict[tuple[str, str], str] = {}  # pragma: no mutate
        # Path prefixes of the controllers whose ``__call`` hook the parser could not list
        self._dynamic: set[str] = set()  # pragma: no mutate

    def generate(
        self,
        controllers: list[ApiController],
        version: str,
        models_dir: Path | None = None,
    ) -> Path:
        """Generate OpenAPI specification for all controllers.

        Args:
            controllers: List of parsed API controllers
            version: OPNsense version
            models_dir: Directory containing model XML files

        Returns:
            Path to generated OpenAPI JSON file
        """
        self.models_dir = models_dir
        self._item_names = {}
        self._dynamic = set()

        self.spec = {
            "openapi": "3.0.3",
            "info": {
                "title": "OPNsense API",
                "version": version,
                "description": (
                    f"Auto-generated OpenAPI specification for OPNsense {version}. "
                    "Includes Enum resolution and path parameters taken from controller signatures."
                ),
            },
            "servers": [
                {"url": "https://{host}", "variables": {"host": {"default": "192.168.1.1"}}}
            ],
            "paths": {},
            "components": {
                "schemas": {
                    "StatusResponse": {
                        "type": "object",
                        "properties": {
                            "result": {"type": "string", "example": "saved"},
                            "validations": {
                                "type": "object",
                                "description": "Validation errors if failed",
                            },
                        },
                    },
                    "OptionFieldObject": OPTION_FIELD_OBJECT_SCHEMA,  # Add as a reusable component
                },
                "securitySchemes": {
                    "basicAuth": {"type": "http", "scheme": "basic"},
                    "apiKey": {"type": "apiKey", "in": "header", "name": "Authorization"},
                },
            },
            "security": [{"basicAuth": []}, {"apiKey": []}],
        }

        for controller in controllers:
            self._process_controller(controller)
        if self._dynamic:
            # Actions this list does not name may still be served: strict mode lets them
            # through with a warning.
            self.spec["x-opnsense-dynamic-controllers"] = sorted(self._dynamic)

        output_path = self.output_dir / f"opnsense-{version}.json"
        # newline="\n": text mode would write CRLF on Windows, making the spec
        # differ byte-for-byte from one generated elsewhere (#138).
        with output_path.open("w", encoding="utf-8", newline="\n") as f:
            json.dump(self.spec, f, indent=2)
            # End with a newline so the committed spec is byte-identical to this
            # output and still satisfies the end-of-file-fixer hook (#138).
            f.write("\n")

        logger.info(f"Generated OpenAPI spec at {output_path}")
        return output_path

    def _process_controller(self, controller: ApiController) -> None:
        """Process a single controller to add schemas and paths."""
        module = controller.module
        # Clean controller name (e.g. "AliasController" -> "Alias")
        ctrl_name = controller.controller.replace("Controller", "")

        # Determine response wrapper name
        # Priority: 1. $internalModelName from controller (if parsed)
        #           2. Controller name (lowercase)
        response_wrapper = controller.model_name if controller.model_name else ctrl_name.lower()

        # 1. Find and parse the Model XML: the model class the controller declares, else the
        # file named after the controller (ADR-0002). Controllers that share a model share
        # its schema.
        schema_name, model_schema = self._resolve_model(controller, module, ctrl_name)

        if schema_name and model_schema:
            self.spec["components"]["schemas"].setdefault(schema_name, model_schema)
        else:
            schema_name = None

        if getattr(controller, "dynamic", False):
            self._dynamic.add(f"/api/{module.lower()}/{to_snake_case(ctrl_name)}")

        # 2. Process endpoints
        # controller.endpoints is expected to be a list of endpoint objects with a 'name' attribute
        for endpoint in controller.endpoints:
            action_name = endpoint.name if hasattr(endpoint, "name") else str(endpoint)
            http_method = endpoint.method if hasattr(endpoint, "method") else "POST"
            description = endpoint.description if hasattr(endpoint, "description") else ""
            path_parameters = list(getattr(endpoint, "parameters", []) or [])
            optional_parameters = list(getattr(endpoint, "optional_parameters", []) or [])
            item_path = getattr(endpoint, "item_path", None)
            item_schema = (
                self._item_schema(schema_name, item_path) if schema_name and item_path else None
            )
            self._add_path_to_spec(
                module,
                ctrl_name,
                action_name,
                schema_name,
                http_method,
                description,
                response_wrapper,
                path_parameters=path_parameters,
                optional_parameters=optional_parameters,
                additional_methods=[
                    m
                    for m in (getattr(endpoint, "methods", None) or [http_method])
                    if m != http_method
                ],
                item=_ItemFacts.of(endpoint, item_schema),
                parameter_notes=getattr(endpoint, "parameter_notes", None),
                method_guessed=not getattr(endpoint, "method_from_php", True),
                query_parameters=getattr(endpoint, "query_parameters", None),
                body_parameters=getattr(endpoint, "body_parameters", None),
            )

    def _resolve_model(
        self, controller: ApiController, module: str, ctrl_name: str
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Return the schema name and parsed schema of the controller's model, if any.

        The model class the controller declares (``$internalModelClass``) names the file. Only
        a controller that declares none falls back to the file named after it, and to the
        module's file when it extends a model base class.
        """
        if controller.model_class and self.models_dir:
            return self._parse_declared_model(controller.model_class)
        schema_name = f"OPNsense{module}{ctrl_name}"
        if schema_name in self.spec["components"]["schemas"]:
            return schema_name, self.spec["components"]["schemas"][schema_name]
        return schema_name, self._find_and_parse_model(
            "OPNsense",
            module,
            ctrl_name,
            module_fallback=controller.base_class.endswith("ModelControllerBase"),
        )

    def _parse_declared_model(self, model_class: str) -> tuple[str | None, dict[str, Any] | None]:
        """Parse the model XML of a declared class (``OPNsense\\IPsec\\Swanctl``).

        Returns:
            The schema name (the class name without separators) and the schema, or
            ``(None, None)`` when the class names no file under the models directory.
        """
        parts = model_class.strip("\\").split("\\")
        if self.models_dir is None or not all(re.fullmatch(r"\w+", part) for part in parts):
            return None, None
        schema_name = "".join(parts)
        if schema_name in self.spec["components"]["schemas"]:
            return schema_name, self.spec["components"]["schemas"][schema_name]
        xml_path = self.models_dir.joinpath(*parts).with_suffix(".xml")
        if not xml_path.exists():
            logger.debug("Model file %s of %s not found", xml_path, model_class)
            return None, None
        return schema_name, self._parse_xml_model(xml_path)

    def _find_and_parse_model(
        self, vendor: str, module: str, controller_name: str, *, module_fallback: bool = True
    ) -> dict[str, Any] | None:
        """Locates the XML model named after the controller (or the module) and parses it."""
        if not self.models_dir:
            return None

        # Try strict naming first: .../models/OPNsense/Firewall/Alias.xml
        xml_path = self.models_dir / vendor / module / f"{controller_name}.xml"

        # Fallback: sometimes the model is named after the module (e.g. .../Firewall.xml)
        if not xml_path.exists() and module_fallback:
            xml_path = self.models_dir / vendor / module / f"{module}.xml"

        if xml_path.exists():
            return self._parse_xml_model(xml_path)
        return None

    def _item_schema(self, model_schema: str, item_path: str) -> str | None:
        """Make the item at ``item_path`` of a model a schema of its own and return its name.

        The item (the ``items`` of an array node, or a container node) moves out of the model
        schema into a component, and the model refers to it, so nothing is duplicated. The
        name is the model's followed by the path (``OPNsenseCronCronJobsJob``).

        Args:
            model_schema: Name of the model's schema component
            item_path: Dotted path of the item inside the model (``jobs.job``)

        Returns:
            The item's schema name, or None when the path does not resolve in the model
        """
        schemas = self.spec["components"]["schemas"]
        segments = re.sub(r"[^\w.]", "_", item_path).split(".")
        name = model_schema + "".join(segment[:1].upper() + segment[1:] for segment in segments)
        if (model_schema, item_path) in self._item_names:
            return self._item_names[model_schema, item_path]
        holder = self._locate_item(schemas[model_schema], item_path.split("."))
        if holder is None:
            return None
        container, key = holder
        item = container[key]
        if "$ref" in item:
            return None
        # A name taken by another path (``a_b.c`` and ``a.b_c``) gets a numbered suffix.
        unique, number = name, 1
        while unique in schemas:
            number += 1
            unique = f"{name}_{number}"
        schemas[unique] = item
        container[key] = {"$ref": f"#/components/schemas/{unique}"}
        self._item_names[model_schema, item_path] = unique
        return unique

    @staticmethod
    def _locate_item(model: dict[str, Any], path: list[str]) -> tuple[dict[str, Any], str] | None:
        """Find the node holding the item at ``path``: ``(container, key)`` of its schema."""
        node: dict[str, Any] = model
        for segment in path:
            if node.get("type") == "array":
                items = node.get("items")
                if not isinstance(items, dict) or "$ref" in items:
                    return None
                node = items
            properties = node.get("properties")
            if not isinstance(properties, dict) or segment not in properties:
                return None
            holder, key = properties, segment
            node = properties[segment]
        if node.get("type") == "array":
            items = node.get("items")
            if isinstance(items, dict) and "properties" in items:
                return node, "items"
            return None
        if "properties" in node:
            return holder, key
        return None

    def _parse_xml_model(self, xml_path: Path) -> dict[str, Any] | None:
        """Recursively parses OPNsense Model XML and resolves Enums."""
        try:
            tree = ET.parse(xml_path)  # nosec B314  # parses local OPNsense source model XML files
            root = tree.getroot()
            # Start parsing from the root's items
            items_node = root.find("items")
            if items_node is None:
                # Fallback: try iterating root children if no <items> tag
                # (unlikely for OPNsense models)
                properties = self._parse_model_nodes(root)
            else:
                properties = self._parse_model_nodes(items_node)

            return {"type": "object", "properties": properties}
        except Exception as e:
            logger.warning(f"Failed to parse model XML {xml_path}: {e}")
            return None

    def _parse_model_nodes(self, parent_node: ET.Element) -> dict[str, Any]:
        """Recursively parse XML nodes to build property definitions."""
        properties = {}
        for elem in parent_node:
            field_name = elem.tag
            # Skip comments or odd tags (ET yields non-str tags for comments/PIs)
            if not isinstance(field_name, str):
                # Equivalent mutant: unreachable, ET.parse drops comments.
                continue  # type: ignore[unreachable]  # pragma: no mutate

            if "type" in elem.attrib:
                field_type = elem.attrib["type"]
                # Strip relative path chars from type (e.g. ".\HostnameField")
                clean_type = field_type.lstrip("./")

                prop_def = TYPE_MAP.get(clean_type, {"type": "string"}).copy()

                # === ARRAY FIELD HANDLING ===
                if clean_type == "ArrayField":
                    # Recurse into children to find the item structure
                    # ArrayField children define the properties of the objects in the array
                    child_props = self._parse_model_nodes(elem)
                    if child_props:
                        prop_def["items"] = {"type": "object", "properties": child_props}
                    else:
                        # Fallback if no children defined
                        prop_def["items"] = {"type": "object", "additionalProperties": True}

                # === POLYMORPHIC LIST HANDLING (AsList/Multiple) ===
                # Check if field behaves as a list (returning map object on read)
                is_list = False
                as_list = elem.find("AsList")
                multiple = elem.find("Multiple")

                if (as_list is not None and as_list.text == "Y") or (
                    multiple is not None and multiple.text == "Y"
                ):
                    is_list = True

                # === ENUM RESOLUTION LOGIC ===
                if clean_type in ["OptionField", "AuthGroupField", "CharonLogLevelField"]:
                    # 1. Check for Inline Options
                    inline_opts = elem.find("OptionValues")
                    enum_values: list[str] = []
                    if inline_opts is not None:
                        enum_values.extend([child.tag for child in inline_opts])

                    # 2. Check for External Source ("<Source>OPNsense.Firewall.AliasTypes</Source>")
                    source_tag = elem.find("Source")
                    if source_tag is not None and source_tag.text:
                        enum_values.extend(self._resolve_external_enums(source_tag.text))

                    if enum_values:
                        # OptionField with explicit enums always gets polymorphic treatment
                        # because it can be read as an object map of options
                        string_variant = {
                            "type": "string",
                            # De-duplicate keeping first-seen (model XML) order;
                            # set() order varies per run (#138).
                            "enum": list(dict.fromkeys(enum_values)),
                            "description": OPTION_FIELD_ENUM_SCHEMA["description"],
                        }
                        prop_def = {
                            "oneOf": [
                                {"$ref": "#/components/schemas/OptionFieldObject"},
                                string_variant,
                                {
                                    "type": "array",
                                    "items": {},
                                    "maxItems": 0,
                                    "description": "Empty list",
                                },
                            ],
                            "description": OPTION_FIELD_OBJECT_SCHEMA["description"],
                        }
                    else:
                        # No enums found, default to object
                        prop_def = OPTION_FIELD_OBJECT_SCHEMA.copy()

                elif is_list:
                    # Non-OptionField types that are lists (e.g. NetworkField with AsList=Y)
                    # behave like OptionFields: object map on read, string on write.
                    prop_def = {
                        "oneOf": [
                            {"$ref": "#/components/schemas/OptionFieldObject"},
                            {
                                "type": "string",
                                "description": f"Comma-separated list of {clean_type} values.",
                            },
                            {
                                "type": "array",
                                "items": {},
                                "maxItems": 0,
                                "description": "Empty list",
                            },
                        ],
                        "description": (
                            f"List of {clean_type} values. Returns a map on read, "
                            "expects a string on write."
                        ),
                    }

                properties[field_name] = prop_def

            else:
                # No type attribute - check if it's a container (has children)
                # recursing if it has children that look like fields
                if len(elem) > 0:
                    # Check if it's a container node (like 'dhcp' in Dnsmasq)
                    child_props = self._parse_model_nodes(elem)
                    if child_props:
                        properties[field_name] = {"type": "object", "properties": child_props}

        return properties

    def _resolve_external_enums(self, source_string: str) -> list[str]:
        """Resolves dot-notation sources to file paths to extract options."""
        if not self.models_dir:
            return []

        try:
            # e.g., OPNsense.Firewall.AliasTypes
            parts = source_string.split(".")
            if len(parts) < 3:
                return []

            # Path: models/OPNsense/Firewall/FieldTypes/AliasTypes.xml
            # We assume self.models_dir points to .../models/
            # Note: OPNsense structure usually puts shared types in a FieldTypes folder or
            # root of module

            # Attempt 1: Inside FieldTypes subdirectory
            xml_path = self.models_dir / parts[0] / parts[1] / "FieldTypes" / f"{parts[-1]}.xml"

            # Attempt 2: Direct in module folder
            if not xml_path.exists():
                xml_path = self.models_dir / parts[0] / parts[1] / f"{parts[-1]}.xml"

            if xml_path.exists():
                tree = ET.parse(xml_path)  # nosec B314  # parses local OPNsense source model XML files
                root = tree.getroot()
                # Extract tag names (keys) or values depending on structure.
                # Usually in OPNsense FieldTypes, the children tags are the keys.
                return [child.tag for child in root]

        except Exception:
            return []
        return []

    def _search_schema(self, model_schema_name: str, item_schema_name: str | None = None) -> str:
        """Make sure the paginated response schema of a model or item exists; return its name.

        Rows are items of the model, so the schema of the item is used when one is known.
        """
        row_schema = item_schema_name or model_schema_name
        search_name = f"{row_schema}Search"
        self.spec["components"]["schemas"].setdefault(
            search_name,
            {
                "type": "object",
                "properties": {
                    "current": {"type": "integer", "example": 1},
                    "rowCount": {"type": "integer", "example": 10},
                    "total": {"type": "integer", "example": 50},
                    "rows": {
                        "type": "array",
                        "items": {"$ref": f"#/components/schemas/{row_schema}"},
                    },
                },
            },
        )
        return search_name

    def _add_path_to_spec(
        self,
        module: str,
        controller: str,
        action: str,
        schema_name: str | None,
        # Equivalent mutant: every caller passes it.
        http_method: str = "POST",  # pragma: no mutate
        # Equivalent mutant: every caller passes it.
        description: str = "",  # pragma: no mutate
        response_wrapper: str | None = None,
        path_parameters: list[str] | None = None,
        optional_parameters: list[str] | None = None,
        *,
        additional_methods: list[str] | None = None,
        item: _ItemFacts | None = None,
        parameter_notes: dict[str, str] | None = None,
        method_guessed: bool = False,
        query_parameters: dict[str, str | None] | None = None,
        body_parameters: dict[str, str | None] | None = None,
    ) -> None:
        """Constructs the OpenAPI Operation object with correct paths and parameters.

        ``http_method`` is the primary method; each entry of ``additional_methods`` adds one more
        operation on the same path with an ``operationId`` suffixed ``_<method>``.
        """
        # Use CamelCase for action in URL (standard OPNsense routing). The patterns below
        # match whole words of the name, never a word's inside (``reset`` is not a ``set``).
        act_lower = action.lower()

        def has(*keywords: str, suffix: bool = False) -> bool:
            return name_has_word(action, *keywords, suffix=suffix)

        # Build Path
        # Controller segment uses snake_case to match OPNsense Mvc/Router.php
        # which converts snake_case URL segments to CamelCase class names via
        # str_replace('_', '', ucwords($element, '_')) . 'Controller'.
        # Module segment stays lowercase: OPNsense's Router does case-insensitive
        # directory matching for the namespace as a backwards-compat fallback.
        # Path parameters come from the PHP signature: one "/{name}" segment per
        # parameter, in order. Trailing defaulted parameters are optional, so one
        # path is emitted per valid prefix length (Mvc/Dispatcher.php).
        path_base = f"/api/{module.lower()}/{to_snake_case(controller)}/{action}"
        all_parameters = list(path_parameters or [])
        lead = re.findall(r"\{(\w+)\}", action)
        required_count = len(all_parameters) - len(optional_parameters or [])

        facts = item or _ItemFacts()

        # === RESPONSE/REQUEST LOGIC ===
        response_schema: dict[str, Any] = {"description": "Successful response"}
        request_body = None
        # A request body wrapped under the controller's name, because the PHP names no key
        body_key_guessed = False

        # === SERVICE ACTION PATTERNS (from ApiMutableServiceControllerBase) ===
        # These take priority - check first before other patterns
        if has("start", "stop", "restart"):
            # start/stop/restart return {"response": "command output"}
            response_schema["content"] = {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "response": {"type": "string", "description": "Service command output"}
                        },
                        "required": ["response"],
                    }
                }
            }
        elif has("reconfigure"):
            # reconfigure returns {"status": "ok"|"failed"}
            response_schema["content"] = {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "status": {
                                "type": "string",
                                "enum": ["ok", "failed"],
                                "description": "Reconfigure status",
                            }
                        },
                        "required": ["status"],
                    }
                }
            }
        elif has("status", suffix=True):
            # status returns {"status": "running"|"stopped"|...}
            # For some basic status endpoints (e.g., system/status), it might return {}
            # if status is unknown/unavailable.
            # Make 'status' optional in these cases, unless 'widget' is also part of the response
            # (rich status).
            is_rich_status = (
                "widget" in action
            )  # Heuristic: if action name includes "widget", assume rich status
            required_status_property = ["status"] if is_rich_status else []

            response_schema["content"] = {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "status": {
                                "type": "string",
                                "enum": [
                                    "running",
                                    "stopped",
                                    "disabled",
                                    "unknown",
                                    "failed",
                                    "update",
                                    "done",
                                    "ok",
                                    "inactive",
                                    "error",
                                    "not found",
                                ],  # Expanded values
                            },
                            "widget": {"type": "object", "description": "UI widget captions"},
                        },
                        # An empty ``required`` list is not valid in OpenAPI 3.0.
                        **(
                            {"required": required_status_property}
                            if required_status_property
                            else {}
                        ),
                    }
                }
            }
        # === ARRAY RESPONSE PATTERNS (for lists of generic items) ===
        # Heuristic for endpoints that return an array of objects like getArp, getNdp, getLog, etc.
        elif http_method == "GET" and has(
            "arp", "ndp", "log", "leases", "sessions", "states", "routes"
        ):
            response_schema["content"] = {
                "application/json": {
                    "schema": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": True,
                            "description": "Dynamic object representing an item in the list",
                        },
                        "description": "List of dynamic items",
                    }
                }
            }
        # === BOOLEAN QUERY PATTERNS ===
        elif has("isenabled"):
            # isEnabled returns {"enabled": "0"|"1"}
            response_schema["content"] = {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "enabled": {
                                "type": "string",
                                "enum": ["0", "1"],
                                "description": "Whether feature is enabled (0=false, 1=true)",
                            }
                        },
                    }
                }
            }
        # === STATISTICS/INFO PATTERNS ===
        elif has("stats", "info", "overview", "summary", suffix=True):
            # Stats/info endpoints return objects with dynamic structure
            response_schema["content"] = {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "additionalProperties": True,
                        "description": "Statistics or information object",
                    }
                }
            }
        # === SPECIAL OPERATIONS ===
        elif has(
            "apply",
            "flush",
            "revert",
            "savepoint",
            "rollback",
            "upload",
            "generate",
            "kill",
            "disconnect",
            "connect",
        ):
            # Operations that modify state and return status
            response_schema["content"] = {
                "application/json": {"schema": {"$ref": "#/components/schemas/StatusResponse"}}
            }
        # === QUERY/EXPORT PATTERNS ===
        elif has("export", "download", "rawdump", "dump", "providers", "accounts", "templates"):
            # Export/download return data or file content
            response_schema["content"] = {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "additionalProperties": True,
                        "description": "Export data or file content",
                    }
                }
            }
        # === LIST PATTERNS ===
        elif has("list", "aliases", "countries", "groups", "users", "categories"):
            # Check if 'list' might be paginated (listAction often calls searchRecordsetBase)
            if act_lower == "list" and schema_name:
                # Paginated list response
                search_name = self._search_schema(
                    schema_name, facts.schema if facts.base_call == "search" else None
                )
                response_schema["content"] = {
                    "application/json": {"schema": {"$ref": f"#/components/schemas/{search_name}"}}
                }
            else:
                # Simple array or object with dynamic keys
                response_schema["content"] = {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "additionalProperties": True,
                            "description": "Object with dynamic keys or array of items",
                        }
                    }
                }
        # === STANDARD MODEL-BASED PATTERNS ===
        elif schema_name:
            # What the PHP calls decides first (ADR-0002); the action name is the fallback.
            # ``getItem`` is a get, not a search: it returns one item under one key.
            kind = facts.base_call
            by_name_search = has("search", "find") or self._is_item_search(action)
            if kind == "search" or (kind is None and by_name_search):
                # Search/Find = Pagination; the rows are items of the model
                search_name = self._search_schema(
                    schema_name, facts.schema if kind == "search" else None
                )
                response_schema["content"] = {
                    "application/json": {"schema": {"$ref": f"#/components/schemas/{search_name}"}}
                }
            # Get = Single Object Wrapped
            elif kind == "get" or (kind is None and has("get")):
                # The key getBase names, else a custom wrapper (e.g. 'dnsmasq'), else the
                # controller name
                wrapper_name = facts.response_key or response_wrapper or controller.lower()
                response_schema["content"] = {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                # OPNsense returns payload wrapped in controller name or model name
                                wrapper_name: {
                                    "$ref": f"#/components/schemas/{facts.schema or schema_name}"
                                }
                            },
                        }
                    }
                }
            # Mutations = Status
            elif kind in ("add", "set") or has("add", "set", "del", "toggle", "update"):
                response_schema["content"] = {
                    "application/json": {"schema": {"$ref": "#/components/schemas/StatusResponse"}}
                }

            # Request Body for mutations: one item under the key the PHP reads, or the model
            if kind in ("add", "set") or has("add", "set", "update"):
                body_key_guessed = facts.body_key is None
                body_schema = facts.schema if kind in ("add", "set") else None
                request_body = {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {
                                    facts.body_key or controller.lower(): {
                                        "$ref": f"#/components/schemas/{body_schema or schema_name}"
                                    }
                                },
                            }
                        }
                    }
                }
        # === FALLBACK PATTERNS (no model found) ===
        else:
            # No model schema, but provide generic schemas for common patterns
            if has("search", "find") or self._is_item_search(action):
                # Generic paginated response
                response_schema["content"] = {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "current": {"type": "integer"},
                                "rowCount": {"type": "integer"},
                                "total": {"type": "integer"},
                                "rows": {"type": "array", "items": {"type": "object"}},
                            },
                        }
                    }
                }
            elif has("get"):
                # Generic get response
                response_schema["content"] = {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "additionalProperties": True,
                            "description": "Resource data",
                        }
                    }
                }
            elif has("add", "set", "update", "delete", "remove", "del", "toggle"):
                # Mutation operations return status
                response_schema["content"] = {
                    "application/json": {"schema": {"$ref": "#/components/schemas/StatusResponse"}}
                }

            # Request body for mutations without models
            if has("add", "set", "update"):
                request_body = {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "additionalProperties": cast(Any, True),
                                "description": "Request payload",
                            }
                        }
                    }
                }

        # Names the PHP reads from the query string or the form (ADR-0002). A name already
        # given by a path parameter is that parameter.
        queries = {
            name: kind
            for name, kind in (query_parameters or {}).items()
            if name not in all_parameters and name not in lead
        }
        request_body = self._with_body_properties(request_body, body_parameters or {})

        # Add to spec
        method_key = http_method.lower()

        operations: list[tuple[str, str]] = [(method_key, "")]
        for extra in additional_methods or []:
            extra_key = extra.lower()
            if extra_key == method_key:
                continue
            operations.append((extra_key, f"_{extra_key}"))

        # A path parameter in the action position (``{module}``) is no part of an identifier.
        base_operation_id = re.sub(r"[^\w]", "", f"{module}_{controller}_{action}")
        for count in range(required_count, len(all_parameters) + 1):
            url = path_base + "".join(f"/{{{name}}}" for name in all_parameters[:count])
            operation_id = (
                base_operation_id
                if count == len(all_parameters)
                else f"{base_operation_id}_p{count}"
            )
            # An action that is itself a path parameter (``{module}``) is declared like the rest.
            names = [*lead, *all_parameters[:count]]
            parameters = [
                self._path_parameter(name, action, (parameter_notes or {}).get(name))
                for name in names
            ] + [self._query_parameter(name, kind) for name, kind in queries.items()]
            path_item: dict[str, Any] = {}
            for key, suffix in operations:
                path_item[key] = {
                    "tags": [module],
                    "summary": action,
                    "description": description if description else action,
                    "operationId": f"{operation_id}{suffix}",
                    "parameters": copy.deepcopy(parameters),
                    "responses": {"200": copy.deepcopy(response_schema)},
                }
                # GET operations never carry a body, even when another method does.
                if key != "get" and request_body is not None:
                    path_item[key]["requestBody"] = copy.deepcopy(request_body)
                    if body_key_guessed:
                        path_item[key][INFERRED_BODY_KEY] = True
                # An action that checks no request method is served over GET and POST, and
                # the one published here comes from its name. An operation list that already
                # names both methods says nothing a marker could add.
                if method_guessed and len(operations) == 1:
                    path_item[key][INFERRED_METHOD] = True
            self.spec["paths"][url] = path_item

    @staticmethod
    def _query_parameter(name: str, kind: str | None) -> dict[str, Any]:
        """Build an optional query parameter for a name the PHP reads with ``get``."""
        return {
            "name": name,
            "in": "query",
            "required": False,
            "schema": {"type": "integer" if kind == "int" else "string"},
        }

    @staticmethod
    def _with_body_properties(
        request_body: dict[str, Any] | None, names: dict[str, str | None]
    ) -> dict[str, Any] | None:
        """Add the form fields the PHP reads with ``getPost`` as optional body properties.

        A body modelled on the model (one key holding the item) is left as it is. A free-form
        body keeps its ``additionalProperties`` and gains the names, and an action with no body
        gets an object with them.
        """
        if not names:
            return request_body
        properties = {
            name: {"type": "integer" if kind == "int" else "string"} for name, kind in names.items()
        }
        if request_body is None:
            return {
                "content": {
                    "application/json": {"schema": {"type": "object", "properties": properties}}
                }
            }
        schema = request_body["content"]["application/json"]["schema"]
        if schema.get("additionalProperties") is True and "properties" not in schema:
            request_body = copy.deepcopy(request_body)
            request_body["content"]["application/json"]["schema"]["properties"] = properties
        return request_body

    @staticmethod
    def _is_item_search(action: str) -> bool:
        """Return True for ``*Item`` actions that list records (not get/add/set/del/toggle)."""
        ends_in_item_word = action.lower().endswith("item") and (
            action == action.lower() or re.search(r"(?:^|[a-z0-9_])Item\Z", action) is not None
        )
        if not ends_in_item_word or action.lower().startswith("get"):
            return False
        return not name_has_word(action, "add", "set", "del", "toggle", "update", "remove")

    @staticmethod
    def _path_parameter(name: str, action: str, note: str | None = None) -> dict[str, Any]:
        """Build the OpenAPI path parameter object for a signature parameter."""
        schema: dict[str, Any] = {"type": "string"}
        if name == "uuid":
            schema["format"] = "uuid"
        return {
            "name": name,
            "in": "path",
            "required": True,
            "schema": schema,
            "description": note
            or ("Unique ID of the resource" if name == "uuid" else f"{name} argument of {action}"),
        }
