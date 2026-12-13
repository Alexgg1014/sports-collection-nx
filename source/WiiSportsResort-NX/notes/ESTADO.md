# WiiSportsResort-NX: estado

## 2026-11-18: compuerta de disco para testers, NRO a9af0eb7 (la última, para el zip de traspaso)

- La compuerta de KartPadNX solo aceptaba `RMCP01.wbfs`. Ahora acepta el pack `SP2E01` como `.wbfs`/`.iso` en `sdmc:/switch/wiisportsresort/` o una extracción de Dolphin en `data/` (o `data/DATA/`).
- Es el mismo método que Wii Sports-NX:
  - `scripts/resort_disc_gate.py` parchea `disc_extractor` con `expectedId` y `remap`.
  - `platform/switch/resort_runtime_host.cpp` sustituye a `runtime_host_switch.cpp`.
  - Se aplica desde `stage_switch.py` (`resort_disc_gate()`).
- `RFL_Res.dat` sale del `RFLRes01.arc` de KartPadNX. Si no está, del de Wii Sports-NX.
- Comprobado en PC con un arnés que tiene sustitutos de libnx:
  - `RemapPack` aplicado a las 581 rutas del pack da las mismas 467 que `prepare_disc.py`.
  - Un árbol tipo Dolphin (anidado en `DATA/`) recolocado queda con exactamente los 467 archivos de `work/disc_wsr`.
  - El extractor parcheado es el de Wii Sports, ya probado allí. No había un `.wbfs` del pack para probarlo de punta a punta.
- **NRO a9af0eb7** (`a9af0eb7495436b90a3884172db5a29336daaf582ad9c54072beb7377f3e9b62`), en `work/switch/wiisportsresort-a9af0eb7.nro`, más el ELF.
  - Lleva todo lo anterior: TaskThread, GXPeekZ, fuente, VI y MotionPlus.
  - **No se ha subido a la Switch** (lo pidió la sesión de Wii Sports).

## 2026-11-10: prueba 6 (3a81ab34) llega a la intro y se cierra al saltar; NRO 45fcd8b5

- **Prueba 6:** pasa la pantalla de la correa, la de los Mii y los menús, y llega a la intro del avión (`OmkScene`). Se cierra al saltar.
  - El MotionPlus funciona: modo 5, resolvedor del juego con 635 muestras y 0 fallos.
  - Log en `work/console/run6/`.
- **Causa del crash:** `GXPeekZ` (`8003B320`) lee el EFB por `0xC8000000`. Está *inlined* en `func_802A86A4` y la usa el destello del sol (lens flare) del salto.
- **Arreglo:** `patch_dol.py` lo cambia por `li r0,-1; clrlwi r0,r0,8`, que equivale al plano lejano, `0x00FFFFFF`. Es el único `lis 0xC800` de todo el DOL.
- **NRO 45fcd8b5** (`45fcd8b5c7e419ce6c4f622022f67f8e0eb04168631a018e116da53b5eda2d86`): retraducida, subida y con el hash comprobado. **Sin probar en consola.** En la SD, el log anterior quedó como `kartpad-runtime.run6.log`.
- Pendiente de mirar: 40 líneas `copy-miss` en la prueba 6 (copias EFB que no se encuentran) y el sesgo del giroscopio, que no llega a aprenderse.

## 2026-11-10: causa del negro encontrada en PC, NRO 3a81ab34

- **Causa:** `hle/task_thread.cpp`, de KartPadNX, sustituye `EGG::TaskThread::Run` (`801C2D68`) por una versión con el EGG de Mario Kart: trabajo actual en +0x48 y cola de aviso en +0x54. El EGG de Resort los tiene en **+0x4C y +0x58**.
  - La tarea de arranque de la primera escena avisaba a la cola `0x40`, y la escena (`802317B0`) esperaba ese aviso para siempre.
  - Por eso salía negro a 60 FPS y no se leía el disco.
- **Arreglo:** `post_rekey.py` (`adapt_addresses`) cambia esos dos desplazamientos. Comprobado en PC: ahora carga `StrapScene`, `common.carc`, fuentes, mensajes, `SeqScene1/2` y `Sea`.
- **Versión PC para reproducir sin consola:** `scripts/build_pc.sh`.
  - Usa el mismo runtime y la misma traducción que Switch; solo cambia los archivos de libnx por `platform/pc/`.
  - El `.exe` va a `out/` y el disco sale de `out/UserData/Config.toml`.
  - Trazas en `platform/pc/resort_pc_trace.cpp`, con `--wrap`: petición, tarea, sondeo y rutas.
  - En `work/pc/tree/.../os_message.cpp` quedó un log temporal de envíos que solo existe en el árbol PC.
- **NRO 3a81ab34** (`3a81ab34d1a181fa220232696e3c120d21cd09a0c7decd0723e977f508603561`): subida por FTP y con el hash comprobado. **Sin probar en consola.**

## 2026-11-08: prueba 1 en consola y arreglo

- **6afcb7cd:** se cerró justo después de «preparing shaders». La causa fue que `func_8010E1E0` → `80050880` (la codificación de la fuente del OS) leyó el registro VI DTV `0xCC00206E`, que no tiene HLE.
  - Pasa porque en un disco USA el formato de TV en `0x800000CC` es 0, y la caché `r13-0x7E68` (`0x806F2858`) sigue en 0xFFFF.
  - No tiene que ver con MotionPlus.
  - Log y crash en `work/console/run1/`.
- **Arreglo:** `post_rekey.py` (en `adapt_switch_runtime`) escribe 0 (ANSI) en `0x806F2858` justo después de `InitializeDataSections()`.
- **NRO nueva:** `work/switch/wiisportsresort-fdca69cf.nro`, sha256 `fdca69cf5eba0792ce5eb6972949553a18a511239c5d3b80ac7fecad6e63329a`.
  - Se recompiló sin retraducir, editando a mano las copias preparadas con el mismo cambio.
  - Subida por FTP (SWITCH_IP:5000) y comprobado el hash en la SD.
  - En la SD, `controls.cfg` lleva `mpls_log 1`; el de `out-switch` no, porque `package_switch.py` lo regenera.
- `scripts/ftp_push.py` sube `out-switch/SD` y comprueba el tamaño de cada archivo. Nunca borra nada.
- **fdca69cf (prueba 2):** arranca y no se cierra, pero la pantalla queda en negro.
  - Va a 60 FPS y responde a los botones, pero dibuja solo unos 23 KB/s de GX, con 0 llamadas de dibujo.
  - En ningún momento llega una lectura del disco a la HLE de DVD: falta la línea `[opt] dvd_handle_cache`. En Wii Sports, en cambio, empieza a leer justo después de `[ipl] loaded font_western.bin`.
  - Log en `work/console/run2/`. En la SD quedó renombrado a `kartpad-runtime.run2.log`.
- **Prueba 3 (56d85bb2, log en `work/console/run3/`):** sigue en negro. En las instantáneas todos los hilos esperan; el principal está en el bucle de cuadro, en `80237C8C`, esperando el retrazado. Por tanto el juego está vivo, pero en una escena que no carga nada.
  - Con argc 0 llama a `DVDChangeDir` (`8009A940`) con `"/sys/resort"` en `8022E280`. Esa carpeta no existe en el disco publicado, donde los archivos están en la raíz.
  - El FST publicado está en `work/console/run3/fst_published.bin`.
- **d20bd079:** igual que 56d85bb2, más `--wrap` de DVDOpen (`8009A6D0`), DVDConvertPathToEntrynum (`8009A350`) y DVDChangeDir (`8009A940`). Registra cada ruta con su resultado en líneas `[dvdpath]`, hasta 600.
  - La lista está en `stage_switch.py` (`fit_link`) y el código en `wsports_natives.cpp`.
  - **No se ha subido:** el FTP no respondió. Está en `out-switch/SD`.
- **56d85bb2 (2026-11-09):** el DOL parcheado (`scripts/patch_dol.py` de Wii Sports-NX deja en `li 0` 15 lecturas de VI) más el arreglo de la fuente y las instantáneas de hilos. `build_switch.sh` ahora ejecuta `patch_dol.py`. Ya está en `out-switch/SD`, pero **no se ha subido**: el FTP no respondió.
- Repaso hecho con la sesión de Wii Sports (lista de su `post_rekey`): coinciden el código SP2E, la arena, IOS56, la ROM IPL, la barra de sensores, la portada «strap», los breakpoints GX y el hilo de sonido. Siguen abiertos el RFL (aquí nunca llega a inicializarse) y `RFL_DB.dat`. Su consejo: reproducir el negro en PC con el DOL parcheado.
- **19a15ceb (diagnóstico):** igual que fdca69cf, más dos instantáneas de los hilos del juego en el log (`[diag] snapshot`), a los 15 s y a los 30 s de la primera imagen. Subida y con el hash comprobado.

## 2026-11-08 (tarde): NRO con MotionPlus, sin probar en consola

- NRO: `work/switch/wiisportsresort-6afcb7cd.nro`, sha256 `6afcb7cd0e0cafe1d2bccbd06a336dd1c297363403d6ade01cdafdc558d5bdb1`, 92 MB. ELF: `work/switch/kartpad_full-6afcb7cd.elf`.
- `out-switch/SD` ya lleva esta NRO (0,75 GiB). **No se ha subido ni publicado.**
- Novedad: MotionPlus con el giroscopio del Joy-Con, calculado por el resolvedor del propio juego. Detalle y direcciones en `PLAN.md`, apartado 3, «El KPAD del pack no es el del PAL».
- Comprobado en PC: compila; las llamadas del juego a las 4 funciones enganchadas nuevas pasan por el mismo camino que `WPADProbe`, que ya funciona en consola. **El movimiento no se ha probado.**

### Qué mirar en la prueba

1. Que llegue al menú principal y que un deporte (tenis de mesa o espadas) no pida conectar MotionPlus.
2. En el log (`/switch/wiisportsresort/kartpad-runtime.log`):
   - `[mpls] chan 0: mode 0 -> 4` (o 5): el juego encendió el MotionPlus.
   - `[mpls] ... solved N failed 0`: el resolvedor del juego se ejecuta. Si `failed` sube y `solved` no, falta la zona de trabajo.
   - `[mpls] chan 0: control mode ...`: el SDK pidió calibrar y se le contestó.
3. Si un giro sale al revés (girar la muñeca a la derecha gira la espada a la izquierda), se cambia en `controls.cfg` sin recompilar: `gyro_sign_yaw -1`, `gyro_sign_pitch -1` o `gyro_sign_roll -1`. `mpls_log 1` da una línea por segundo.
4. Pulsar el stick del Joy-Con recentra.

## 2026-11-08: primera NRO, sin probar en consola

- NRO: `work/switch/wiisportsresort-c5607366.nro`. Es la misma que `work/switch/ws/build/switch-fullapp/wiisportsresort.nro`.
  - sha256 `c5607366ef1f7bccb10a58e18780d6fb7ab7c37142c7ad2296bb81c6e3fea0d3`, 92 MB.
  - El ELF para los informes de crash es `work/switch/kartpad_full-c5607366.elf`.
- Tarjeta SD preparada en local: `out-switch/SD`, 0,75 GiB. Lleva `switch/wiisportsresort.nro` y `switch/wiisportsresort/`. **No se ha subido ni publicado.**
- Disco: el pack USA `SP2E01`, con Resort de `US/sys/resort/WiiSports2P.dol`.
- Compilación completa: unos 11 minutos (preparación, traducción, configuración y compilación), con 0 errores.

### Qué hace esta NRO

Es el runtime de Wii Sports-NX pasado a Resort. Lleva:
- Los Joy-Con como Wii Remote o Nunchuk, igual que en Wii Sports.
- Los arreglos de GPU y de hilos de Wii Sports.
- El salto de la película de MotionPlus.

**Todavía no tiene MotionPlus.** Debería llegar al menú principal, pero los deportes que exigen MotionPlus pedirán conectarlo. Eso es el siguiente paso del plan.

### Qué mirar en la primera prueba (cuando Alex diga)

1. ¿Llega a la pantalla de aviso, al título y al menú principal?
2. El log está en `/switch/wiisportsresort/kartpad-runtime.log` y los crash en `/atmosphere/crash_reports`. Con el ELF de arriba, `scripts/log_report.py` los resume.
3. Si falla al arrancar, mirar primero `work/reports/rekey.md` (60 enganches desactivados).

## Reproducir

```bash
cp config.env.example config.env   # rutas a los discos y a Wii Sports-NX
source config.env
py -3 scripts/prepare_disc.py "$RESORT_RVZ" "$MKW_RVZ"
(cd work/dtk && "$WSNX/tools/dtk/dtk-windows-x86_64.exe" dol split config.yml out)
py -3 scripts/analyze_wsr.py
bash scripts/build_switch.sh          # rekey + post_rekey + toolkit + traducir + compilar
py -3 scripts/package_switch.py       # out-switch/SD
```

`tools/kartpad-toolkit` es una copia propia del toolkit de Wii Sports-NX (`cp -r`). El árbol de trabajo enlaza sus archivos, así que nunca escribe en el de Wii Sports-NX.

## Trampas encontradas

- En `build_switch.sh` las rutas de Windows (`D:/…`) rompen el `PATH` de bash, porque los dos puntos lo cortan. `WSNX` se pasa por `cygpath -u`.
- Las direcciones que solo tienen dígitos no dicen si van en mayúsculas o en minúsculas: `DVDReadPrio_8009AA80` va en mayúsculas. `post_rekey.py` falla, como debe, si no encuentra el texto.
- El `post_rekey.py` de Wii Sports-NX copiado el 2026-11-08 tenía un error de sintaxis («bowling's» dentro de una cadena con comillas simples). Está arreglado aquí, no allí.
