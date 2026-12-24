"""Work out which HTTP methods a PHP action acts on, from the checks in its body.

OPNsense actions state their method in code: ``if ($this->request->isPost()) { ... }`` or an
early ``if (!$this->request->isPost()) { return [...]; }``. This module reads those checks
with regular expressions (no PHP parser) and answers "which of GET and POST does the action
do work for". Everything here works on text whose comments and string contents were blanked
by :func:`blank_literals`, so quotes, braces and keywords inside literals cannot confuse it.
"""

import re
from collections.abc import Mapping

GET = "GET"
POST = "POST"
ALL_METHODS: frozenset[str] = frozenset({GET, POST})

# A request-method check on the controller's request object.
_CHECK = re.compile(r"\$this\s*->\s*request\s*->\s*(isPost|isGet)\s*\(\s*\)")
_CHECK_FULL = re.compile(_CHECK.pattern + r"\Z")
# A check for a request method other than GET and POST: never true for either.
_OTHER_METHOD = re.compile(
    r"\$this\s*->\s*request\s*->\s*is(?:Options|Put|Delete|Head|Patch)\s*\(\s*\)\Z"
)
# One branch of an if chain: ``if (``, ``elseif (``, ``else if (`` or ``else``.
_BRANCH = re.compile(r"\s*(?:(?:else\s*if|elseif|if)\s*\(|else\b)")
_BLOCK_START = re.compile(r"(?:if|elseif|else|foreach|for|while|switch|try|do|catch|finally)\b")
_CONTINUATION = re.compile(r"\s*(?:else|elseif|catch|finally)\b")
_DO_CONTINUATION = re.compile(r"\s*while\b")
_EXIT = re.compile(r"(?:return|throw|exit|die)\b")
# A call to a method of the controller itself: ``$this->name(``, ``self::name(``.
_OWN_CALL = re.compile(r"(?:\$this|self|static|parent)\s*(?:->|::)\s*(\w+)\s*\(")
# Anything that does real work: a method or static call, an object, or a call to a function
# other than the side-effect-free ones that build a literal result.
_MEMBER = re.compile(r"->|::")
_NEW = re.compile(r"\bnew\b")
_FUNCTION_CALL = re.compile(
    r"(?<![\w$>:\\])(?!(?:array|gettext|isset|empty|if|elseif|foreach|while|for|switch|catch|"
    r"return|throw|list|new|function|fn)\b)[A-Za-z_\\][\w\\]*\s*\("
)
# Shaping the HTTP response (status code, headers) is how an action rejects a request.
_RESPONSE_ONLY = re.compile(r"\$this\s*->\s*response\s*->[^;]*;?\Z")
_NEW_ASSIGNMENT = re.compile(r"\$\w+\s*=\s*new\s+[\w\\]+\s*\([^()]*\)\s*;?\Z")


def blank_literals(text: str) -> str:
    """Return ``text`` with comments and string contents replaced by spaces.

    The result has the same length, so an index into it is an index into ``text``. Quotes of
    string literals are kept, newlines are kept, and a ``#[Attribute]`` is not a comment.

    Args:
        text: PHP source

    Returns:
        The blanked text
    """
    out = list(text)
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        nxt = text[index + 1] if index + 1 < length else ""
        if char == "/" and nxt == "*":
            end = text.find("*/", index + 2)
            end = length if end == -1 else end + 2
            _blank(out, text, index, end)
            index = end
        elif (char == "/" and nxt == "/") or (char == "#" and nxt != "["):
            end = text.find("\n", index)
            end = length if end == -1 else end
            _blank(out, text, index, end)
            index = end
        elif char in "'\"":
            end = index + 1
            while end < length and text[end] != char:
                end += 2 if text[end] == "\\" else 1
            _blank(out, text, index + 1, min(end, length))
            index = end + 1
        else:
            index += 1
    return "".join(out)


def _blank(out: list[str], text: str, start: int, end: int) -> None:
    """Replace ``text[start:end]`` in ``out`` by spaces, keeping newlines."""
    for position in range(start, end):
        if text[position] != "\n":
            out[position] = " "


def match_bracket(text: str, start: int) -> int:
    """Return the index of the bracket closing the one at ``text[start]``, or ``len(text)``."""
    opening = text[start]
    closing = {"(": ")", "[": "]", "{": "}"}[opening]
    depth = 0
    for index in range(start, len(text)):
        if text[index] == opening:
            depth += 1
        elif text[index] == closing:
            depth -= 1
            if depth == 0:
                return index
    return len(text)


def split_statements(inner: str) -> list[str]:
    """Split the text of a block into its top-level statements.

    A control statement (``if`` with its ``elseif``/``else`` chain, loops, ``try``) is one
    statement, whatever it contains.

    Args:
        inner: Text between the braces of a block, literals blanked

    Returns:
        The statements, without empty ones
    """
    statements: list[str] = []
    depth = 0
    start = 0
    for index, char in enumerate(inner):
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
            if char == "}" and depth == 0 and _ends_block_statement(inner, start, index):
                statements.append(inner[start : index + 1])
                start = index + 1
        elif char == ";" and depth == 0:
            statements.append(inner[start : index + 1])
            start = index + 1
    statements.append(inner[start:])
    return [s.strip() for s in statements if s.strip()]


def _ends_block_statement(inner: str, start: int, close: int) -> bool:
    """Whether the ``}`` at ``close`` ends the control statement that began at ``start``."""
    head = inner[start : close + 1].lstrip()
    if not _BLOCK_START.match(head):
        return False
    rest = inner[close + 1 :]
    if _CONTINUATION.match(rest):
        return False
    return not (head.startswith("do") and _DO_CONTINUATION.match(rest))


def parse_chain(statement: str) -> list[tuple[str | None, str]] | None:
    """Parse an ``if`` statement into ``(condition, block)`` branches.

    Args:
        statement: One top-level statement, literals blanked

    Returns:
        The branches in order (``condition`` is None for ``else``), or None when the statement
        is not an ``if`` chain written with braces or a single statement.
    """
    if not re.match(r"if\s*\(", statement):
        return None
    branches: list[tuple[str | None, str]] = []
    position = 0
    while True:
        branch = _BRANCH.match(statement, position)
        if not branch:
            break
        condition: str | None = None
        position = branch.end()
        if branch.group().endswith("("):
            close = match_bracket(statement, branch.end() - 1)
            condition = statement[branch.end() : close]
            position = close + 1
        while position < len(statement) and statement[position].isspace():
            position += 1
        if position < len(statement) and statement[position] == "{":
            close = match_bracket(statement, position)
            block = statement[position + 1 : close]
            position = close + 1
        else:
            end = statement.find(";", position)
            end = len(statement) - 1 if end == -1 else end
            block = statement[position : end + 1]
            position = end + 1
        branches.append((condition, block))
        if condition is None:
            break
    return branches


def _split_operator(expr: str, operators: tuple[str, ...]) -> list[str]:
    """Split ``expr`` at the given operators that sit outside any brackets."""
    parts: list[str] = []
    depth = 0
    start = 0
    index = 0
    while index < len(expr):
        char = expr[index]
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif depth == 0:
            for operator in operators:
                if expr.startswith(operator, index):
                    parts.append(expr[start:index])
                    index += len(operator)
                    start = index
                    break
            else:
                index += 1
                continue
            continue
        index += 1
    parts.append(expr[start:])
    return parts


def methods_of(condition: str, *, definite: bool) -> frozenset[str]:
    """Evaluate which methods make ``condition`` true.

    With ``definite`` False the result is the methods the condition *can* be true for: an
    unrelated test counts as true. With ``definite`` True it is the methods the condition is
    *always* true for: an unrelated test counts as false.

    Args:
        condition: Text of an ``if`` condition, literals blanked
        definite: Which of the two sets to compute

    Returns:
        A subset of ``ALL_METHODS``
    """
    expr = condition.strip()
    ors = _split_operator(expr, ("||", " or "))
    if len(ors) > 1:
        return frozenset().union(*(methods_of(part, definite=definite) for part in ors))
    ands = _split_operator(expr, ("&&", " and "))
    if len(ands) > 1:
        result = ALL_METHODS
        for part in ands:
            result = result & methods_of(part, definite=definite)
        return result
    if expr.startswith("!") and not expr.startswith("!="):
        return ALL_METHODS - methods_of(expr[1:], definite=not definite)
    if expr.startswith("(") and match_bracket(expr, 0) == len(expr) - 1:
        return methods_of(expr[1:-1], definite=definite)
    check = _CHECK_FULL.match(expr)
    if check:
        return frozenset({POST if check.group(1) == "isPost" else GET})
    if _OTHER_METHOD.match(expr):
        return frozenset()
    return frozenset() if definite else ALL_METHODS


def _is_pure(text: str) -> bool:
    """Whether ``text`` only builds literals: no member access, object or function call."""
    return not (_MEMBER.search(text) or _NEW.search(text) or _FUNCTION_CALL.search(text))


def _helper_gate(text: str, helpers: Mapping[str, frozenset[str] | None]) -> frozenset[str]:
    """Methods allowed by the gated helpers of this controller that ``text`` calls."""
    gate = ALL_METHODS
    for call in _OWN_CALL.finditer(text):
        helper = helpers.get(call.group(1).lower())
        if helper is not None:
            gate = gate & helper
    return gate


def _is_heavy(statement: str) -> bool:
    """Whether a statement does work, as opposed to preparing or returning a literal."""
    if re.match(r"throw\b", statement):
        return False
    if _is_pure(statement):
        return False
    return not (_NEW_ASSIGNMENT.match(statement) or _RESPONSE_ONLY.match(statement))


def _is_heavy_block(block: str) -> bool:
    """Whether any statement of a block does work."""
    return any(_is_heavy(statement) for statement in split_statements(block))


def _block_exits(statements: list[str]) -> bool:
    """Whether a block leaves the action: a top-level ``return``, ``throw``, ``exit`` or ``die``."""
    return any(_EXIT.match(statement) for statement in statements)


def _strip_braces(body: str) -> str:
    """Return the text inside the outer braces of a method body."""
    text = body.strip()
    if text.startswith("{"):
        text = text[1:]
        if text.endswith("}"):
            text = text[:-1]
    return text


def gate_of(
    body: str, helpers: Mapping[str, frozenset[str] | None] | None = None
) -> frozenset[str] | None:
    """Return the methods an action body acts on.

    Statements that only prepare or return a literal do not count as work. A request-method
    check that wraps the work restricts the action to that method; a check whose block
    only rejects the request and returns is a guard that restricts what follows it. When
    work also happens outside any check, the action acts on every method (the
    ``core/firmware/status`` shape: POST adds a probe, GET does the rest).

    Args:
        body: Brace-matched method body, literals blanked
        helpers: Gates of the controller's other methods (lower-case name to the methods the
            helper acts on, or None when it has no check); a call to one of them gates the
            statement that makes it

    Returns:
        The methods the action does work for, or None when the body states none (it has no
        request-method check and calls no gated helper).
    """
    known = helpers or {}
    continuation = ALL_METHODS
    work: set[str] = set()
    fallback: set[str] = set()
    declared = False
    checked = False
    limit = ALL_METHODS

    for statement in split_statements(_strip_braces(body)):
        chain = parse_chain(statement)
        if chain is None or not any(c is not None and _CHECK.search(c) for c, _ in chain):
            if _is_heavy(statement):
                gate = _helper_gate(statement, known)
                limit = limit & gate
                declared = declared or gate != ALL_METHODS
                # Calls before the first request-method check (taking a lock, refusing a
                # read-only system) set the action up; they are not its work.
                if checked or gate != ALL_METHODS:
                    work |= continuation & gate
            continue
        declared = checked = True
        continuation = _walk_chain(chain, continuation, work, fallback, known)

    # A gated helper does the action's effect; whatever else the body does around the call
    # (an audit message, a reload) follows it.
    work = (work or fallback) & limit
    if not declared or not work:
        return None
    return frozenset(work)


def _walk_chain(
    chain: list[tuple[str | None, str]],
    continuation: frozenset[str],
    work: set[str],
    fallback: set[str],
    helpers: Mapping[str, frozenset[str] | None],
) -> frozenset[str]:
    """Account for one method-checking ``if`` chain; return the methods that run past it."""
    possible_before: frozenset[str] = frozenset()
    definite_before: frozenset[str] = frozenset()
    leaving: frozenset[str] = frozenset()
    for condition, block in chain:
        if condition is None:
            possible = ALL_METHODS - definite_before
            definite = ALL_METHODS - possible_before
        else:
            possible = methods_of(condition, definite=False) - definite_before
            definite = methods_of(condition, definite=True) - possible_before
        statements = split_statements(block)
        exits = _block_exits(statements)
        entry = possible & continuation
        heavy = [s for s in statements if _is_heavy(s)]
        if heavy:
            gate = ALL_METHODS
            for statement in heavy:
                gate = gate & _helper_gate(statement, helpers)
            work |= entry & gate
        elif condition is not None and possible != ALL_METHODS:
            # A branch that only returns a literal is either the whole action
            # (``if (isPost()) { return 1; }``) or a rejection (``if (!isPost()) { return
            # $failed; }``); which one depends on whether work follows.
            fallback |= entry
        if exits:
            leaving = leaving | (definite & continuation)
        possible_before = possible_before | (
            methods_of(condition, definite=False) if condition is not None else ALL_METHODS
        )
        definite_before = definite_before | (
            methods_of(condition, definite=True) if condition is not None else frozenset()
        )
    # ``if (isPost()) { ...set up... } else { ...default... }``: the else only rejects, and
    # what follows consumes what the gated branch set up.
    last_condition, last_block = chain[-1]
    if last_condition is None and len(chain) > 1 and not _is_heavy_block(last_block):
        taken = frozenset().union(
            *(methods_of(c, definite=False) for c, _ in chain[:-1] if c is not None)
        )
        if taken != ALL_METHODS:
            return (continuation - leaving) & taken
    return continuation - leaving
