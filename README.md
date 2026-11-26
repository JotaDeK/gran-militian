# Grand-Militia

> **Autor:** Johan Stiven Gonzalez H.

Grand-Militia es un shooter 2D con jetpack desarrollado con **Pygame**. Soporta Historia para un jugador, Arena/PVP en LAN o Internet (hasta **10 jugadores**) y un modo cooperativo de oleadas.

> **Versión online 2.** Esta versión reescribe completamente la capa de red. Antes, a través de playit.gg el invitado quedaba en un "estado fantasmal" y no podía moverse ni disparar. Los detalles están en [Registro de cambios](#registro-de-cambios-online-v2). **Host y clientes deben usar esta misma versión** (el protocolo cambió y el host rechaza versiones distintas).

---

## Tabla de contenidos

1. [Requisitos](#requisitos)
2. [Instalación y ejecución](#instalación-y-ejecución)
3. [Modos de juego](#modos-de-juego)
4. [Controles](#controles)
5. [Armas](#armas)
6. [Flujo del juego (diagrama)](#flujo-del-juego)
7. [Arquitectura del proyecto](#arquitectura-del-proyecto)
8. [Sistema online](#sistema-online)
   - [Protocolo UDP v2](#protocolo-udp-v2)
   - [Flujo de conexión (diagrama)](#flujo-de-conexión)
   - [Envío de datos en partida (diagrama)](#envío-de-datos-en-partida)
   - [Escala con 5, 6, 7 y 10 jugadores](#escala-con-5-6-7-y-10-jugadores)
9. [Jugar por Internet con playit.gg](#jugar-por-internet-con-playitgg)
10. [Prueba local con varias ventanas](#prueba-local-con-varias-ventanas)
11. [Oleadas, enemigos y jefes](#oleadas-enemigos-y-jefes)
12. [Modificadores del host](#modificadores-del-host)
13. [Compilar ejecutable `.exe`](#compilar-ejecutable-exe)
14. [Pruebas](#pruebas)
15. [Rutas y recursos](#rutas-y-recursos)
16. [Registro de cambios (online v2)](#registro-de-cambios-online-v2)

---

## Requisitos

- Windows 10/11
- Python 3.11, 3.12 o 3.13
- Pygame 2.6.1 o compatible

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

---

## Instalación y ejecución

```powershell
# 1. Clona el repositorio
git clone https://github.com/tu-usuario/gran-militian.git
cd gran-militian

# 2. Crea entorno virtual e instala dependencias
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. Ejecuta
.\.venv\Scripts\python.exe main.py
```

---

## Modos de juego

| Modo | Descripción |
|---|---|
| **Historia** | Un jugador supera 10 oleadas antes de que se acabe el tiempo elegido. Al terminar el tiempo aparece el jefe final. |
| **Arena Online** | Todos contra todos sin límite de tiempo. Las bajas cuentan; las reapariciones son inmediatas (2.5 s). |
| **PVP Online** | Gana quien más bajas tenga al agotarse el tiempo (3, 5, 10 o 15 min). Empate si los dos primeros quedan iguales. |
| **Historia cooperativa** | Oleadas compartidas. La cantidad y dificultad de enemigos escala automáticamente con el número de participantes. |

### Progresión

- Todas las armas disponibles desde el inicio; no hay desbloqueos.
- El juego conserva **XP** y estadísticas en SQLite (`grand-militia.db`).
- Entre oleadas cada jugador elige una mejora de tres opciones (en online, cada uno elige en su propia pantalla).

---

## Controles

| Acción | Control |
|---|---|
| Mover | A / D |
| Saltar o volar (jetpack) | W / Espacio |
| Agacharse | S |
| Apuntar | Mouse |
| Disparar | Clic izquierdo |
| Granada | Clic derecho |
| Recargar | R |
| Cambiar arma | Q |
| Recoger arma | E |
| Cuerpo a cuerpo | F |
| Pausa / menú | Escape |
| Tabla K/D | Mantener Tab |
| Pantalla completa | F11 |

---

## Armas

| Arma | Daño | Cadencia | Cargador | Tipo |
|---|---|---|---|---|
| Pistola | 14 | 4.5/s | 12 | Semiautomática |
| Uzi | 11 | 14/s | 30 | Automática |
| AK-47 | 15 | 9/s | 30 | Automática |
| Escopeta | 21 ×8 | 1.3/s | 6 | Semiautomática, perdigones |
| Francotiradora | 80 | 0.9/s | 5 | Semiautomática, penetra |
| Bazuca | 45 + explosión 90 | 0.8/s | 2 | Cohete, radio 140 px |
| Lanzallamas | 22 | 30/s | 120 | Llama continua, penetra |
| Minigun | 15 | 18/s | 100 | Automática, calentamiento |

> Las cajas de armas aparecen aleatoriamente en el mapa. Al recoger una caja con un arma que ya tienes, se suma munición. Si es un arma distinta, reemplaza la actual (la vieja cae al suelo).

---

## Flujo del juego

```mermaid
flowchart TD
    A([Inicio]) --> B[Menú Principal]
    B --> C{Elegir modo}
    C -->|JUGAR| D[Configurar partida\nModo · Duración · Dificultad · Arma]
    C -->|ONLINE| E[Pantalla Online]
    C -->|OPCIONES| F[Opciones\nVolumen · Nombre · Pantalla]
    C -->|SALIR| Z([Fin])

    D --> G[Historia local\n1 jugador]
    G --> H{Oleada activa}
    H -->|Enemigos vivos| I[Combatir]
    I --> H
    H -->|Oleada limpia| J[Fase mejora\nElegir upgrade]
    J --> K{¿Oleada 10?}
    K -->|No| H
    K -->|Sí o tiempo agotado| L[Jefe Final\nComandante]
    L -->|Muere| M([Victoria])
    L -->|Derrota| N([Derrota])
    G -->|Tiempo agotado sin boss| L

    E --> O{Host o Cliente}
    O -->|Crear Sala| P[Lobby Host\nConfigura modo · modificadores]
    O -->|Unirse| Q[Lobby Cliente\nEspera al host]
    P --> R[Iniciar partida online]
    Q --> R
    R --> S{Modo online}
    S -->|Arena| T[Arena sin límite]
    S -->|PVP| U[PVP por tiempo]
    S -->|Coop Historia| V[Oleadas cooperativas]
    T --> W([Resultados online])
    U --> W
    V --> W
    W -->|VOLVER AL LOBBY| P
    W -->|SALIR AL MENÚ| B
```

---

## Arquitectura del proyecto

```mermaid
flowchart LR
    subgraph Entrada
        main["main.py\nPunto de entrada"]
        game["game.py\nMáquina de estados\nBucle 60 FPS"]
        input["input_handler.py\nTeclado y mouse"]
    end

    subgraph Mundo
        settings["settings.py\nConstantes globales"]
        paths["paths.py\nRutas dev/PyInstaller"]
        mapgen["mapgen.py\nGenerador de mapas"]
        level["level.py\nMapa · colisiones · spawns"]
        sprites["sprites.py\nAtlas PNG/JSON"]
        camera["camera.py\nSeguimiento · zoom · shake"]
        ui["ui.py\nMenús · HUD · tabla K/D"]
        particles["particles.py\nEfectos visuales"]
        audio["audio.py\nSFX · música"]
    end

    subgraph Entidades
        character["character.py\nMovimiento · vida · jetpack"]
        player["player.py\nJugador local/remoto/predicho"]
        enemy["enemy.py\nIA · jefe · zombies"]
        weapon["weapon.py\n8 armas definidas"]
        bullet["bullet.py\nBalas · cohetes · llamas"]
        items["items.py\nCajas · medkits · nitro"]
        match["match.py\nReglas · oleadas · PVP · red"]
    end

    subgraph Red
        network["network.py\nGameHost · GameClient\nUDP protocolo v2"]
        netsync["netsync.py\nSnapshots · interpolación\nPredicción · eventos"]
        database["database.py\nSQLite XP · estadísticas"]
    end

    main --> game
    game --> match
    game --> network
    game --> netsync
    match --> character
    match --> enemy
    match --> items
    character --> weapon
    weapon --> bullet
    netsync --> network
    game --> ui
    game --> audio
    game --> input
    match --> level
    match --> camera
    match --> particles
    match --> database
```

---

## Sistema online

### Protocolo UDP v2

El protocolo está implementado en `network.py`. Cada paquete:

1. Lleva la cabecera `GM2` (3 bytes).
2. Va comprimido con `zlib` nivel 6.
3. Es JSON por dentro con `separators=(',', ':')` para minimizar tamaño.
4. **Nunca supera 1 200 bytes** para evitar fragmentación IP (los túneles la descartan).

#### Tipos de paquetes

| Paquete | Dirección | Propósito |
|---|---|---|
| `HELLO` | Cliente → Host | Presentación con nickname, versión y `cid` aleatorio |
| `WELCOME` | Host → Cliente | Asigna `player_id` y `token` de sesión |
| `REJECT` | Host → Cliente | Sala llena o versión distinta |
| `LOBBY` | Host → Todos | Lista de jugadores, ping, ajustes. Se difunde cada 1 s y en cada cambio |
| `NICK` | Cliente → Host | Cambio de nickname en tiempo real |
| `HEARTBEAT` | Cliente → Host | Señal de vida cada 0.25 s; lleva nickname y RTT |
| `PONG` | Host → Cliente | Respuesta al heartbeat para medir ping |
| `START_MATCH` | Host → Todos | Inicio de partida; se reenvía cada 0.4 s hasta recibir ACK |
| `ACK` | Cliente → Host | Confirma la recepción del START_MATCH |
| `INPUT` | Cliente → Host | Posición, velocidad, puntería, disparos y contadores de pulsación |
| `STATE` | Host → Cada cliente | Jugadores, eventos, datos propios (munición, mejoras, impulsos) |
| `WORLD` | Host → Todos | Enemigos, ítems, granadas, barriles; en trozos de 24 enemigos |
| `BUL` | Host → Todos | Balas activas; en trozos de 32 |
| `TILES` | Host → Todos | Bloques destruidos (suelo que cae) |
| `BYE` | Cliente → Host | Salida voluntaria |
| `CLOSED` | Host → Todos | Cierre de sala |

### Flujo de conexión

```mermaid
sequenceDiagram
    participant C as Cliente
    participant H as Host

    C->>H: HELLO (nickname, cid, v=2) — reenvía cada 0.5 s
    H-->>C: WELCOME (player_id, token, lobby, state)
    Note over H,C: Si la partida ya empezó:
    H-->>C: START_MATCH (mid, map_id, mode, players)
    C->>H: ACK (mid)

    loop cada 0.25 s
        C->>H: HEARTBEAT (ts, rtt, nickname)
        H-->>C: PONG (ts)
    end

    loop cada 1 s o en cada cambio
        H-->>C: LOBBY (players, settings, state)
    end

    Note over H: Host pulsa Iniciar partida
    H-->>C: START_MATCH — reenvía cada 0.4 s hasta ACK
    C->>H: ACK (mid)

    loop en partida (ver tasas abajo)
        C->>H: INPUT (x, y, vx, vy, aim, fire, contadores, spawn_seq)
        H-->>C: STATE (jugadores, eventos, datos propios)
        H-->>C: WORLD (enemigos, ítems, granadas, barriles)
        H-->>C: BUL (balas)
        H-->>C: TILES (bloques destruidos, si los hay)
    end

    C->>H: BYE
    H-->>C: LOBBY actualizado (jugador eliminado)
```

### Envío de datos en partida

```mermaid
flowchart LR
    subgraph Host["Host autoritativo"]
        HA[Simula física\ncompleta]
        HB[Aplica inputs\nde clientes]
        HC[HostSync.tick]
        HA --> HB --> HC
    end

    subgraph Clientes["Cada cliente"]
        CA[Predice movimiento\npropio al instante]
        CB[Envía INPUT\na la tasa adaptada]
        CC[ClientSync.ingest\nInterpolación ~100 ms]
        CD[Dibuja mundo\ninterpolado]
        CA --> CB
        CC --> CD
    end

    HC -->|STATE por cliente\npersonalizado| CC
    HC -->|WORLD broadcast\nenemigos·ítems·granadas| CC
    HC -->|BUL broadcast\nbalas| CC
    CB -->|INPUT| HB
```

---

### Escala con 5, 6, 7 y 10 jugadores

Este es el punto más importante para partidas grandes. Aquí está todo lo que el código hace para garantizar que funcione bien:

#### 1. Frecuencia de envío adaptada (host → clientes)

El host reduce la tasa de snapshots según el número de clientes conectados (`netsync.py`, función `tick`):

| Clientes conectados | Tasa de STATE | Intervalo |
|---|---|---|
| 1 – 4 | 24 paquetes/s | ≈ 41 ms |
| 5 – 7 | 18 paquetes/s | ≈ 55 ms |
| 8 – 10 | 12 paquetes/s | ≈ 83 ms |

Esto evita que el host sature su ancho de banda con muchos clientes. La interpolación del cliente absorbe el mayor intervalo sin saltos visibles.

#### 2. Frecuencia de envío adaptada (cliente → host)

El cliente también reduce la tasa de INPUT según el número de jugadores en el lobby (`game.py`):

| Jugadores en lobby | Tasa de INPUT |
|---|---|
| ≤ 4 | 30 paquetes/s |
| 5 – 7 | 24 paquetes/s |
| ≥ 8 | 20 paquetes/s |

#### 3. Tamaño máximo de paquete garantizado

Cada paquete enviado por el host nunca supera **1 200 bytes** (`MAX_PACKET`). Esto se verifica en `HostSync.tick`:

- El paquete `STATE` incluye todos los jugadores en un único mensaje. Con 10 jugadores y nombres de 20 caracteres, el tamaño comprimido se mantiene por debajo del límite (verificado por los tests en `test_online.py`).
- Si los eventos (`ev`) hacen que el paquete supere el límite, se envía la mitad de los eventos y se reintenta (bucle `while True` en `tick`). Los eventos no enviados se reenvían en el siguiente tick porque su contador de envíos no aumenta.
- Los enemigos se envían en trozos de **24** (paquetes `WORLD`), y las balas en trozos de **32** (paquetes `BUL`). Esto garantiza que incluso con muchos enemigos o balas cada paquete individual permanezca pequeño.

#### 4. Escala de enemigos y dificultad por número de jugadores

La función `enemy_player_scale()` en `match.py` define el multiplicador de enemigos:

| Jugadores | Multiplicador de enemigos |
|---|---|
| 1 – 3 | × 1.0 (base) |
| 4 – 7 | × 1.8 |
| 8 – 10 | × 3.0 |

Además, la dificultad de las oleadas (`survival_diff`) aplica un `coop_scale` que suma `+22 %` por cada jugador adicional sobre 1 (en modo cooperativo). Con 10 jugadores, los enemigos tienen ≈ 2.98× más HP, daño y velocidad que en solitario.

#### 5. Capacidad de la cola de spawn adaptada

El tope de enemigos simultáneos en pantalla (`base_cap`) también escala con el multiplicador:

```
base_cap = (5 + wave // 2 + map_index // 2 + (2 si coop)) × enemy_player_scale()
```

Con 10 jugadores en oleada 5: `(5 + 2 + 0 + 2) × 3.0 = 27 enemigos simultáneos`.

#### 6. Punto de aparición por jugador

El mapa tiene hasta **10 puntos de aparición distintos** (gestionados por `level.spawn_points(n)`). Con 10 jugadores no hay dos que aparezcan en el mismo punto; el algoritmo además elige el punto más alejado de los enemigos visibles.

#### 7. Anti-lag en la lectura de paquetes

El host lee **hasta 4 000 datagramas por tick** con `_recv_all(sock, limit=4000)`. Con 10 jugadores enviando a 20 paquetes/s y un tick de 60 FPS, llegan como máximo ≈ 3.3 paquetes por tick, muy por debajo del límite. Los errores transitorios (`CONNRESET`, `BlockingIOError`) se capturan y se ignoran, sin cortar el bucle.

#### 8. Desconexión silenciosa

Si un cliente no envía nada en **6 segundos** (`TIMEOUT`), el host lo elimina automáticamente de la partida y difunde un `LOBBY` actualizado. El resto de jugadores continúan sin interrupción.

#### 9. Contadores de pulsación anti-pérdida

Las acciones discretas (disparo semiautomático, granada, recarga, cuerpo a cuerpo) usan **contadores enteros** en el campo `c` del paquete INPUT en lugar de booleanos. Si un paquete UDP se pierde, el siguiente paquete lleva el contador acumulado y el host aplica todas las acciones pendientes. Esto garantiza que una escopeta o una bazuca nunca "pierdan" un disparo aunque caiga un paquete.

#### 10. Autenticación por token (resistencia a cambios de NAT/túnel)

Cada paquete del cliente lleva `pid` y `tok`. Si el túnel (playit.gg) o el NAT cambian el puerto de origen, el host reconoce al jugador por su token y actualiza la dirección. El jugador nunca "desaparece" por un cambio de ruta.

---

## Jugar por Internet con playit.gg

1. El host abre el juego, entra en **Online** y pulsa **Crear Sala (Host)**. Puerto local por defecto: `5555`.
2. En [playit.gg](https://playit.gg) crea un túnel **UDP** con destino local `127.0.0.1:5555` (o el puerto configurado). Deja el agente de playit abierto.
3. Comparte la **dirección completa** que da playit (`dominio:puerto`).
4. Los clientes la pegan en **Dirección del Host** y pulsan **Unirse a Sala**.
5. Recomendado: permite `python.exe` o `Grand-Militia.exe` en el Firewall de Windows Defender (redes privadas y públicas).

**Consejos:**
- El ping de cada jugador aparece en el lobby y abajo a la derecha durante la partida.
- Por debajo de 150 ms el juego se siente fluido. El movimiento propio es siempre instantáneo con cualquier ping.
- Si aparece _"Versión del juego distinta a la del host"_, todos deben usar la misma versión.
- Si aparece _"No se pudo abrir el puerto UDP…"_, otro programa o sala ya usa ese puerto.

---

## Prueba local con varias ventanas

```powershell
Start-Process .\.venv\Scripts\python.exe -ArgumentList "main.py"
Start-Process .\.venv\Scripts\python.exe -ArgumentList "main.py"
# (repite para más jugadores)
```

1. En la primera ventana crea la sala.
2. En las demás escribe `127.0.0.1:5555` y únete.
3. Cambia el nickname de cada ventana desde el lobby.
4. El host configura el modo y los modificadores, luego inicia la partida.

---

## Oleadas, enemigos y jefes

### Tipos de enemigos

| Tipo | HP base | Velocidad | Armas | Especial |
|---|---|---|---|---|
| Soldado | 55 | 185 px/s | AK-47, Uzi, Pistola | General |
| Francotirador | 40 | 120 px/s | Francotiradora | Rayo de puntería visible, carga 1.1 s |
| Volador | 45 | 230 px/s | Uzi, AK-47 | Combustible infinito, se posiciona en el aire |
| Pesado | 210 | 105 px/s | Escopeta, Minigun | Resistencia al retroceso 25 %, muy alta vida |
| **Comandante (Jefe)** | 1 500 | 140 px/s | Bazuca, Minigun | Al 50 % HP invoca 3 refuerzos; resiste el 92 % del retroceso |

### Composición de oleadas (modo Historia / Cooperativo)

```mermaid
flowchart LR
    W1["Oleada 1\n2 soldados"] --> W2
    W2["Oleada 2\n3 soldados"] --> W3
    W3["Oleada 3\n3 sold + 1 sniper"] --> W4
    W4["Oleada 4\n4 sell + 1 sniper + 1 flyer"] --> W5
    W5["Oleada 5\n...escala..."] --> WN
    WN["Oleada 6+\n+ heavy por oleada"] --> W10
    W10["Oleada 10 / tiempo\nJEFE FINAL + 2 soldados"]
```

> Con 4–7 jugadores todos los conteos se multiplican por **1.8**; con 8–10 jugadores, por **3.0**.

### Lógica del jefe final

- En **Historia local**: el jefe aparece en la oleada 10 O cuando se agota el tiempo configurado (lo que ocurra primero). La partida no puede terminar hasta que el jefe muera o todos los jugadores sean eliminados.
- En **Cooperativo online**: igual, pero el host es el árbitro. Cuando el jefe aparece, el host vacía la cola y fuerza la oleada 10. Todos los clientes reciben el evento por `WORLD`/`STATE`.
- Al morir el jefe suelta: medkit + ammo + shield.
- Al alcanzar el 50 % de HP invoca 3 soldados reforzados con daño × 2 del jefe.

---

## Modificadores del host

| Modificador | Efecto |
|---|---|
| Granadas infinitas | Cada jugador tiene granadas ilimitadas |
| Vuelo infinito | Combustible del jetpack no se agota |
| Lluvia de meteoritos | Cada 6 s cae una explosión de radio 170, daño 70 en posición aleatoria |
| Suelo que cae | Cada 4 s se destruye un bloque del suelo inferior; los clientes sincronizan los bloques destruidos |
| Oleadas zombie | Cada 8 s aparecen 1–4 zombies (equipo 99) con pistola y poca vida |
| Armas explosivas | Todas las balas tienen efecto explosivo al impactar |
| Todos con bazuca | Cada jugador lleva la bazuca como arma secundaria fija (se conserva al reaparecer) |
| Vida ×% | Escala la vida máxima de todos los jugadores al 50 %, 75 %, 100 %, 150 % o 200 % |

---

## Menú durante la partida online

`Escape` abre un menú superpuesto, pero **la partida no se detiene** para los demás. Tu soldado se queda quieto mientras el menú está abierto. Opciones:
- **Continuar**: cierra el menú.
- **Salir de la partida** (cliente) / **Cerrar sala** (host).

Si el host cierra la sala, todos los clientes reciben `CLOSED` y vuelven al menú Online con el aviso _"El host cerró la sala"_.

---

## Compilar ejecutable `.exe`

```powershell
.\build_exe.bat
```

El script usa `.venv`, instala PyInstaller si hace falta, limpia compilaciones anteriores y genera:

```text
dist\Grand-Militia.exe
```

El ejecutable es autónomo: incluye el intérprete de Python, Pygame y todos los recursos. Puede copiarse y compartirse directamente; el destinatario no necesita Python ni Pygame. El primer inicio puede tardar unos segundos mientras se extraen los recursos.

> **Vuelve a compilar** después de cualquier actualización del código.

---

## Pruebas

```powershell
python -m pip install pytest
python -m pytest -q
python tools\smoke.py
```

| Archivo | Cobertura |
|---|---|
| `tests/test_logic.py` | Niveles, base de datos, armas y bloques destructibles |
| `tests/test_network.py` | Protocolo (lobby, inicio fiable, entradas, BYE, CLOSED) |
| `tests/test_online.py` | Partidas reales de extremo a extremo: movimiento, disparo, cambio de nickname, HELLO repetido sin duplicar jugadores, cambio de puerto de origen, sala llena, **10 jugadores** con vuelta al lobby y segunda partida, tamaño de paquete con nombres de 20 caracteres, mejoras cooperativas |

---

## Rutas y recursos

| Ruta | Descripción |
|---|---|
| `assets/` | Recursos empaquetados (imágenes, sonidos, mapas) |
| `assets/img/atlas.png` / `atlas.json` | Atlas de sprites |
| `assets/maps/map1.json` | Mapa "Puesto Avanzado" |
| `assets/snd/01.mp3`, `02.mp3` | Pistas de música (se alternan) |
| `grand-militia.db` | Base de datos SQLite (XP y estadísticas) |
| `options.json` | Configuración de usuario (volumen, nombre, puerto, dirección) |

`paths.py` separa rutas de recursos (dentro del `.exe` con PyInstaller) de rutas modificables por el usuario.

---

## Arquitectura detallada de módulos

```mermaid
classDiagram
    class Game {
        +state: str
        +match: Match
        +online_host: GameHost
        +online_client: GameClient
        +run()
        +update(dt)
        +draw(dt)
        +update_online(dt)
    }

    class Match {
        +net_role: str
        +players: list
        +enemies: list
        +bullets: list
        +wave: int
        +phase: str
        +update(dt)
        +draw(screen)
        +start_wave(w)
        +finish(victory, winner)
    }

    class GameHost {
        +players: dict
        +inputs: dict
        +state: str
        +poll()
        +broadcast(msg)
        +start_match()
        +remove_player(pid)
    }

    class GameClient {
        +player_id: int
        +token: str
        +state: str
        +inbox: list
        +poll()
        +send_input(inp)
        +connect(address, nickname)
    }

    class HostSync {
        +tick(host)
        +player_row(p)
        +enemy_row(e)
        +me(p)
    }

    class ClientSync {
        +ingest(messages)
        +update(dt)
        +build_input(p)
        +update_projectiles(dt)
    }

    class Player {
        +net_id: int
        +net_mode: str
        +update(dt)
        +update_predicted(dt)
        +respawn()
    }

    class Enemy {
        +kind: str
        +think(dt)
        +pick_target()
    }

    Game --> Match
    Game --> GameHost
    Game --> GameClient
    Match --> HostSync
    Match --> ClientSync
    Match --> Player
    Match --> Enemy
    GameHost --> HostSync : datos
    GameClient --> ClientSync : inbox
```

---

## Registro de cambios (online v2)

### Causa del "estado fantasmal" (el invitado no podía moverse ni disparar)

1. **El cliente buscaba su soldado por índice de lista** (`m.players[player_id]`). Si el id no coincidía con su posición en la lista (por desconexiones previas, HELLOs reenviados, etc.) no encontraba su soldado y **nunca enviaba entradas**. Ahora todo se identifica por `net_id` estable.
2. **El cliente nunca actualizaba su partida.** Solo copiaba posiciones, así que la protección de aparición se quedaba en 2.0 para siempre y todos los soldados parpadeaban semitransparentes. La cámara no se movía, no había balas ni explosiones, y los ítems eran aleatorios y distintos a los del host.
3. **Windows y UDP.** Un solo ICMP "puerto inalcanzable" hacía fallar `recvfrom` (`WSAECONNRESET`) y el host dejaba de leer las entradas de ese frame. Ahora se desactiva `SIO_UDP_CONNRESET`.
4. **Sin tolerancia a túneles.** Los jugadores se identificaban solo por dirección de origen. Si playit o el NAT cambiaban el puerto, el jugador se perdía. Ahora cada paquete lleva `pid` y `token`.

### Red y sincronización

- Nuevo protocolo v2 con sesión, token, `cid` anti-duplicados, `START_MATCH` fiable, ping/PONG, NICK, BYE, CLOSED, aviso de versión distinta y aviso de sala llena.
- Nuevo `netsync.py`: predicción del movimiento propio, interpolación de entidades remotas, balas con extrapolación, eventos con id, impulsos de retroceso y explosión hacia el cliente, sincronización de ítems, barriles, granadas y bloques del suelo que cae.
- Las armas semiautomáticas (pistola, escopeta, francotiradora, bazuca) **ya no pierden disparos en online**: usan contadores de pulsación fiables.
- La **puntería del cliente se calculaba con la cámara del host**: el ángulo enviado era incorrecto. Ahora el cliente envía su ángulo real.
- Los enemigos usaban el índice de la lista como id: al morir uno, los demás "saltaban" o cambiaban de tipo. Ahora tienen `net_id` estable.
- Paquetes de 1 200 bytes como máximo (comprobado con 10 jugadores y nombres de 20 caracteres) y frecuencia adaptada al número de jugadores.
- Entrar a mitad de partida y salir de ella funciona: el host añade o quita al jugador al vuelo.
- El cliente detecta si el host se cae (6 s sin datos) o no responde al conectar (10 s) y vuelve al menú Online con mensaje claro.
- Si el `WELCOME` se pierde y llega antes el `START_MATCH`, el cliente espera al `WELCOME` reenviado antes de crear la partida.

### Lobby

- Los clientes pueden cambiarse el nickname en el lobby (antes solo el host).
- Lista con ping por jugador, "(TÚ)" y "(HOST)", y panel con los ajustes del host para los clientes.
- Campo **Puerto local (host)** y última dirección usada se recuerdan en `options.json`.
- Mensajes claros para puerto ocupado, dirección inexistente, sala llena y versión distinta.

### Partida online

- Cada jugador tiene **su propia cámara**. Antes el host usaba una cámara de grupo que, con 10 jugadores, se alejaba hasta no ver nada.
- HUD con solo tu panel. Antes los 10 paneles se apilaban y el texto "Reapareces en…" de cualquier jugador salía en la pantalla de todos.
- Nombres y vida sobre los demás jugadores en todos los modos online.
- Las sacudidas de cámara, el viñeteado de daño, los textos "E" para recoger y el retroceso visual solo afectan al jugador local.
- `Escape` **no congela la partida** de todos: es un menú superpuesto.
- Sin cámara lenta ni hitstop en online, que alteraban la simulación de todos.
- Anuncios con nombre ("X eliminó a Y", "X: ¡DOBLE BAJA!").
- Hasta 10 puntos de aparición repartidos por el mapa. Antes solo había 2 y los jugadores aparecían unos encima de otros.
- Cooperativo: cada jugador elige su mejora en su pantalla, con límite de 20 s.
- Resultados online en tabla para 10 jugadores con los datos del host. Cada equipo guarda solo la XP de su propio jugador. **VOLVER AL LOBBY** permite otra partida sin reconectar.

### Bugs corregidos adicionales

- "Todos con bazuca" perdía la bazuca al reaparecer y reemplazaba el AK. Ahora es arma secundaria fija.
- `SO_REUSEADDR` en Windows permitía abrir dos salas en el mismo puerto. Ahora se usa `SO_EXCLUSIVEADDRUSE`.
- El cliente creaba ítems aleatorios propios que no existían en el host.
- Divisiones por cero en barras de vida con vida máxima 0.

---

*Grand-Militia — desarrollado por **Johan Stiven Gonzalez H.***
