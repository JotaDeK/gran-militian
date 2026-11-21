# Grand-Militia

Grand-Militia es un shooter 2D con jetpack para Pygame. Incluye Historia para un jugador, Arena/PVP en LAN o Internet (hasta 10 jugadores) y un modo cooperativo de oleadas.

> **Versión online 2.** Esta versión reescribe la capa de red. Antes, a través de playit.gg el invitado quedaba en un "estado fantasmal" y no podía moverse ni disparar. Los detalles están en [Registro de cambios](#registro-de-cambios-online-v2). **Host y clientes deben usar esta misma versión** (el protocolo cambió y el host rechaza versiones distintas).

## Requisitos

- Windows 10/11
- Python 3.11, 3.12 o 3.13
- Pygame 2.6.1 o compatible

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## Ejecutable portable para Windows

Ejecuta `build_exe.bat` desde Windows con Python 3.11, 3.12 o 3.13 disponible. El script crea
el entorno `.venv`, instala Pygame, PyInstaller y las dependencias, y genera:

```text
dist\Grand-Militia.exe
```

Este ejecutable es autónomo: incluye el intérprete de Python, Pygame y los recursos gráficos y de
audio. Puede copiarse y compartirse directamente; el destinatario no necesita tener Python ni
Pygame instalados. El primer inicio puede tardar unos segundos mientras se extraen los recursos.

## Modos y progresión

- **Historia**: supera diez oleadas hasta el jefe dentro del tiempo elegido.
- **Arena Online**: todos contra todos sin límite de tiempo.
- **PVP Online**: gana el jugador con más bajas al acabar el tiempo elegido por el host. Si los dos primeros tienen las mismas bajas y muertes, es empate.
- **Historia cooperativa**: los jugadores comparten las oleadas. La cantidad y dificultad de enemigos aumenta con el número de participantes.

Todas las armas están disponibles desde el inicio. No hay niveles ni desbloqueos de armas. Pistola, Uzi, AK-47, Escopeta, Francotiradora, Bazuca, Lanzallamas y Minigun pueden aparecer aleatoriamente dentro de paquetes. Al recoger una caja se reemplaza o añade el arma según la carga actual.

El juego conserva XP y estadísticas generales, pero esto no afecta las armas disponibles.

## Controles

| Acción | Control |
|---|---|
| Mover | A/D |
| Saltar o volar | W/Espacio |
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

## Online

En el menú principal entra en **Online**.

- **Nickname**: editable antes de crear o unirse a una sala. Se guarda en `options.json`.
- **Puerto local (host)**: por defecto `5555`. Es el puerto UDP que abre el host y al que debe apuntar el túnel.
- **Crear Sala (Host)**: abre el puerto UDP local indicado.
- **Dirección del Host**: acepta `127.0.0.1:5555`, una IP LAN o la dirección de un túnel como `algo.gl.at.ply.gg:12345`. Se recuerda para la próxima vez. Sin puerto se usa `5555`.
- **Unirse a Sala**: si el host no responde en 10 s aparece un aviso ("El host no responde…") y vuelves al menú Online.

### Lobby

- Muestra hasta **10 jugadores** con su ping. El jugador número 11 recibe "Sala llena (10/10)".
- **Todos pueden cambiarse el nickname** desde el lobby mientras los demás se conectan y antes de que el host inicie. El cambio aparece al instante en la lista de todos y en la partida.
- Los clientes ven los **ajustes del host** (modo, tiempo de PVP, vida y modificadores activos) en el panel "AJUSTES DEL HOST".
- Solo el host inicia la partida. Se puede entrar a una partida ya empezada: el nuevo jugador aparece directamente en ella.
- Al terminar una partida, todos ven los resultados (bajas, muertes, puntos y precisión calculados por el host). Con **VOLVER AL LOBBY** se juega otra sin reconectar. Si el host inicia otra partida, los que estén en resultados entran solos.

El panel del host se desplaza con la rueda del mouse, con el deslizador lateral o con W/S y las flechas.

### Modos PVP y cooperativo

- PVP admite 3, 5, 10 o 15 minutos.
- Arena/PVP reaparecen jugadores en 2.5 segundos.
- La tabla K/D se mantiene visible mientras se pulsa `Tab` (tu fila sale en amarillo).
- Historia cooperativa adapta oleadas, enemigos y dificultad al número de participantes.
- En Historia, el jefe final aparece exactamente al alcanzar la duración elegida (3, 5 o 7 minutos).
  La partida no puede terminar por el reloj: el jefe debe ser eliminado para conseguir la victoria.
- La cantidad de enemigos se mantiene como base con 1-3 jugadores, se multiplica por 1.8 con 4-7
  jugadores y se multiplica por 3 con 8-10 jugadores.
- El Lanzallamas tiene el doble de daño y el doble de alcance.
- En cooperativo online **cada jugador elige su propia mejora** en su pantalla entre oleadas. Si alguien no elige en 20 s se le asigna una al azar, para que nadie bloquee a los demás.

### Modificadores del host

- Granadas infinitas.
- Vuelo infinito.
- Lluvia periódica de meteoritos.
- Suelo que cae (los bloques destruidos se sincronizan con todos).
- Oleadas de zombies.
- Armas con impactos explosivos.
- Bazuca secundaria para todos (se conserva al reaparecer).
- Vida al 50%, 75%, 100%, 150% o 200%.

### Menú durante la partida online

`Escape` abre un menú superpuesto, pero **la partida no se detiene** para los demás. Mientras el menú está abierto tu soldado se queda quieto. Opciones: *Continuar* y *Salir de la partida* (o *Cerrar sala* si eres el host). Si el host cierra la sala, los clientes vuelven al menú Online con el aviso "El host cerró la sala".

## Jugar por Internet con playit.gg

1. El host abre el juego, entra en **Online** y pulsa **Crear Sala (Host)**. El puerto local por defecto es `5555`.
2. En playit.gg crea un túnel **UDP** cuyo destino local sea `127.0.0.1:5555`, o el puerto que hayas puesto en *Puerto local (host)*. Deja el agente de playit abierto.
3. Comparte la **dirección completa** que da playit (`dominio:puerto`).
4. Los clientes la pegan en **Dirección del Host** y pulsan **Unirse a Sala**.
5. Recomendado: permitir `python.exe` o `Grand-Militia.exe` en el Firewall de Windows Defender (redes privadas y públicas).

Consejos:

- El ping de cada jugador aparece en el lobby y abajo a la derecha durante la partida. Por debajo de 150 ms el juego se siente fluido. El movimiento propio es instantáneo con cualquier ping.
- Si aparece "Versión del juego distinta a la del host", todos deben usar esta misma versión del proyecto.
- Si aparece "No se pudo abrir el puerto UDP…", ya hay otra sala o programa usando ese puerto. Cierra la otra ventana o cambia el puerto (y el túnel).

## Prueba local de varias ventanas

```powershell
Start-Process .\.venv\Scripts\python.exe -ArgumentList "main.py"
Start-Process .\.venv\Scripts\python.exe -ArgumentList "main.py"
```

1. En la primera ventana crea la sala.
2. En las demás escribe `127.0.0.1:5555` y únete.
3. Cambia el nickname de cada ventana desde el lobby si quieres.
4. El host configura el modo y los modificadores y luego inicia la partida.

## Arquitectura

### Entrada y ciclo principal

- `main.py`: inicia `Game`.
- `game.py`: estados del juego, menús, lobby, bucle, coordinación online y resultados.
- `input_handler.py`: teclado y mouse.

### Mundo y presentación

- `settings.py`: constantes, rutas, resolución y modos.
- `paths.py`: recursos y datos persistentes compatibles con desarrollo y PyInstaller.
- `mapgen.py`: genera únicamente `Puesto Avanzado`.
- `level.py`: carga mapas, colisiones, spawns (incluye `spawn_points(n)` para repartir hasta 10 jugadores) y fondo.
- `sprites.py`: atlas PNG/JSON y animaciones.
- `camera.py`: seguimiento, zoom dinámico y sacudida.
- `ui.py`: menú, scroll, HUD, tabla K/D y pantalla de mejoras.
- `particles.py`: partículas y efectos visuales.
- `audio.py`: efectos sintetizados y alternancia de `01.mp3`/`02.mp3`.

### Entidades y combate

- `character.py`: movimiento, vida, jetpack, combate base y modos de red (`remote`, `predict`).
- `player.py`: jugador local, remoto o predicho.
- `enemy.py`: enemigos, jefe y zombies.
- `weapon.py`: definición de las ocho armas disponibles.
- `bullet.py`: balas, llamas, cohetes y granadas.
- `items.py`: cajas de armas y objetos.
- `match.py`: reglas, oleadas, PVP, cooperativo, modificadores y roles de red (`net_role`: `None`, `"host"` o `"client"`).

### Datos y red

- `database.py`: SQLite para XP, estadísticas y partidas.
- `network.py`: `GameHost` y `GameClient`, UDP no bloqueante, protocolo v2.
- `netsync.py`: snapshots, interpolación, eventos, predicción y dispositivo remoto.
- `options.json`: volumen, pantalla completa, nombre local, nickname, puerto del host y última dirección usada.

### Modelo de red

- **Host autoritativo** para daño, vida, muertes, reapariciones, armas, munición, ítems, enemigos, oleadas, mejoras y reglas.
- **Movimiento predicho por el cliente.** Cada cliente simula al instante la física de su propio soldado y envía posición y velocidad unas 60 veces por segundo. El host la usa para colisiones y daño. Los empujones (explosiones, retroceso, golpes) vuelven al cliente como impulsos. Así el control no espera el viaje de ida y vuelta del túnel.
- **Interpolación.** Los demás jugadores, los enemigos, las balas y las granadas se dibujan con unos 100 ms de retardo, interpolando entre snapshots. Así no saltan aunque haya jitter o se pierda algún paquete.
- **Eventos.** Explosiones, sangre, números de daño, sonidos, anuncios, cadáveres e indicadores de impacto viajan con id único. Se envían dos veces y el cliente descarta los repetidos. Se reproducen sincronizados con el momento en que se dibujan.

### Flujo UDP (protocolo v2)

1. El cliente envía `HELLO` con nickname, versión y un `cid` aleatorio. Lo reenvía cada 0.5 s hasta recibir respuesta.
2. El host asigna `player_id` y `token` y responde `WELCOME`. Un `HELLO` repetido con el mismo `cid` recibe el mismo jugador, nunca un duplicado.
3. Todos los paquetes del cliente llevan `pid` y `token`. Si el túnel o el NAT cambian el puerto de origen, el host actualiza la dirección y no pierde al jugador.
4. Los clientes envían `HEARTBEAT` cada 0.25 s con su nickname y su ping. El host responde `PONG` y difunde `LOBBY` cada segundo y en cada cambio.
5. `NICK` cambia el nickname al instante.
6. `START_MATCH` lleva un `match_id` y se reenvía hasta que cada cliente lo confirma (`ACK` o su primer `INPUT`).
7. En partida el cliente envía `INPUT`: posición, velocidad, puntería, disparo mantenido y contadores de pulsaciones. Los contadores hacen que un clic de pistola, una granada o una recarga no se pierdan aunque se pierda un paquete.
8. El host envía unas 30 veces por segundo (22 con más de 5 clientes):
   - `STATE`: reglas, jugadores, eventos y datos propios del destinatario (munición, granadas, impulsos, mejoras pendientes).
   - `WORLD`: enemigos, ítems, granadas y barriles.
   - `BUL`: balas en trozos.
   - `TILES`: bloques destruidos.
9. Ningún datagrama supera 1200 bytes, para evitar la fragmentación IP que los túneles suelen descartar. Todo va comprimido con `zlib` y con la cabecera `GM2`.
10. `BYE` saca al jugador al instante. Sin noticias durante 6 s se le da por desconectado, en ambos sentidos. `CLOSED` avisa del cierre de la sala.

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

Distribuye toda la carpeta `dist\Grand-Militia\`, no solo el `.exe`. **Vuelve a compilar después de esta actualización.** La carpeta `build/` incluida es de la compilación anterior y contiene el online antiguo.

## Pruebas

```powershell
python -m pip install pytest
python -m pytest -q
python tools\smoke.py
```

- `tests/test_logic.py`: niveles, base de datos, armas y bloques destructibles.
- `tests/test_network.py`: protocolo (lobby, inicio fiable, entradas, `BYE`, `CLOSED`).
- `tests/test_online.py`: partidas reales de extremo a extremo, con host y clientes `Game` en el mismo proceso:
  - cliente que se mueve y dispara con ids no consecutivos;
  - cambio de nickname en el lobby;
  - `HELLO` repetido sin duplicar jugadores;
  - cambio del puerto de origen;
  - sala llena;
  - 10 jugadores con vuelta al lobby y segunda partida;
  - tamaño de paquete con nombres largos;
  - mejoras cooperativas.

---

## Registro de cambios (online v2)

### Causa del "estado fantasmal" (el invitado no podía moverse ni disparar)

1. **El cliente buscaba su soldado con su id de red como índice de lista** (`m.players[player_id]`). Si el id no coincidía con su posición, no encontraba su soldado y **nunca enviaba entradas**. Pasaba cuando alguien había entrado y salido antes, cuando un `HELLO` reenviado por el túnel creaba un segundo id o cuando otro jugador se desconectaba. En el host, ese jugador se quedaba quieto y se le podía matar. Ahora todo se identifica por `net_id` estable.
2. **El cliente nunca actualizaba su partida.** Solo copiaba posiciones, así que la protección de aparición se quedaba en 2.0 para siempre y todos los soldados parpadeaban semitransparentes. Ese era el aspecto "fantasma". Además, la cámara del cliente no se movía, no veía balas ni explosiones, y los ítems eran aleatorios y distintos a los del host.
3. **Windows y UDP.** Un solo ICMP "puerto inalcanzable" hacía fallar `recvfrom` (`WSAECONNRESET`) y el host dejaba de leer las entradas de ese frame. Ahora se desactiva `SIO_UDP_CONNRESET` y los errores transitorios no cortan la lectura.
4. **Sin tolerancia a túneles.** Los jugadores se identificaban solo por la dirección de origen. Si playit o el NAT cambiaban el puerto, el jugador se perdía. Ahora cada paquete lleva `pid` y `token`.

### Red y sincronización

- Nuevo protocolo v2 (`network.py`) con sesión, token, `cid` anti-duplicados, `START_MATCH` fiable, ping/`PONG`, `NICK`, `BYE`, `CLOSED`, aviso de versión distinta y aviso de sala llena.
- Nuevo `netsync.py`: predicción del movimiento propio, interpolación de entidades remotas, balas con extrapolación, eventos con id, impulsos de retroceso y explosión hacia el cliente, y sincronización de ítems, barriles, granadas y bloques del suelo que cae.
- Las armas semiautomáticas (pistola, escopeta, francotiradora, bazuca) **no disparaban en el cliente** porque nunca llegaba `fire_pressed`. Ahora usan contadores de pulsación fiables.
- La **puntería del cliente se calculaba con la cámara del host**: el ángulo enviado era incorrecto. Ahora el cliente envía su ángulo real.
- Los enemigos usaban el índice de la lista como id: al morir uno, los demás "saltaban" o cambiaban de tipo en el cliente. Ahora tienen `net_id` estable.
- Las balas ya no aparecen detrás del tirador: se dibujan desde su momento de creación, y las propias sin retardo.
- Paquetes de 1200 bytes como máximo (comprobado con 10 jugadores y nombres de 20 caracteres) y frecuencia adaptada al número de jugadores.
- Entrar a mitad de partida y salir de ella funciona: el host añade o quita al jugador al vuelo.
- El cliente detecta si el host se cae (6 s sin datos) o no responde al conectar (10 s) y vuelve al menú Online con un mensaje claro.
- Si el `WELCOME` se pierde y llega antes el `START_MATCH` (habitual al entrar a una partida empezada con pérdida de paquetes), el cliente ya no intenta crear la partida sin id: espera al `WELCOME` reenviado.

### Lobby

- **Los clientes pueden cambiarse el nickname en el lobby** (antes solo el host). El cambio se ve al instante en todas las pantallas y en la partida.
- Lista con ping por jugador, "(TÚ)" y "(HOST)", y panel con los ajustes del host visible para los clientes.
- Campo **Puerto local (host)** y la última dirección usada se recuerdan en `options.json`.
- Mensajes claros para puerto ocupado, dirección inexistente, sala llena y versión distinta.
- Corregido el título "LOBBY" duplicado que se superponía al texto de estado.

### Partida online

- Cada jugador tiene **su propia cámara**. Antes el host usaba una cámara de grupo que, con 10 jugadores, se alejaba hasta no ver nada.
- HUD con solo tu panel. Antes los 10 paneles se apilaban en la esquina derecha y el texto "Reapareces en…" de cualquier jugador salía en la pantalla de todos.
- Nombres y vida sobre los demás jugadores en todos los modos online. Solo se dibuja tu mira.
- Las sacudidas de cámara, el viñeteado de daño, los textos "E" para recoger y el retroceso visual solo afectan al jugador local.
- `Escape` ya **no congela la partida** de todos: es un menú superpuesto. Se quitó "Reiniciar" en online porque rompía la sala.
- Sin cámara lenta ni hitstop en online, que alteraban la simulación de todos.
- Anuncios con nombre ("X eliminó a Y", "X: ¡DOBLE BAJA!").
- Hasta 10 puntos de aparición repartidos por el mapa. Antes solo había 2 y los jugadores aparecían unos encima de otros.
- Cooperativo: cada jugador elige su mejora en su pantalla, con límite de 20 s. Antes el host tenía que elegir por todos.
- Resultados online en tabla para 10 jugadores con los datos del host. Cada equipo guarda en su base de datos solo la XP de su propio jugador. **VOLVER AL LOBBY** permite otra partida sin reconectar, y el host sigue atendiendo la red mientras está en resultados (antes los clientes se desconectaban a los 5 s).
- PVP con empate cuando los dos primeros quedan igual.

### Otros bugs corregidos

- "Todos con bazuca" perdía la bazuca al reaparecer y reemplazaba el AK. Ahora es arma secundaria y se conserva.
- `SO_REUSEADDR` en Windows permitía abrir dos salas en el mismo puerto y repartir el tráfico entre ellas. Ahora se usa `SO_EXCLUSIVEADDRUSE`.
- El cliente creaba ítems aleatorios propios que no existían en el host.
- Divisiones por cero en barras de vida con vida máxima 0.
