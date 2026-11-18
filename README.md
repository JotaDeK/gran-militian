# Mini Militia – Edición Python

Shooter 2D con jetpack hecho con **Pygame 2.5+** (Python 3.11+), 1–2 jugadores en el mismo PC.

```bash
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

Python 3.14 no es compatible con la rueda precompilada de Pygame 2.6.1 en Windows; usa Python 3.13 (o 3.11/3.12) con el entorno virtual anterior.
Al primer arranque se generan solos el atlas de sprites temporal, los 5 mapas y la base de datos `militia.db`.
Pruebas: `pip install pytest && pytest -q` · Prueba de humo sin ventana: `python tools/smoke.py`

## Controles
| Acción | Teclado + mouse | Mando | Teclado izq. (J1) | Teclado der. (J2) |
|---|---|---|---|---|
| Mover | A / D | Palanca izq. | A / D | J / L |
| Saltar (toque) / Volar (mantener) | W / Espacio | LB / A | W | I |
| Agacharse | S | Palanca abajo | S | K |
| Apuntar | Mouse | Palanca der. | Q / E (sube/baja) | U / O |
| Disparar | Clic izq. | Palanca der. a fondo / RT | F | N |
| Granada | Clic der. | RB | G | M |
| Recargar | R | X | R | , |
| Cambiar / recoger arma | Q / E | Y | T | . |
| Cuerpo a cuerpo | F | B | C | B |
| Pausa | Esc | Start | | |

En la pantalla **¿Quién juega?** cada jugador pulsa su botón (clic = teclado+mouse, F = teclado izq., N = teclado der., A = mando). `Enter` asigna automático.

## Modos
- **Supervivencia**: 10 oleadas por mapa, jefe en la 10 (Comandante). 3 vidas. Entre oleadas eliges 1 de 3 mejoras. Vencer al jefe desbloquea el siguiente mapa. En coop un compañero vivo revive al caído.
- **Combate a muerte**: primero a 20 bajas o más bajas en 5 min. 1P contra 3 bots (dificultad elegible); 2P duelo 1 vs 1.
- **Práctica**: sin derrota, todas las armas, blancos que reaparecen.

Progreso: cada partida da XP → niveles → armas nuevas (Pistola/Uzi → AK-47 → Escopeta → Francotiradora → Bazuca → Lanzallamas → Minigun).
Detalles de "feeling": cabezazos (x1.5), rachas de bajas, hit-stop, cámara con zoom/shake, retroceso, partículas aditivas, láser del francotirador, cuenta regresiva, cámara que aleja el zoom en 2P, etc.

## Cómo poner TUS sprites (atlas)
Todo el arte se pide por nombre a `sprites.py` (clase `Atlas`). El atlas es:
- `assets/img/atlas.png` – la hoja de sprites,
- `assets/img/atlas.json` – dónde está cada sprite:
```json
"p1_idle": {"rect": [x, y, w, h], "pivot": [px, py], "scale": 1.0, "points": {"shoulder": [x, y]}}
```
`rect` = posición en la hoja · `pivot` = punto de anclaje (cuerpo: **pies**, arma: **empuñadura**, brazo: **hombro**) · `scale` = escala propia (útil para arte grande) · `points` = puntos extra (`shoulder` en el cuerpo, `hand` en el brazo, `muzzle` en el arma = boca del cañón). `global_scale` escala todo. Las animaciones se definen en `"animations": {"p1_run": {"frames": [...], "fps": 12}}`.

**Hoja suelta con sprites sin cuadrícula (como la de referencia):**
```bash
python tools/slice_sheet.py mi_hoja.png --out borrador.json --preview preview.png --merge 6
```
Detecta cada sprite, devuelve sus rects (`sprite_000`…) y una vista previa numerada. Renómbralos en el JSON con los nombres de abajo.

Nombres que usa el juego (el que falte se dibuja como cuadro magenta y avisa en consola):
- Personajes, para cada `skin` en `p1, p2, soldier, sniper, flyer, heavy, boss`: `{skin}_idle`, `{skin}_air`, `{skin}_run_0..3`, `{skin}_arm`; animaciones `{skin}_run|idle|air`.
- Armas: `wpn_pistol, wpn_uzi, wpn_ak47, wpn_shotgun, wpn_sniper, wpn_bazooka, wpn_flamethrower, wpn_minigun`.
- Proyectiles/UI: `bullet, bullet_enemy, pellet, rocket, grenade, crosshair`.
- Objetos: `item_medkit, item_ammo, item_shield, item_nitro, item_ghost, item_crate, barrel`.
- Tiles por tema (`meadow, cave, fortress, rooftops, factory`): `tile_top_<tema>`, `tile_fill_<tema>`; cintas: `tile_conv_r_0/1`, `tile_conv_l_0/1` (se reescalan a 32×32).

Para regenerar el atlas temporal: `python tools/make_placeholder_atlas.py`.
Sonidos: se sintetizan por código; para usar los tuyos pon `assets/snd/<nombre>.wav|ogg` (p. ej. `shoot_ak47.wav`, `explosion.wav`, `music_menu.ogg`, `music_map1.ogg`, `music_boss.ogg`).

## Mapas
`assets/maps/map1..5.json` son cuadrículas de texto editables (`.` vacío, `#` sólido, `>` `<` cintas). Se regeneran con `python mapgen.py`.

## Arquitectura (GDD §11)
`main.py` → `game.py` (estados + bucle 60 FPS) · `settings.py` · `input_handler.py` · `player.py`/`enemy.py` (sobre `character.py`) · `weapon.py`/`bullet.py` · `level.py` · `camera.py` · `particles.py` · `ui.py` · `audio.py` · `database.py` (SQLite) · extras: `match.py` (reglas de la partida), `items.py`, `sprites.py`, `mapgen.py`, `tools/`.
