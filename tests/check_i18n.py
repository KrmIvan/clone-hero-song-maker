"""Comprueba que todos los textos traducibles (tr("...")) tienen traducción al inglés con los mismos marcadores."""

import ast
import string
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from chartmaker.i18n import EN  # noqa: E402


def fields(text: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(text) if f}


errors = []
used = set()
for path in [*(ROOT / "chartmaker").glob("*.py"), ROOT / "tools" / "post_install.py"]:
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Name) and node.id == "tr" and isinstance(node.ctx, ast.Store):
            errors.append(f"{path.name}:{node.lineno}: variable llamada 'tr' (tapa la función de traducción)")
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "tr" and node.args:
            arg = node.args[0]
            if not (isinstance(arg, ast.Constant) and isinstance(arg.value, str)):
                continue  # p. ej. tr(label) con etiquetas de una lista: se comprueban abajo
            key = arg.value
            used.add(key)
            if key not in EN:
                errors.append(f"{path.name}:{node.lineno}: sin traducción: {key!r}")
            elif fields(key) != fields(EN[key]):
                errors.append(f"{path.name}:{node.lineno}: marcadores distintos: {key!r}")
# textos que se traducen a través de variables
for key in ["Fácil", "Media", "Difícil", "Experto", "Solo de guitarra", "Intro", "Outro", "Estribillo", "Verso",
            "Pre-estribillo", "Riff", "Puente"]:
    used.add(key)
    if key not in EN:
        errors.append(f"sin traducción: {key!r}")
unused = sorted(set(EN) - used)
print("\n".join(errors) or f"OK: {len(used)} textos traducidos")
if unused:
    print("Sin usar:", unused)
sys.exit(1 if errors else 0)
