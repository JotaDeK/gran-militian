# Grand-Militia

Grand-Militia es un shooter 2D con jetpack para Pygame. Incluye Historia para un jugador, Arena/PVP cooperativo en LAN o Internet y un modo cooperativo de oleadas.

## Requisitos

- Windows 10/11
- Python 3.11, 3.12 o 3.13
- Pygame 2.6.1 o compatible

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## Modos y progresión

- **Historia**: supera diez oleadas hasta el jefe dentro del tiempo elegido.
- **Arena Online**: todos contra todos sin límite de tiempo.
- **PVP Online**: gana el jugador con más bajas al acabar el tiempo seleccionado por el host.
- **Historia cooperativa**: los jugadores comparten las oleadas. La cantidad y dificultad de enemigos aumenta con el número de participantes.

Todas las armas están disponibles desde el inicio. No hay niveles ni desbloqueos de armas. Pistola, Uzi, AK-47, Escopeta, Francotiradora, Bazuca, Lanzallamas y Minigun pueden aparecer aleatoriamente dentro de paquetes. Al recoger una caja se reemplaza o añade el arma según la carga actual.

El juego conserva XP y estadísticas generales, pero esto no afecta las armas disponibles.

## Controles

| Acción | Teclado y mouse | Mando |
|---|---|---|
| Mover | A/D | Palanca izquierda |
| Saltar o volar | W/Espacio | LB/A |
| Agacharse | S | Palanca abajo |
| Apuntar | Mouse | Palanca derecha |
| Disparar | Clic izquierdo | RT |
| Granada | Clic derecho | RB |
| Recargar | R | X |
| Cambiar/recoger arma | Q/E | Y |
| Cuerpo a cuerpo | F | B |
| Pausa | Escape | Start |
| Tabla PVP K/D | Mantener Tab | - |

## Online

En el menú principal entra en **Online**.

- **Nickname**: editable antes de crear o unir una sala. Se guarda en `options.json`.
- **Crear Sala (Host)**: abre el puerto UDP local `5555`.
- **Dirección del Host**: acepta `127.0.0.1:5555`, una IP LAN o un dominio dinámico como `juego.at.playit.gg:12345`.
- **Lobby**: muestra hasta 10 jugadores. Solo el host puede iniciar.

Todos los modos online usan el mapa principal **Puesto Avanzado**. Los mapas adicionales no existen en el flujo final.

### Lobby desplazable

Las opciones del host están en un panel lateral independiente. Se puede navegar:

- con la rueda del mouse;
- con el deslizador lateral;
- con W/S o las flechas arriba/abajo;
- con las acciones normales del menú y el mando.

El panel mantiene visible la opción seleccionada.

### Modos PVP y cooperativo

- PVP admite 3, 5, 10 o 15 minutos.
- Arena/PVP reaparecen jugadores en 2.5 segundos.
- La tabla K/D se mantiene visible mientras se pulsa `Tab`.
- Historia cooperativa adapta oleadas, enemigos y dificultad al número de participantes.

### Modificadores del host

- Granadas infinitas.
- Vuelo infinito.
- Lluvia periódica de meteoritos.
- Suelo que cae.
- Oleadas de zombies.
- Armas con impactos explosivos.
- Bazuca secundaria para todos.
- Vida al 50%, 75%, 100%, 150% o 200%.

## Prueba local de varias ventanas

```powershell
Start-Process .\.venv\Scripts\python.exe -ArgumentList "main.py"
Start-Process .\.venv\Scripts\python.exe -ArgumentList "main.py"
```

1. En la primera ventana crea la sala.
2. En las demás escribe `127.0.0.1:5555` y únete.
3. El host configura el modo y los modificadores.
4. El host inicia la partida.

## Puerta a Internet

El host mantiene el juego abierto y reenvía o expone UDP `5555` mediante Playit u otro túnel. Comparte la dirección completa que entrega el túnel. El cliente la introduce en **Dirección del Host**. Se recomienda permitir el programa en Windows Defender.

## Arquitectura

### Entrada y ciclo principal

- `main.py`: inicia `Game`.
- `game.py`: estados del juego, menús, lobby, bucle y coordinación.
- `input_handler.py`: teclado, mouse y mando.

### Mundo y presentación

- `settings.py`: constantes, rutas, resolución y modos.
- `paths.py`: recursos y datos persistentes compatibles con desarrollo y PyInstaller.
- `mapgen.py`: genera únicamente `Puesto Avanzado`.
- `level.py`: carga mapas, colisiones, spawns y fondo.
- `sprites.py`: atlas PNG/JSON y animaciones.
- `camera.py`: seguimiento grupal, zoom dinámico y sacudida.
- `ui.py`: menú, scroll, HUD y tabla PVP.
- `particles.py`: partículas y efectos visuales.
- `audio.py`: efectos sintetizados y alternancia de `01.mp3`/`02.mp3`.

### Entidades y combate

- `character.py`: movimiento, vida, jetpack y combate base.
- `player.py`: jugador controlado localmente o representado por red.
- `enemy.py`: enemigos, jefe y zombies.
- `weapon.py`: definición de las ocho armas disponibles.
- `bullet.py`: balas, llamas, cohetes y granadas.
- `items.py`: cajas de armas y objetos.
- `match.py`: reglas, oleadas, PVP, cooperativo y modificadores.

### Datos y red

- `database.py`: SQLite para XP, estadísticas y partidas.
- `network.py`: `GameHost` y `GameClient`, UDP no bloqueante.
- `options.json`: volumen, pantalla completa, nombre local y nickname online.

### Flujo UDP

1. El cliente envía `HELLO` con nickname.
2. El host asigna `player_id`, devuelve `WELCOME` y difunde `LOBBY`.
3. Los clientes mantienen heartbeats cada 0.5 segundos.
4. En partida envían `INPUT` por frame.
5. El host simula a 60 FPS.
6. `STATE` contiene posiciones, vida, arma, ángulo, estado y balas.
7. Los estados se comprimen con `zlib` y llegan aproximadamente a 30 Hz.
8. Sin actividad durante 5 segundos, el host elimina al jugador desconectado.

### Autoridad de partida

El host ejecuta física, daño y reglas. Los clientes muestran snapshots interpolados y siguen enviando entradas. Las partículas locales no son autoritativas.

## Rutas y recursos

- Recursos empaquetados: `assets/`.
- Base de datos y opciones: junto al `.exe` en distribuciones o en la raíz en desarrollo.
- Atlas temporal: `assets/img/atlas.png` y `assets/img/atlas.json`.
- Mapa: `assets/maps/map1.json`.
- Música: `assets/snd/01.mp3` y `assets/snd/02.mp3`.

`paths.py` separa rutas dentro de PyInstaller de rutas modificables por el usuario.

## Compilar `.exe`

```powershell
.\build_exe.bat
```

El script usa `.venv`, instala PyInstaller si hace falta, limpia compilaciones anteriores y crea:

```text
dist\Grand-Militia\Grand-Militia.exe
```

Distribuye toda la carpeta `dist\Grand-Militia\`, no solo el `.exe`.

## Pruebas

```powershell
python -m pytest -q
python tools\smoke.py
```
