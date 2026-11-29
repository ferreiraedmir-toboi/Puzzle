"""Gera os ícones PNG (180x180 apple-touch-icon, 192x192, 512x512) e SVG do PWA em Python puro."""

from __future__ import annotations

from pathlib import Path
import struct
import zlib


def _chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def write_png(path: Path, width: int, height: int, rgba_rows: list[bytes]) -> None:
    raw = b"".join(b"\x00" + row for row in rgba_rows)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw, level=9))
        + _chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def render_icon_png(size: int) -> list[bytes]:
    """Desenha um ícone elegante 3x3 (Sudoku + Cruzadas) sem dependências externas."""
    # Fundo gradiente índigo profundo -> azul petróleo (opaco para iOS apple-touch-icon)
    rows: list[bytes] = []
    pad = int(size * 0.16)
    cell_area = size - 2 * pad
    gap = max(2, int(size * 0.032))
    tile = (cell_area - 2 * gap) // 3
    origin = (size - (3 * tile + 2 * gap)) // 2
    tile_r = max(3, int(tile * 0.18))

    # Matriz 3x3 de cores representando cruzadas + sudoku (bloco escuro, claro, destaque âmbar, esmeralda)
    palette = [
        [(248, 250, 252), (248, 250, 252), (30, 41, 59)],
        [(248, 250, 252), (245, 158, 11), (248, 250, 252)],
        [(16, 185, 129), (248, 250, 252), (248, 250, 252)],
    ]

    def in_round_rect(px: int, py: int, x0: int, y0: int, w: int, h: int, rad: int) -> bool:
        if px < x0 or px >= x0 + w or py < y0 or py >= y0 + h:
            return False
        dx = 0
        dy = 0
        if px < x0 + rad:
            dx = (x0 + rad) - px
        elif px >= x0 + w - rad:
            dx = px - (x0 + w - rad - 1)
        if py < y0 + rad:
            dy = (y0 + rad) - py
        elif py >= y0 + h - rad:
            dy = py - (y0 + h - rad - 1)
        return dx * dx + dy * dy <= rad * rad

    for y in range(size):
        row = bytearray(size * 4)
        ty = y / max(1, size - 1)
        for x in range(size):
            tx = x / max(1, size - 1)
            # Gradiente suave índigo/slate
            r = int(20 + 28 * tx + 10 * ty)
            g = int(28 + 38 * ty)
            b = int(68 + 68 * (1.0 - tx * 0.5) + 25 * ty)

            # Checa se está em uma das 9 peças da grade 3x3
            for gr in range(3):
                y0 = origin + gr * (tile + gap)
                if y < y0 or y >= y0 + tile:
                    continue
                for gc in range(3):
                    x0 = origin + gc * (tile + gap)
                    if in_round_rect(x, y, x0, y0, tile, tile, tile_r):
                        r, g, b = palette[gr][gc]
                        # Pequeno ponto central nos blocos brancos para evocar letras/números
                        cx = x0 + tile // 2
                        cy = y0 + tile // 2
                        dist2 = (x - cx) ** 2 + (y - cy) ** 2
                        dot_r = max(2, tile // 6)
                        if (gr, gc) in {(0, 0), (1, 2), (2, 1)} and dist2 <= dot_r * dot_r:
                            r, g, b = (59, 130, 246)
                        break

            off = x * 4
            row[off] = min(255, max(0, r))
            row[off + 1] = min(255, max(0, g))
            row[off + 2] = min(255, max(0, b))
            row[off + 3] = 255
        rows.append(bytes(row))
    return rows


SVG_ICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 180">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#1e295a"/>
      <stop offset="100%" stop-color="#0f172a"/>
    </linearGradient>
  </defs>
  <rect width="180" height="180" rx="36" fill="url(#bg)"/>
  <g transform="translate(29 29)">
    <rect x="0" y="0" width="36" height="36" rx="7" fill="#f8fafc"/>
    <text x="18" y="25" font-family="-apple-system,sans-serif" font-size="22" font-weight="700" text-anchor="middle" fill="#1e293b">9</text>
    <rect x="43" y="0" width="36" height="36" rx="7" fill="#f8fafc"/>
    <text x="61" y="25" font-family="-apple-system,sans-serif" font-size="22" font-weight="700" text-anchor="middle" fill="#2563eb">A</text>
    <rect x="86" y="0" width="36" height="36" rx="7" fill="#1e293b"/>

    <rect x="0" y="43" width="36" height="36" rx="7" fill="#f8fafc"/>
    <text x="18" y="68" font-family="-apple-system,sans-serif" font-size="22" font-weight="700" text-anchor="middle" fill="#1e293b">S</text>
    <rect x="43" y="43" width="36" height="36" rx="7" fill="#f59e0b"/>
    <text x="61" y="68" font-family="-apple-system,sans-serif" font-size="22" font-weight="700" text-anchor="middle" fill="#ffffff">O</text>
    <rect x="86" y="43" width="36" height="36" rx="7" fill="#f8fafc"/>
    <text x="104" y="68" font-family="-apple-system,sans-serif" font-size="22" font-weight="700" text-anchor="middle" fill="#1e293b">L</text>

    <rect x="0" y="86" width="36" height="36" rx="7" fill="#10b981"/>
    <text x="18" y="111" font-family="-apple-system,sans-serif" font-size="22" font-weight="700" text-anchor="middle" fill="#ffffff">4</text>
    <rect x="43" y="86" width="36" height="36" rx="7" fill="#f8fafc"/>
    <text x="61" y="111" font-family="-apple-system,sans-serif" font-size="22" font-weight="700" text-anchor="middle" fill="#1e293b">7</text>
    <rect x="86" y="86" width="36" height="36" rx="7" fill="#f8fafc"/>
    <text x="104" y="111" font-family="-apple-system,sans-serif" font-size="22" font-weight="700" text-anchor="middle" fill="#2563eb">2</text>
  </g>
</svg>
"""


def main() -> None:
    icons_dir = Path(__file__).resolve().parent.parent / "app" / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)
    (icons_dir / "icon.svg").write_text(SVG_ICON, encoding="utf-8")
    for filename, sz in [
        ("apple-touch-icon.png", 180),
        ("icon-192.png", 192),
        ("icon-512.png", 512),
    ]:
        write_png(icons_dir / filename, sz, sz, render_icon_png(sz))
    print(f"Ícones gerados em {icons_dir}")


if __name__ == "__main__":
    main()
