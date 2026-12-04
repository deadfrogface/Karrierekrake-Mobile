"""Import rules between the systems (see ARCHITECTURE.md). Fails as soon as a forbidden import comes back."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "karrierekrake_app"
PKG = "karrierekrake_app"
STEM = ("core", "search", "integrations", "guenther")  # shared with the desktop app

# system -> systems of the phone app it may import (package entry only); "contracts" is always allowed
ALLOWED = {
    "contracts": set(),
    "android": set(),
    "billing": {"android"},
    "purchase": set(),
    "cloud_ai": set(),
    "keystore": set(),
    "services": set(),
    "wiring": {"services", "purchase", "cloud_ai", "keystore"},
    "ui": {"android", "cloud_ai"},
    "app": {"ui", "wiring", "billing"},
    "__main__": {"app"},
}
NO_TOGA = {"contracts", "android", "billing", "purchase", "cloud_ai", "keystore", "services", "wiring"}


def _system(path: Path) -> str:
    rel = path.relative_to(APP).parts
    return rel[0] if len(rel) > 1 else rel[0].removesuffix(".py")


def _imports(path: Path) -> list[str]:
    names = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.append(node.module)
            if node.module == PKG:
                names += [f"{PKG}.{a.name}" for a in node.names]
    return names


def _app_files():
    return [p for p in APP.rglob("*.py") if p.name != "__init__.py" or p.parent != APP]


def test_every_app_module_belongs_to_a_known_system():
    assert {_system(p) for p in _app_files()} <= set(ALLOWED)


def test_systems_only_use_allowed_systems_through_their_entry():
    problems = []
    for path in _app_files():
        own = _system(path)
        for name in _imports(path):
            parts = name.split(".")
            if parts[0] != PKG or len(parts) < 2 or parts[1] in (own, "contracts"):
                continue
            if parts[1] not in ALLOWED[own]:
                problems.append(f"{path.relative_to(ROOT)}: {own} → {name}")
            elif len(parts) > 2 and not (own == "app" and parts[1] == "ui"):  # app builds the screens
                problems.append(f"{path.relative_to(ROOT)}: reaches into {name}")
    assert problems == []


def test_core_and_adapters_have_no_toga():
    bad = [f"{p.relative_to(ROOT)}: {n}" for p in _app_files() if _system(p) in NO_TOGA
           for n in _imports(p) if n.split(".")[0] == "toga"]
    assert bad == []


def test_only_android_talks_to_chaquopy():
    bad = [f"{p.relative_to(ROOT)}: {n}" for p in _app_files() if _system(p) != "android"
           for n in _imports(p) if n.split(".")[0] == "java"]
    assert bad == []


def test_only_cloud_ai_reaches_the_core_cloud_code():
    bad = [f"{p.relative_to(ROOT)}: {n}" for p in _app_files() if _system(p) != "cloud_ai"
           for n in _imports(p) if n in ("core.cloud_ai", "core.cover_quality")]
    assert bad == []


def test_shared_desktop_stem_knows_nothing_of_the_phone():
    bad = []
    for package in STEM:
        for path in (ROOT / package).rglob("*.py"):
            bad += [f"{path.relative_to(ROOT)}: {n}" for n in _imports(path)
                    if n.split(".")[0] in ("toga", "java", PKG)]
    assert bad == []
