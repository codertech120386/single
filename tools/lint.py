"""A small stdlib linter: the checks a CI lint step usually makes, with no pip install.

Fails on: a file that does not parse, an unused import, a line over 120 characters, trailing
whitespace, a tab used for indentation, and a missing newline at the end of a file.
"""
import ast
import pathlib
import sys

MAX = 120


def unused_imports(tree: ast.AST) -> list:
    imported = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                imported[(a.asname or a.name).split(".")[0]] = node.lineno
        elif isinstance(node, ast.ImportFrom):
            for a in node.names:
                imported[a.asname or a.name] = node.lineno
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    used |= {n.value.id for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)}
    return sorted((line, name) for name, line in imported.items() if name not in used)


def lint(path: pathlib.Path) -> list:
    text = path.read_text()
    out = []
    try:
        tree = ast.parse(text, str(path))
    except SyntaxError as e:
        return [f"{path}:{e.lineno}: does not parse: {e.msg}"]
    for line, name in unused_imports(tree):
        out.append(f"{path}:{line}: '{name}' imported but unused")
    for i, line in enumerate(text.split("\n"), 1):
        if len(line) > MAX:
            out.append(f"{path}:{i}: line is {len(line)} characters (max {MAX})")
        if line != line.rstrip():
            out.append(f"{path}:{i}: trailing whitespace")
        if line.startswith("\t"):
            out.append(f"{path}:{i}: indented with a tab")
    if text and not text.endswith("\n"):
        out.append(f"{path}: no newline at the end of the file")
    return out


def main(root: str) -> int:
    files = sorted(p for p in pathlib.Path(root).rglob("*.py") if "__pycache__" not in p.parts)
    problems = [p for f in files for p in lint(f)]
    for p in problems:
        print(p)
    print(f"lint: {len(files)} files, {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
