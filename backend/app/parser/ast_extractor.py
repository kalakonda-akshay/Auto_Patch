import re
from collections.abc import Callable
from dataclasses import dataclass, field

import tree_sitter_python
from tree_sitter import Language, Node, Parser

PY_LANGUAGE = Language(tree_sitter_python.language())
ROUTE_DECORATOR_RE = re.compile(
    r"""@\s*[A-Za-z_][A-Za-z0-9_]*\.(get|post|put|delete|patch|options|head)\(\s*["']([^"']+)["']""",
    re.IGNORECASE,
)
HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


@dataclass
class ExtractedFunction:
    name: str
    start_line: int
    end_line: int
    decorators: list[str] = field(default_factory=list)
    route: str | None = None
    code: str = ""


@dataclass
class ExtractedFileContext:
    file_path: str
    imports: list[str] = field(default_factory=list)
    functions: list[ExtractedFunction] = field(default_factory=list)
    nearby_helpers: list[ExtractedFunction] = field(default_factory=list)


def parse_unified_diff(diff_text: str) -> dict[str, list[tuple[int, int]]]:
    """Parse a unified diff and return 1-based changed line ranges per file."""
    changed_by_file: dict[str, list[tuple[int, int]]] = {}
    current_file: str | None = None

    for line in diff_text.splitlines():
        if line.startswith("+++ "):
            raw_path = line[4:].strip()
            if raw_path == "/dev/null":
                current_file = None
                continue
            if raw_path.startswith("b/"):
                raw_path = raw_path[2:]
            current_file = raw_path
            changed_by_file.setdefault(current_file, [])
        elif line.startswith("@@ ") and current_file is not None:
            match = HUNK_HEADER_RE.match(line)
            if match:
                start = int(match.group(1))
                count = int(match.group(2)) if match.group(2) is not None else 1
                end = start + max(count - 1, 0)
                changed_by_file[current_file].append((start, end))

    return changed_by_file


def _node_text(source_bytes: bytes, node: Node) -> str:
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _overlaps(start_a: int, end_a: int, ranges: list[tuple[int, int]]) -> bool:
    return any(start_a <= r_end and end_a >= r_start for r_start, r_end in ranges)


def _extract_route(decorators: list[str]) -> str | None:
    for dec in decorators:
        m = ROUTE_DECORATOR_RE.search(dec)
        if m:
            return f"{m.group(1).upper()} {m.group(2)}"
    return None


def _collect_identifiers(node: Node, source_bytes: bytes) -> set[str]:
    names: set[str] = set()
    stack = [node]
    while stack:
        cur = stack.pop()
        if cur.type == "identifier":
            names.add(_node_text(source_bytes, cur))
        stack.extend(cur.children)
    return names


def extract_context_from_source(
    file_path: str,
    source: str,
    changed_lines: list[tuple[int, int]],
) -> ExtractedFileContext:
    """Use tree-sitter to extract imports, changed functions/routes, and nearby helpers."""
    parser = Parser(PY_LANGUAGE)
    source_bytes = source.encode("utf-8")
    tree = parser.parse(source_bytes)
    root = tree.root_node

    imports: list[str] = []
    all_functions: list[tuple[ExtractedFunction, Node]] = []

    for child in root.children:
        if child.type in ("import_statement", "import_from_statement"):
            imports.append(_node_text(source_bytes, child).strip())
        elif child.type == "decorated_definition":
            decorators = [
                _node_text(source_bytes, sub).strip()
                for sub in child.children
                if sub.type == "decorator"
            ]
            func_node = next(
                (sub for sub in child.children if sub.type == "function_definition"),
                None,
            )
            if func_node is not None:
                name_node = func_node.child_by_field_name("name")
                name = _node_text(source_bytes, name_node) if name_node else "<unknown>"
                start_line = child.start_point[0] + 1
                end_line = child.end_point[0] + 1
                ef = ExtractedFunction(
                    name=name,
                    start_line=start_line,
                    end_line=end_line,
                    decorators=decorators,
                    route=_extract_route(decorators),
                    code=_node_text(source_bytes, child),
                )
                all_functions.append((ef, func_node))
        elif child.type == "function_definition":
            name_node = child.child_by_field_name("name")
            name = _node_text(source_bytes, name_node) if name_node else "<unknown>"
            start_line = child.start_point[0] + 1
            end_line = child.end_point[0] + 1
            ef = ExtractedFunction(
                name=name,
                start_line=start_line,
                end_line=end_line,
                decorators=[],
                route=None,
                code=_node_text(source_bytes, child),
            )
            all_functions.append((ef, child))

    matched: list[ExtractedFunction] = []
    matched_names: set[str] = set()
    referenced_ids: set[str] = set()

    for ef, fnode in all_functions:
        if _overlaps(ef.start_line, ef.end_line, changed_lines):
            matched.append(ef)
            matched_names.add(ef.name)
            referenced_ids |= _collect_identifiers(fnode, source_bytes)

    nearby_helpers = [
        ef
        for ef, _ in all_functions
        if ef.name not in matched_names and ef.name in referenced_ids
    ]

    return ExtractedFileContext(
        file_path=file_path,
        imports=imports,
        functions=matched,
        nearby_helpers=nearby_helpers,
    )


def extract_diff_context(
    diff_text: str,
    file_loader: Callable[[str], str | None],
) -> list[ExtractedFileContext]:
    """Extract AST context for all changed Python files in a unified diff."""
    changed = parse_unified_diff(diff_text)
    results: list[ExtractedFileContext] = []
    for file_path, ranges in changed.items():
        if not file_path.endswith(".py") or not ranges:
            continue
        source = file_loader(file_path)
        if source is None:
            continue
        results.append(extract_context_from_source(file_path, source, ranges))
    return results
