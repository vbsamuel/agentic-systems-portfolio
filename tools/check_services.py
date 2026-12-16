"""Check the reviewed service boundaries against source without executing agents."""

import ast
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "agentic_portfolio"
BOUNDARY = {
    "owner",
    "job",
    "entry",
    "ingress",
    "transition",
    "exit",
    "mutation",
    "observation",
    "recovery",
}
STRUCTURE = {"imports", "libraries", "surface", "cli"}


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key}")
        result[key] = value
    return result


def _external_calls(tree: ast.Module, module: str) -> list[str]:
    """Classify direct adapters used by this package without running their code."""
    calls = {
        "sqlite3.connect": "sqlite",
        "urlopen": "model_http",
        "build_opener": "model_http" if module == "model_adapter" else "catalog_http",
        "fcntl.flock": "lock",
        "msvcrt.locking": "lock",
    }
    dependencies = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = ast.unparse(node.func)
        if name in calls:
            dependencies.add(calls[name])
        if name == "subprocess.run":
            if not node.args:
                raise ValueError("unclassified subprocess argv")
            argv = node.args[0]
            if isinstance(argv, ast.Name) and argv.id in ("argv", "command"):
                dependencies.add("validator")
            elif ast.unparse(argv) == "['/usr/local/bin/local-model-chat', 'chat']":
                dependencies.add("local_chat")
            elif (
                isinstance(argv, ast.List)
                and argv.elts
                and isinstance(argv.elts[0], ast.Constant)
                and argv.elts[0].value in ("git", "ssh-keygen")
            ):
                dependencies.add("git" if argv.elts[0].value == "git" else "openssh")
            else:
                raise ValueError("unclassified subprocess executable")
    return sorted(dependencies)


def inspect_module(path: Path) -> dict[str, Any]:
    """Trace static imports, public Python entry symbols and the executable main guard."""
    tree = ast.parse(path.read_bytes(), filename=path.name)
    local: set[str] = set()
    libraries: set[str] = set()
    public: list[str] = []
    cli = False
    for node in ast.walk(tree):
        modules: list[str]
        if isinstance(node, ast.ImportFrom):
            if node.level > 1:
                raise ValueError(f"{path.name}: import outside package")
            prefix = f"{PACKAGE}." if node.level else ""
            name = (prefix + (node.module or "")).rstrip(".")
            modules = (
                [f"{PACKAGE}.{item.name}" for item in node.names]
                if name == PACKAGE
                else [name]
            )
        elif isinstance(node, ast.Import):
            modules = [item.name for item in node.names]
        else:
            continue
        for module in modules:
            if module.startswith(PACKAGE + "."):
                local.add(module.removeprefix(PACKAGE + "."))
            elif module == PACKAGE:
                local.add("__init__")
            else:
                libraries.add(module)
    for item in tree.body:
        if isinstance(
            item, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ) and not item.name.startswith("_"):
            public.append(item.name)
            if isinstance(item, ast.ClassDef):
                public.extend(
                    f"{item.name}.{member.name}"
                    for member in item.body
                    if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and not member.name.startswith("_")
                )
        if (
            isinstance(item, ast.If)
            and ast.unparse(item.test) == "__name__ == '__main__'"
        ):
            cli = any(
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Name)
                and call.func.id == "main"
                for call in ast.walk(item)
            )
            if not cli:
                raise ValueError(f"{path.name}: expected main() in CLI guard")
    return {
        "external": _external_calls(tree, path.stem),
        "imports": sorted(local),
        "libraries": sorted(libraries),
        "surface": sorted(public),
        "cli": cli,
    }


def _names(values: object, label: str) -> set[str]:
    if (
        not isinstance(values, list)
        or not all(isinstance(v, str) and v.strip() for v in values)
        or len(values) != len(set(values))
    ):
        raise ValueError(f"{label}: expected unique names")
    return set(values)


def check(root: Path = ROOT) -> None:
    """Reject missing owners, stale service links or unreviewed package changes."""
    data = json.loads(
        (root / "contracts/services.json").read_text(encoding="utf-8"),
        object_pairs_hook=_unique,
    )
    if not isinstance(data, dict) or set(data) != {"modules", "external"}:
        raise ValueError("expected modules and external registries")
    modules, external = data["modules"], data["external"]
    if not isinstance(modules, dict) or not isinstance(external, dict):
        raise ValueError("registries must be objects")
    base = root / "src" / PACKAGE
    paths = {
        ".".join(p.relative_to(base).with_suffix("").parts): p
        for p in base.rglob("*.py")
    }
    if not paths or set(paths) != set(modules):
        raise ValueError(
            f"module inventory mismatch: {sorted(set(paths) ^ set(modules))}"
        )
    if modules.keys() & external.keys():
        raise ValueError("ambiguous internal and external name")
    tests_on_disk = {p.name for p in (root / "tests").glob("test_*.py") if p.is_file()}
    used: set[str] = set()
    for name, contract in {**modules, **external}.items():
        fields = BOUNDARY | {"tests"}
        if name in modules:
            fields |= STRUCTURE | {"external"}
        if not isinstance(contract, dict) or set(contract) != fields:
            raise ValueError(f"{name}: missing or unexpected contract fields")
        for key in BOUNDARY:
            if not isinstance(contract[key], str) or not contract[key].strip():
                raise ValueError(f"{name}: invalid {key}")
        tests = _names(contract["tests"], name)
        if not tests or not tests <= tests_on_disk:
            raise ValueError(f"{name}: missing test file")
        if name in external:
            continue
        if contract["owner"] != f"{PACKAGE}.{name}":
            raise ValueError(f"{name}: invalid module owner")
        observed = inspect_module(paths[name])
        for key in STRUCTURE:
            if (
                type(contract[key]) is not type(observed[key])
                or contract[key] != observed[key]
            ):
                raise ValueError(f"{name}: {key} drift, observed {observed[key]}")
        entries = observed["surface"] if name != "__init__" else ["import"]
        if contract["entry"] not in entries or (
            observed["cli"] and "main" not in entries
        ):
            raise ValueError(f"{name}: unknown entry")
        if set(observed["imports"]) - modules.keys():
            raise ValueError(f"{name}: unresolved import")
        targets = _names(contract["external"], name)
        if targets != set(observed["external"]):
            raise ValueError(f"{name}: external service drift")
        if targets - external.keys():
            raise ValueError(f"{name}: unknown external dependency")
        used.update(targets)
    if used != set(external):
        raise ValueError(f"unreferenced services {sorted(set(external) - used)}")


def main() -> int:
    """Run the offline contract check from the repository checkout."""
    try:
        check()
    except (ValueError, SyntaxError, OSError) as exc:
        print(
            f"Service contract drift: {exc}. Review the source and update contracts/services.json.",
            file=sys.stderr,
        )
        return 1
    print("Service contracts match static package structure.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
