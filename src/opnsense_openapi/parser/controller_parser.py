"""Parse PHP controller files to extract API endpoint definitions."""

import logging
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from .body_facts import BaseCall, MethodFacts, follow, scan_body
from .method_gate import ALL_METHODS, GET, POST, blank_literals, gate_of

logger = logging.getLogger(__name__)

# Name fragments that make an action GET when the PHP body states no method.
_GET_KEYWORDS = ("get", "list", "export", "show", "fetch", "info", "overview", "status")

# Parent that lives outside the controllers tree; the chain ends there without a warning.
_MVC_ROOT_CONTROLLER = "OPNsense\\Mvc\\Controller"


@dataclass
class ApiEndpoint:
    """Represents a single API endpoint extracted from a controller."""

    name: str  # Method name without 'Action' suffix
    method: str  # HTTP method (GET or POST)
    description: str  # Extracted from docblock
    parameters: list[str]  # Method parameters, in signature order
    # Trailing parameters with a PHP default; always a suffix of ``parameters``
    optional_parameters: list[str] = field(default_factory=list)
    # All accepted HTTP methods; ``method`` is the primary one. Defaults to ``[method]``.
    methods: list[str] = field(default_factory=list)
    # True when the PHP body (or a helper it calls) states the method through a request-method
    # check; False when ``method`` falls back to the action name.
    method_from_php: bool = False
    # Key the request body is read under: the first argument of ``addBase``/``setBase`` or
    # ``$internalModelName`` for an action that reads the whole model. None when the PHP states
    # none, in which case the generator falls back to the controller name.
    body_key: str | None = None
    # True when ``body_key`` comes from the PHP; False when it is None (a defaulted field).
    body_key_from_php: bool = False
    # Kind of base-controller call the action delegates to: "add", "set", "get" or "search".
    base_call: str | None = None
    # Path of the item inside the model (``jobs.job``), from the same call; None when not stated.
    item_path: str | None = None
    # Key a ``getBase`` action returns the item under; None for other actions.
    response_key: str | None = None

    def __post_init__(self) -> None:
        """Default ``methods`` to the primary method."""
        if not self.methods:
            self.methods = [self.method]


@dataclass
class ApiController:
    """Represents an API controller with its endpoints."""

    module: str  # e.g., "Firewall"
    controller: str  # e.g., "AliasUtil"
    base_class: str  # e.g., "ApiControllerBase"
    endpoints: list[ApiEndpoint]
    model_class: str | None = None  # e.g., "OPNsense\\Firewall\\Alias"
    model_name: str | None = None  # e.g., "dnsmasq" (from $internalModelName)
    is_abstract: bool = False  # True for abstract base controllers (never routable)
    namespace: str = ""  # Full PHP namespace, e.g., "OPNsense\\Firewall\\Api"


@dataclass
class _ClassInfo:
    """One PHP class found while indexing a controllers tree (private)."""

    path: Path
    fqn: str
    name: str
    namespace: str
    is_abstract: bool
    extends: str | None
    uses: dict[str, str]
    endpoints: list[ApiEndpoint]
    model_class: str | None
    model_name: str | None
    # Gates of the class's other methods: lower-case name -> methods it acts on (None: no check)
    helper_gates: dict[str, frozenset[str] | None] = field(default_factory=dict)
    # Gates of the class's own actions, by lower-case method name (``setaction``)
    action_gates: dict[str, frozenset[str] | None] = field(default_factory=dict)
    # Blanked body of each own action, by lower-case endpoint name
    bodies: dict[str, str] = field(default_factory=dict)
    # What every method of the class names (base calls, body reads), by lower-case method name
    facts: dict[str, MethodFacts] = field(default_factory=dict)


class ControllerParser:
    """Parser for extracting API information from PHP controller files.

    This parser uses regex to extract:
    - Controller class name and namespace
    - Base class (ApiControllerBase, ApiMutableModelControllerBase, etc.)
    - Public methods ending in 'Action'
    - Method parameters and docblocks
    """

    # Pattern to extract namespace
    NAMESPACE_PATTERN = re.compile(r"namespace\s+OPNsense\\(\w+)\\Api;")

    # Pattern to extract class definition
    CLASS_PATTERN = re.compile(
        r"^\s*(abstract\s+|final\s+)?class\s+(\w+)(?:\s+extends\s+([\\\w]+))?", re.MULTILINE
    )

    # Pattern to extract any namespace
    GENERIC_NAMESPACE_PATTERN = re.compile(r"^\s*namespace\s+([\w\\]+)\s*;", re.MULTILINE)

    # Pattern to extract ``use`` imports
    USE_PATTERN = re.compile(r"^\s*use\s+([\w\\]+)(?:\s+as\s+(\w+))?\s*;", re.MULTILINE)

    # Pattern to extract public methods (actions)
    METHOD_PATTERN = re.compile(r"public\s+function\s+(\w+Action)\s*\(([^)]*)\)", re.MULTILINE)

    # Pattern to extract any method, to find the helpers actions delegate to
    HELPER_PATTERN = re.compile(r"function\s+(\w+)\s*\(([^)]*)\)", re.MULTILINE)

    # Pattern to extract docblock comments
    DOCBLOCK_PATTERN = re.compile(r"/\*\*\s*(.*?)\s*\*/", re.DOTALL)

    # What may sit between a docblock and the method it documents
    DOCBLOCK_GAP = re.compile(r"(?:\s|#\[[^\]]*\]|abstract|final|static)*")

    # Pattern to extract internal model class
    MODEL_CLASS_PATTERN = re.compile(r"\$internalModelClass\s*=\s*['\"]([^'\"]+)['\"]")

    # Pattern to extract internal model name
    MODEL_NAME_PATTERN = re.compile(r"\$internalModelName\s*=\s*['\"]([^'\"]+)['\"]")

    def parse_controller_file(self, file_path: Path) -> ApiController | None:
        """Parse a PHP controller file to extract API endpoint information.

        Args:
            file_path: Path to the PHP controller file

        Returns:
            ApiController object if valid API controller, None otherwise
        """
        if not file_path.exists() or not file_path.name.endswith("Controller.php"):
            return None

        info = self._parse_class_file(file_path)
        if info is None or info.extends is None:
            return None
        endpoints = self._with_body_facts(
            info.endpoints, [0] * len(info.endpoints), [info], info.model_name
        )
        return self._to_controller(info, endpoints, info.model_class, info.model_name)

    def _to_controller(
        self,
        info: _ClassInfo,
        endpoints: list[ApiEndpoint],
        model_class: str | None,
        model_name: str | None,
    ) -> ApiController | None:
        """Build an ApiController from an indexed class, or None if not an Api controller."""
        module_match = self.NAMESPACE_PATTERN.fullmatch(f"namespace {info.namespace};")
        if not module_match or info.extends is None:
            return None
        return ApiController(
            module=module_match.group(1),
            controller=info.name.replace("Controller", ""),
            base_class=info.extends.rsplit("\\", 1)[-1],
            endpoints=endpoints,
            model_class=model_class,
            model_name=model_name,
            is_abstract=info.is_abstract,
            namespace=info.namespace,
        )

    def _parse_class_file(self, file_path: Path) -> _ClassInfo | None:
        """Index the class declared in a PHP file, whatever its parent or location.

        Args:
            file_path: Path to a PHP file

        Returns:
            _ClassInfo, or None when the file has no namespace or class
        """
        content = file_path.read_text(encoding="utf-8")

        namespace_match = self.GENERIC_NAMESPACE_PATTERN.search(content)
        if not namespace_match:
            return None
        namespace = namespace_match.group(1)

        class_match = self.CLASS_PATTERN.search(content)
        if not class_match:
            return None

        uses = {
            (m.group(2) or m.group(1).rsplit("\\", 1)[-1]): m.group(1)
            for m in self.USE_PATTERN.finditer(content)
        }
        model_match = self.MODEL_CLASS_PATTERN.search(content)
        model_name_match = self.MODEL_NAME_PATTERN.search(content)
        name = class_match.group(2)
        endpoints, bodies, helper_gates, action_gates, facts = self._scan(content)

        return _ClassInfo(
            path=file_path,
            fqn=f"{namespace}\\{name}",
            name=name,
            namespace=namespace,
            is_abstract=bool(class_match.group(1) and "abstract" in class_match.group(1)),
            extends=class_match.group(3),
            uses=uses,
            endpoints=endpoints,
            model_class=self._php_class_name(model_match.group(1)) if model_match else None,
            model_name=model_name_match.group(1) if model_name_match else None,
            helper_gates=helper_gates,
            action_gates=action_gates,
            bodies=bodies,
            facts=facts,
        )

    @staticmethod
    def _php_class_name(written: str) -> str:
        """Return a class name as PHP reads it: ``\\\\`` is one separator, no leading one."""
        return written.replace("\\\\", "\\").lstrip("\\")

    @staticmethod
    def _resolve_parent(info: _ClassInfo, index: dict[str, _ClassInfo]) -> str | None:
        """Resolve a class's ``extends`` target to a fully qualified name.

        Order: FQN as written, matching ``use`` import, same namespace, ``OPNsense\\Base``.
        The first candidate present in the index wins; otherwise the most specific guess
        is returned so the caller can report it.

        Args:
            info: The child class
            index: All indexed classes by FQN

        Returns:
            Parent FQN, or None when the class has no parent
        """
        if info.extends is None:
            return None
        parent = info.extends
        if "\\" in parent:
            return parent.lstrip("\\")
        candidates = []
        if parent in info.uses:
            candidates.append(info.uses[parent])
        candidates.append(f"{info.namespace}\\{parent}")
        candidates.append(f"OPNsense\\Base\\{parent}")
        for candidate in candidates:
            if candidate in index:
                return candidate
        return candidates[0]

    def _merge_inherited(
        self, info: _ClassInfo, index: dict[str, _ClassInfo], warned: set[str]
    ) -> tuple[list[ApiEndpoint], str | None, str | None]:
        """Merge a class's actions with those of its ancestors.

        Own actions come first, then each ancestor's, nearest first; a name already present
        (case-insensitive, as PHP method names are) is skipped, so overrides win. Model
        properties come from the nearest class that declares them.

        Args:
            info: The concrete class
            index: All indexed classes by FQN
            warned: FQNs already reported as unresolved (updated in place)

        Returns:
            Tuple of (endpoints, model_class, model_name)
        """
        endpoints: list[ApiEndpoint] = []
        declaring: list[int] = []
        chain: list[_ClassInfo] = []
        seen: set[str] = set()
        # Equivalent mutant: first pass computes '' or current.x.
        model_class: str | None = None  # pragma: no mutate
        # Equivalent mutant: first pass computes '' or current.x.
        model_name: str | None = None  # pragma: no mutate
        visited: set[str] = set()
        current: _ClassInfo | None = info

        while current is not None and current.fqn not in visited:
            visited.add(current.fqn)
            chain.append(current)
            for endpoint in current.endpoints:
                if endpoint.name.lower() not in seen:
                    seen.add(endpoint.name.lower())
                    endpoints.append(self._with_chain_helpers(endpoint, current, index))
                    declaring.append(len(chain) - 1)
            model_class = model_class or current.model_class
            model_name = model_name or current.model_name

            parent_fqn = self._resolve_parent(current, index)
            if parent_fqn is None:
                break
            current = index.get(parent_fqn)
            if current is None and parent_fqn != _MVC_ROOT_CONTROLLER and parent_fqn not in warned:
                warned.add(parent_fqn)
                logger.warning(
                    "Parent class %s of %s not found; inherited actions are missing",
                    parent_fqn,
                    info.fqn,
                )

        return (
            self._with_body_facts(endpoints, declaring, chain, model_name),
            model_class,
            model_name,
        )

    def _with_body_facts(
        self,
        endpoints: list[ApiEndpoint],
        declaring: list[int],
        chain: list[_ClassInfo],
        model_name: str | None,
    ) -> list[ApiEndpoint]:
        """Record the body key and item path each action's PHP names.

        The PHP comes first (ADR-0002): the first ``addBase``/``setBase`` call the action
        reaches, directly or through the methods it calls, names the body key; an action that
        reads ``getPost(static::$internalModelName)`` reads the controller's model name. An
        action that names none keeps ``body_key`` None for the generator's name fallback.

        Args:
            endpoints: The merged endpoints, nearest class first
            declaring: Position in ``chain`` of the class that declares each endpoint
            chain: The concrete class followed by its ancestors
            model_name: ``$internalModelName`` of the controller, when declared

        Returns:
            The endpoints, replaced where the PHP names a key or a path
        """
        methods = [info.facts for info in chain]
        result: list[ApiEndpoint] = []
        for endpoint, level in zip(endpoints, declaring, strict=True):
            found = follow(f"{endpoint.name.lower()}action", level, methods)
            call = self._primary_call(found.calls)
            body_call = call if call and call.kind in ("add", "set") and call.key else None
            body_key = self._body_key(body_call, found.reads, model_name)
            result.append(
                replace(
                    endpoint,
                    body_key=body_key,
                    body_key_from_php=body_key is not None,
                    base_call=call.kind if call else None,
                    item_path=call.path if call else None,
                    response_key=call.key if call and call.kind == "get" else None,
                )
            )
        return result

    @staticmethod
    def _primary_call(calls: list[BaseCall]) -> BaseCall | None:
        """Pick the call an action is about: a mutation, else a read, else a search.

        An action may read the item before it saves it (``getBase`` then ``setBase``); what it
        returns or accepts is described by the mutation.
        """
        for kinds in (("add", "set"), ("get",), ("search",)):
            for call in calls:
                if call.kind in kinds:
                    return call
        return None

    @staticmethod
    def _body_key(
        call: BaseCall | None, reads: list[str | None], model_name: str | None
    ) -> str | None:
        """Pick the body key from a base call, else from a read of the model's own key."""
        if call is not None:
            return call.key
        # A literal read counts only when it is the model's own key: other single-argument
        # reads (``getPost("address")``) are flat fields, not a wrapper around the model.
        return next((model_name for read in reads if read in (None, model_name)), None)

    def _with_chain_helpers(
        self, endpoint: ApiEndpoint, declaring: _ClassInfo, index: dict[str, _ClassInfo]
    ) -> ApiEndpoint:
        """Re-decide an action's methods with the helpers of the whole parent chain.

        An action can delegate to a helper declared in a parent class (``addBase``,
        ``downloadRulesBase``); the helper's request-method check then governs the action.

        Args:
            endpoint: Endpoint parsed from ``declaring``
            declaring: The class that declares the action
            index: All indexed classes by FQN

        Returns:
            The endpoint, replaced when a parent's helper changes the decision
        """
        helpers: dict[str, frozenset[str] | None] = {}
        visited: set[str] = set()
        current: _ClassInfo | None = declaring
        while current is not None and current.fqn not in visited:
            visited.add(current.fqn)
            for name, gate in current.helper_gates.items():
                helpers.setdefault(name, gate)
            if current is not declaring:
                # ``parent::setAction()`` delegates to the parent's action
                for name, gate in current.action_gates.items():
                    helpers.setdefault(name, gate)
            parent = self._resolve_parent(current, index)
            current = index.get(parent) if parent else None
        body = declaring.bodies.get(endpoint.name.lower())
        if body is None or helpers == declaring.helper_gates:
            return endpoint
        method, methods, from_php = self._decide_methods(endpoint.name, gate_of(body, helpers))
        return replace(endpoint, method=method, methods=methods, method_from_php=from_php)

    def _extract_endpoints(self, content: str) -> list[ApiEndpoint]:
        """Extract all action methods from controller content.

        Args:
            content: PHP file content

        Returns:
            List of ApiEndpoint objects
        """
        return self._scan(content)[0]

    def _scan(
        self, content: str
    ) -> tuple[
        list[ApiEndpoint],
        dict[str, str],
        dict[str, frozenset[str] | None],
        dict[str, frozenset[str] | None],
        dict[str, MethodFacts],
    ]:
        """Extract the actions, their blanked bodies, the gates and the facts of all methods.

        Args:
            content: PHP file content

        Returns:
            Tuple of (endpoints, action bodies, helper gates, action gates, facts), the dicts
            keyed by lower-case name (facts by the full method name, ``addjobaction``)
        """
        clean = blank_literals(content)
        facts: dict[str, MethodFacts] = {}
        helper_gates: dict[str, frozenset[str] | None] = {}
        for helper in self.HELPER_PATTERN.finditer(clean):
            body = self._extract_method_body(clean, helper.end())
            if body:
                facts.setdefault(
                    helper.group(1).lower(),
                    scan_body(self._raw_method_body(content, clean, helper.end()), body),
                )
            if helper.group(1).endswith("Action"):
                continue
            if body:
                helper_gates[helper.group(1).lower()] = gate_of(body)

        endpoints: list[ApiEndpoint] = []
        bodies: dict[str, str] = {}
        action_gates: dict[str, frozenset[str] | None] = {}

        for match in self.METHOD_PATTERN.finditer(content):
            method_name = match.group(1)
            params_str = match.group(2).strip()

            # Remove 'Action' suffix
            endpoint_name = method_name.replace("Action", "")

            parameters = self._parse_parameters(params_str)
            optional_parameters = self._parse_optional_parameters(params_str)
            description = self._extract_description(content, method_name)

            body = self._extract_method_body(clean, match.end())
            bodies.setdefault(endpoint_name.lower(), body)
            gate = gate_of(body, helper_gates)
            action_gates.setdefault(method_name.lower(), gate)
            http_method, methods, from_php = self._decide_methods(endpoint_name, gate)

            endpoints.append(
                ApiEndpoint(
                    name=endpoint_name,
                    method=http_method,
                    description=description,
                    parameters=parameters,
                    optional_parameters=optional_parameters,
                    methods=methods,
                    method_from_php=from_php,
                )
            )

        return endpoints, bodies, helper_gates, action_gates, facts

    @staticmethod
    def _raw_method_body(content: str, clean: str, signature_end: int) -> str:
        """Return the body that ``_extract_method_body(clean, ...)`` finds, as written.

        Args:
            content: PHP file content
            clean: The same content with literals blanked (same length)
            signature_end: Index just after the method signature match

        Returns:
            The body text with its string literals, or an empty string when there is no body
        """
        body = ControllerParser._extract_method_body(clean, signature_end)
        if not body:
            return ""
        start = clean.find("{", signature_end)
        return content[start : start + len(body)]

    @staticmethod
    def _extract_method_body(content: str, signature_end: int) -> str:
        """Return the brace-matched body of the method whose signature ends at ``signature_end``.

        Args:
            content: PHP file content
            signature_end: Index just after the method signature match

        Returns:
            The body text, or an empty string for a method without a body (abstract/interface).
            With unbalanced braces, the rest of the file is returned.
        """
        brace = content.find("{", signature_end)
        semicolon = content.find(";", signature_end)
        if brace == -1 or (semicolon != -1 and semicolon < brace):
            return ""
        depth = 0
        for index in range(brace, len(content)):
            char = content[index]
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return content[brace : index + 1]
        return content[brace:]

    def _decide_methods(
        self, endpoint_name: str, gate: frozenset[str] | None
    ) -> tuple[str, list[str], bool]:
        """Decide the primary method and accepted methods of an action.

        What the PHP body states comes first; the action name is only a fallback (ADR-0002).

        Args:
            endpoint_name: Action name without the ``Action`` suffix
            gate: Methods the body acts on, or None when it states none

        Returns:
            Tuple of (primary method, all accepted methods, whether the PHP stated them)
        """
        guess = self._guess_http_method(endpoint_name)
        if gate is None:
            # ``search*`` and ``find*`` with no request-method check are served over both.
            if endpoint_name.lower().startswith(("search", "find")):
                return guess, [GET, POST], False
            return guess, [guess], False
        if gate == ALL_METHODS:
            return guess, [GET, POST], True
        (only,) = gate
        return only, [only], True

    @staticmethod
    def _parse_signature(params_str: str) -> list[tuple[str, bool]]:
        """Parse a signature into ``(name, has_default)`` pairs in order.

        Args:
            params_str: Parameter string from method signature

        Returns:
            List of (parameter name, has PHP default) tuples
        """
        return [
            (m.group(1), m.group(2) is not None) for m in re.finditer(r"\$(\w+)\s*(=)?", params_str)
        ]

    def _parse_parameters(self, params_str: str) -> list[str]:
        """Parse method parameters from parameter string.

        Args:
            params_str: Parameter string from method signature

        Returns:
            List of parameter names
        """
        return [name for name, _ in self._parse_signature(params_str)]

    def _parse_optional_parameters(self, params_str: str) -> list[str]:
        """Return the longest trailing run of parameters that have a PHP default.

        Args:
            params_str: Parameter string from method signature

        Returns:
            List of optional parameter names, in signature order
        """
        optional: list[str] = []
        for name, has_default in reversed(self._parse_signature(params_str)):
            if not has_default:
                break
            optional.append(name)
        optional.reverse()
        return optional

    def _guess_http_method(self, endpoint_name: str) -> str:
        """Guess the HTTP method from the action name; the fallback when the PHP states none.

        A GET keyword counts when it starts the name or is a whole word of it
        (``getItem``, ``carpStatus``), not when it merely occurs inside a word
        (``saveWidgets``, ``updateBlocklist``).

        Args:
            endpoint_name: Name of the endpoint

        Returns:
            'GET' or 'POST'
        """
        # 'search' and 'find' are not listed: they are decided from the action body
        # (see _decide_methods), GET+POST unless the body gates on a method.
        lowered = endpoint_name.lower()
        words = {w.lower() for w in re.findall(r"[A-Z]?[a-z0-9]+|[A-Z]+(?![a-z])", endpoint_name)}
        words.update(re.split(r"[_\W]+", lowered))
        if any(word.startswith(_GET_KEYWORDS) for word in words):
            return GET
        # An all-lowercase name cannot be split into words, so a keyword at its end counts.
        if endpoint_name == lowered and lowered.endswith(_GET_KEYWORDS):
            return GET

        # Anything that is not GET-like is POST: OPNsense mutations (set, add, del,
        # save, toggle, reconfigure, ...) are all POST, and POST is the safe default.
        return POST

    def _extract_description(self, content: str, method_name: str) -> str:
        """Extract description from docblock comment before method.

        Args:
            content: PHP file content
            method_name: Method name to find

        Returns:
            Description string or empty string
        """
        # Find the method position
        method_pattern = rf"public\s+function\s+{method_name}"
        match = re.search(method_pattern, content)
        if not match:
            return ""

        # Only a docblock directly above the method describes it; one further up belongs to
        # an earlier method or to the class.
        before_method = content[: match.start()]
        docblock_matches = list(self.DOCBLOCK_PATTERN.finditer(before_method))
        if not docblock_matches:
            return ""
        last_docblock = docblock_matches[-1]
        if not self.DOCBLOCK_GAP.fullmatch(before_method[last_docblock.end() :]):
            return ""

        # Extract first meaningful line (skip @tags)
        for line in last_docblock.group(1).split("\n"):
            line = line.strip().lstrip("*").strip()
            if line and not line.startswith("@"):
                return line

        return ""

    def parse_directory(self, directory: Path) -> list[ApiController]:
        """Parse all controller files in a directory recursively.

        Args:
            directory: Directory containing controller files

        Returns:
            List of ApiController objects
        """
        controllers: list[ApiController] = []

        if not directory.exists():
            return controllers

        # Pass 1: index every class. Sorted, because rglob yields filesystem order,
        # which differs between machines and would reorder the spec (#138).
        index: dict[str, _ClassInfo] = {}
        for php_file in sorted(directory.rglob("*.php")):
            info = self._parse_class_file(php_file)
            if info:
                index[info.fqn] = info

        # Pass 2: emit concrete Api controllers with their inherited actions merged in.
        warned: set[str] = set()
        for info in index.values():
            if info.is_abstract or "Api" not in info.path.parts:
                continue
            if not info.path.name.endswith("Controller.php") or not info.name.endswith(
                "Controller"
            ):
                continue
            endpoints, model_class, model_name = self._merge_inherited(info, index, warned)
            controller = self._to_controller(info, endpoints, model_class, model_name)
            if controller:
                controllers.append(controller)

        return controllers
