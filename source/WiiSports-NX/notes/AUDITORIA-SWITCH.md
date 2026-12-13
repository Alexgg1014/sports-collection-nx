# Auditoría contra Switch

Fecha: 2026-11-05. Estática: no se ha compilado ni probado nada en Switch.

## Base

KartPadNX fija WiiCompiled en `1912292`, el mismo commit que este proyecto. Por eso la capa de Switch es utilizable sin cambiar de versión.

## Aplicación de parches en Windows

Sobre una copia limpia del commit, en `work/switch-stage`:

| Parche | Resultado |
|---|---|
| `wiicompiled-switch-complete.patch` | Aplica: 111 archivos, 0 fallos |
| `wiicompiled-switch-runtime.patch` | Ya incluido |
| `wiicompiled-switch-fullapp.patch`, `-input` | Conflicto en esta prueba |
| `runtime/07`, `08`, `11` | Aplican |
| `runtime/01` a `06`, `09`, `10` | Conflicto en esta prueba |

Los conflictos caen en la línea 1 de archivos con CRLF, así que la hipótesis es finales de línea. KartPadNX compila en Docker y su flujo no se ha reproducido aquí. Hipótesis sin confirmar.

## Lo que falta para Switch

1. Sin Docker: `aio/` de KartPadNX compila en Windows con `KartPadNX-Builder.data` (~282 MB), que trae runtime y Aurora ya parcheados, traductor, Dawn Null + Tint y SDL3 precompilados. `aio/manifest/tools.json` fija LLVM 19.1.7, CMake 3.31 y demás. Ese árbol parcheado debería evitar los conflictos de abajo; falta confirmarlo. Sus `.dksh` son de Mario Kart: Wii Sports debe compilar los suyos con `uam`, que en `aio` se sustituye y aquí vendría de devkitPro.
2. Orden correcto: capa Switch sobre el runtime, y después `rekey.py` y `post_rekey.py`. Hoy el rekey parte del runtime de PC.
3. Mandos: KartPadNX presenta mandos Classic. Wii Sports necesita Wiimote y Nunchuk, así que hay que escribirlos sobre `input_switch.cpp`.
4. Pasadas del builder sobre el código traducido: `inject-*`, `fix-rr-*` y `inline-leaf-calls` están pensadas para direcciones de Mario Kart y no deben aplicarse sin revisarlas una a una.
5. `switch/src` y `switch/deko`: 21 archivos mencionan Mario Kart.
6. Shaders: la caché de deko3d de KartPadNX es de Mario Kart. Wii Sports necesita su propio precalentado.
7. Rendimiento: desconocido. KartPadNX pide 1785 MHz para ~60 FPS en Mario Kart. Medir boxeo, sin suponer.

## Reglas heredadas de Dusklight

Fuente: chat «Próxima update con Twilit Essential 3», de memoria y sin verificar aquí.

Gates aplicables a este proyecto:
- Toda build candidata debe salir de un commit limpio y guardar ese commit en un manifiesto. Falta implementarlo.
- Limpiar rutas personales antes de cualquier commit público: hoy `projects/wsports/recomp.yml` lleva rutas absolutas.
- `provenance-residue` antes de publicar y nada de código de souldb.
- Validar los paquetes grandes en PC antes de pasarlos a la consola.
- Subir como borrador, comparar SHA-256 y solo entonces marcar Latest.

Método:
- Observabilidad antes que optimización; NRO de laboratorio y telemetría primero.
- Una NRO por grupo de preguntas, con opciones en runtime.
- Ninguna optimización de serie sin A/B medido en consola; no copiar parches sin medir.
- Repros de 1-2 minutos.
- Cambios arriesgados tras una clave, apagados por defecto.
- Reportar siempre qué se probó en consola y qué solo compiló.

Gates solo si hay hooks o mods nativos: `hook_inline`, `no_ipa_ra`, `abi_families`, vigía. `abi_parity` solo si hay ABI externa.

Trampas a auditar en la capa deko3d (`switch/deko`):
- `DkQueueFlags_Compute` si hay compute.
- `per_warp_scratch_sz` de cada DKSH.
- Máximo 5 UBO en compute.
- Caché DKSH por contenido del shader.
- Reconstruir el bind group de texturas al cambiar de shader.
- Invalidar zcull antes de draws con depth bias.
- No leer de bloques `CpuUncached`.
- `-USWITCH` para uam.

Trampas de libnx:
- `mallinfo` en el hilo del juego da tirones de 3-6 ms.
- `swkbdShow` bloquea el hilo que lo llama.
- `pthread_rwlock_unlock` hace broadcast aunque nadie espere.
- `st_ino` es 0 en la SD y `copy_file` falla sin `fchmod`.
- Logs fuera del hilo del juego.
- Prioridad 0x3B, no 0x3F.
- `thread_local` grande encoge las pilas de libnx.
- Límite de unos 10 CodeMemory en consola.
- No depender de `argv[0]`.

Herramientas: en Git Bash `sed -i` puede quitar CRLF, lo que pudo causar conflictos en la prueba de parches. No confirmado.

## Mandos: cómo lo hace dolphin-nx

Leído de `InputCommon/ControllerInterface/Switch/Switch.cpp`, `DolphinSwitch/Launcher.cpp` y `Data/Sys/Profiles/Wiimote`. Código GPL-2.0-or-later, compatible.

- Sensores: `hidGetSixAxisSensorHandles` y `hidStartSixAxisSensor` por estilo: portátil, Pro, par de Joy-Con y Joy-Con suelto.
- Par de Joy-Con: uno es el Wiimote y el otro el acelerómetro del Nunchuk.
- Joy-Con suelto: cambia a sujeción horizontal y usa el mando izquierdo o derecho según el estilo.
- Puntero: `IMUIR` integra el giroscopio con ayuda del acelerómetro. `Total Yaw = 70`, `Accelerometer Influence = 1`, recentrar con L3 o R3.
- Alternativas de puntero: stick derecho y pantalla táctil, con sensibilidad, zona muerta y rango en el launcher.
- Perfiles por juego y puerto, con asignación de botones editable.

Diseño propuesto:

- Elegir Joy-Con derecho o izquierdo como Wiimote; el otro hace de Nunchuk.
- Puntero con giroscopio y recentrado; táctil en portátil y stick como alternativa.
- Comparar el puntero de `resort_motion` (ResortCompiled) con `IMUIR` antes de escoger.

## Mandos: nezumiiruka

`PalindromicBreadLoaf/nezumiiruka`, Dolphin para Switch con backend deko3d propio. GPLv2+. Leído `ControllerInterface/Horizon/Horizon.cpp` y `DolphinSwitch/ControllerProfilesSwitch.cpp`.

- Mapeo limpio de sensores, referencia para los ejes: acelerómetro en g y giroscopio en vueltas por segundo.
- `ToSideways` gira los ejes según sea Joy-Con izquierdo o derecho. Es la clave para Joy-Con suelto en horizontal.
- Reengancha los sensores cuando cambia el estilo: acoplar, desacoplar o reconectar Joy-Con.
- Par de Joy-Con: `sixaxis[1]` es el derecho y `sixaxis[0]` el izquierdo.
- Puntero solo por táctil o stick derecho en sus presets, sin IMUIR.
- Presets: Vertical, Sideways, Sideways Joy-Con, Nunchuk, Classic, Real Sideways y Real Nunchuk.

Decisión: ejes y reconexión de nezumiiruka; puntero con giroscopio de dolphin-nx o ResortCompiled; táctil y stick como respaldo.

## Toolkit de KartPadNX (0.1.0-Beta)

En `tools/kartpad-toolkit`, 653 MB, sin datos de juego ni ejecutar el `.exe`. Trae `build/wiicompiled-fpscr` ya parcheado, traductor, Dawn Null + Tint, SDL3, librerías precompiladas y sus shaders de Mario Kart.

`rekey.py` sobre ese árbol, salida en `work/switch/runtime`: 661 de 785 direcciones, 65 hooks desactivados. `post_rekey.py` aún no se ha pasado sobre él. El runtime parcheado es la base para Switch; ya no hacen falta los parches sueltos.

## Mandos: decisión técnica

`KPAD` no empareja con Mario Kart porque esta versión del SDK es de 2009 y su código difiere, así que en el mapa no hay `KPADRead`. No conviene engancharlo: como en ResortCompiled, dar datos en la capa `WPAD` y dejar que corra el `KPAD` traducido del propio juego. Así la detección de gestos es la original.

- Muestras de acelerómetro y Nunchuk: por `WPAD`, a la tasa del sensor.
- Puntero: simular los puntos IR que calcula `KPAD` a partir del giroscopio.
- Referencia: parches 0011 y 0019 de ResortCompiled, contra otra versión del runtime.

## Mandos: restricción de base

En este commit `kpad.cpp` del runtime de PC tiene 27 líneas. Con la capa de Switch, 148 y solo Classic. Los hooks KPAD y PAD están desactivados en el mapa actual.
