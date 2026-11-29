"""Monta a pasta estática _site/ para GitHub Pages e servidor local (app/* + data/)."""

from __future__ import annotations

from pathlib import Path
import shutil


def build_site(root: Path | None = None) -> Path:
    base = root if root is not None else Path(__file__).resolve().parent.parent
    out = base / "_site"
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base / "app", out)
    shutil.copytree(base / "data", out / "data")
    # Desativa Jekyll no GitHub Pages para não ignorar arquivos
    (out / ".nojekyll").write_text("", encoding="utf-8")
    return out


if __name__ == "__main__":
    dest = build_site()
    print(f"Site estático montado em: {dest}")
