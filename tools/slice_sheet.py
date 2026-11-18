"""Detecta automáticamente los sprites de una hoja suelta (como la de referencia) y
genera un borrador de atlas.json + una imagen de vista previa con números.

Uso:
    python tools/slice_sheet.py mi_hoja.png --out borrador.json --preview preview.png
    opciones:  --min 12      tamaño mínimo (px) para considerar un sprite
               --merge 6     une trozos separados por menos de N px (armas sueltas, etc.)

Luego abre borrador.json, renombra "sprite_000" -> "soldier_idle", "wpn_ak47", etc.
y copia las entradas al atlas.json del juego (ajusta 'pivot' / 'scale' si hace falta).
"""
import argparse
import json
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402


def find_blobs(surf, merge, min_size):
    w, h = surf.get_size()
    corner = surf.get_at((0, 0))
    if corner.a < 250:                       # PNG con transparencia
        mask = pygame.mask.from_surface(surf, 10)
    else:                                    # fondo sólido: se usa el color de la esquina
        mask = pygame.mask.from_threshold(surf, corner, (12, 12, 12, 255))
        mask.invert()
    rects = []
    for comp in mask.connected_components():
        for r in comp.get_bounding_rects():
            rects.append(r)
    changed = True
    while changed:                           # fusiona rects cercanos
        changed = False
        out = []
        while rects:
            r = rects.pop()
            i = 0
            while i < len(rects):
                if r.inflate(merge * 2, merge * 2).colliderect(rects[i]):
                    r = r.union(rects.pop(i))
                    changed = True
                    i = 0
                else:
                    i += 1
            out.append(r)
        rects = out
    rects = [r for r in rects if r.w >= min_size and r.h >= min_size]
    rects.sort(key=lambda r: (r.y // 40, r.x))
    return rects


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sheet")
    ap.add_argument("--out", default="atlas_draft.json")
    ap.add_argument("--preview", default="atlas_preview.png")
    ap.add_argument("--min", type=int, default=12)
    ap.add_argument("--merge", type=int, default=4)
    a = ap.parse_args()

    pygame.init()
    pygame.display.set_mode((1, 1))
    surf = pygame.image.load(a.sheet).convert_alpha()
    rects = find_blobs(surf, a.merge, a.min)
    data = {"image": os.path.basename(a.sheet), "global_scale": 1.0, "sprites": {}, "animations": {}}
    prev = surf.copy()
    font = pygame.font.Font(None, 16)
    for i, r in enumerate(rects):
        name = f"sprite_{i:03d}"
        data["sprites"][name] = {"rect": [r.x, r.y, r.w, r.h], "pivot": [r.w // 2, r.h // 2]}
        pygame.draw.rect(prev, (255, 0, 0), r, 1)
        prev.blit(font.render(str(i), True, (0, 120, 255)), (r.x + 1, r.y + 1))
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    pygame.image.save(prev, a.preview)
    print(f"{len(rects)} sprites detectados -> {a.out} / {a.preview}")


if __name__ == "__main__":
    main()
