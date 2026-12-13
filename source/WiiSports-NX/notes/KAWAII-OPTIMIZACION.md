# Cómo optimiza Kawaii (KartPadNX) y qué nos sirve

Releído el 2026-11-07 en `external/kartpadnx` y el toolkit (`tools/kartpad-toolkit`). Melee-NX queda fuera: declara código de souldb.

Su método es siempre el mismo: medir con el perfilador de consola, y luego atacar lo que sale arriba con opciones de `perf.cfg`, nativos o PGO. Nosotros optimizábamos con los contadores por segundo, que dicen cuánto tarda cada hilo pero no en qué función.

## Lo que trae y no usábamos

| Herramienta | Qué hace | Estado aquí |
|---|---|---|
| Perfilador `switch/src/prof_switch.cpp` | Pausa el hilo del juego (y el hilo GX y el worker de Aurora, `prof_roles 192`) 750 veces por segundo y guarda dónde estaba en `prof.bin` | Ya estaba en la NRO, pero su arranque automático mira el reloj de carrera de Mario Kart. **Arreglado en NRO 21fb46d5**: arranca con los segundos de juego (más de 3000 listas por segundo) |
| `builder/prof-report.py` | Pone nombre a cada muestra con el ELF de esa build y lista las funciones más calientes por hilo | Funciona. Hay que guardar el ELF de cada NRO: `work/switch/kartpad_full-<hash>.elf` |
| PGO por muestreo `builder/pgo-gen.py` | Convierte varios `prof.bin` en un perfil de LLVM y un orden de funciones; la build los usa con `KARTPAD_PGO_PROFILE` | Kawaii lo usa por defecto en sus builds (`private/pgo/current`). Nosotros nada. Necesita una build con `KARTPAD_PROFILE_LINES` para grabar |
| Nativos de matrices y vectores (`native_matrix.cpp`, `native_vector.cpp`) | `PSMTXConcat` y familia en C++ nativo en vez de traducido | Quitados porque van con direcciones y constantes de Mario Kart. Portables a este juego si el perfil los pone arriba; exige retraducir (40 min) |
| Atajos de listas `dl_class_cache`, `dl_vat_gen_skip`, `dl_vat_row_mask`, `lyt_direct` | Abaratan cada lista de dibujo | En KartPadNX van a 1. Aquí a 0 desde la caza del crash. Se prueban en `perf.cfg` |
| `builder/optimize-translated-compares.py` | Reutiliza la comparación de coma flotante cuando dos seguidas son iguales | Ganancia pequeña; después del PGO |
| ThinLTO entre shards | Optimiza entre trozos del código traducido | Experimental y apagado también en KartPadNX. No |

## Orden propuesto

1. **Perfil de boxeo y tenis** con la NRO 21fb46d5 y en `perf.cfg`: `prof_race_seconds 30`, `prof_race_every 1`, `prof_race_start 10`. Cada tramo de juego deja su `prof-race-NN.bin`. Coste: algo de FPS mientras graba.
2. Con el informe: si arriba hay funciones del SDK (`PSMTX*`, `memcpy`, `GX*`), nativos; si es el HLE de GX, los atajos de listas; si está repartido, PGO.
3. **PGO**: una build con líneas para grabar, unas partidas, y la build final con el perfil. En Dusklight ya lo hicimos (memoria PGO1) y sabemos sus trampas.
4. El hilo GX sigue siendo la mayor ganancia medida (43 a 50-56 FPS en boxeo), pero hoy da la basura de comandos y las L/R. Se arregla antes de darlo por bueno.

## Cómo leer un perfil

```
py -3 tools/kartpad-toolkit/builder/prof-report.py work/logs/console/runNN/prof-race-01.bin work/switch/kartpad_full-21fb46d5.elf --top 40
```

Los papeles: 0 juego, 6 worker de Aurora, 7 hilo GX.

## Primer perfil (run59, NRO b9a5976d, hilo GX apagado)

Hilo del juego, 30 s de pelea de boxeo (`prof-race-03`) y otro tramo de juego (`prof-race-05`):

| Parte | Boxeo | Otro tramo |
|---|---|---|
| Código del juego traducido | 39 % | 46 % |
| HLE de GX y Aurora en el hilo del juego | 34 % | 27 % |
| `__ieee754_sqrt` por software | 5,7 % | 1,3 % |
| Audio (AX) | 3,7 % | 3,5 % |
| Matrices PSMTX | 1,1 % | 2,7 % |

- El HLE de GX es lo que el hilo GX saca de aquí: por eso da 43 a 55 FPS. Su fallo (comandos basura, L/R) es lo primero.
- `sqrt` nativa ya está: `platform/switch/wsports_natives.cpp`, envuelta en el enlazado como los nativos de KartPadNX, sin retraducir. NRO 31d85397, sin probar en consola.
- Dentro del HLE, `GXSetVtxAttrFmt` y compañía suman ~6 %: es lo que atacan `dl_vat_gen_skip` y `dl_vat_row_mask`, hoy a 0.
- Informe: `py -3 tools/kartpad-toolkit/builder/prof-report.py PROF.bin work/switch/kartpad_full-<hash>.elf --nm <ruta absoluta a llvm-nm.exe> --symbolizer <ruta absoluta a tools/llvm-mingw-*/bin/llvm-symbolizer.exe>`.

## Repaso del 2026-11-08 (KartPadNX hasta a251f53)

- Lo nuevo es sobre todo builder web y updater. Para el renderer: módulos WGSL y pipelines son handles propios del backend deko3d, sin Dawn (Dawn costaba ~3 ms por módulo aquí, run65; la compilación uam ~50 ms sigue igual). Aplicado como `scripts/deko_native_modules.patch` desde `stage_switch.py` `native_shader_modules()`. NRO fde3f25b = 857f1d50 + esto, sin probar.
- PGO instrumentado (0598dac): no sirve aquí. Su perfil necesita llvm-profdata 19; el nuestro es 23 y clang 19 rechaza su formato («unsupported instrumentation profile format version»).
- PGO por muestreo sí: clang 19 lee el `.prof` y el `.extbin` que escribe profdata 23 (probado). Build con líneas: NRO 83d899fd en `switch-fullapp-lines` (`WSPORTS_BUILD_DIR`, `WSPORTS_CMAKE_EXTRA` en `build_switch.sh`), mismo código que 857f1d50. Tras la sesión: `pgo_make.sh RUNDIR` (scratchpad) genera el perfil y recompila la build principal con `KARTPAD_PGO_PROFILE` + `KARTPAD_PGO_ALL` (~30 min con la máquina cargada).
- Otros repos de Kawaii: BattleShipNX (Smash 64, libultraship), MKVDCU y rexglue (Xbox 360): nada aplicable.

## Melee-NX (estudiado el 2026-11-09, a petición de Alex)

Es el decomp `melee-pc` sobre Aurora/Dawn/NVK, no una recompilación. Lo que viene de souldb (dusklight-nx): `sdl-dusklight-*.patch` y `aurora-switch-gx-cpu.patch` («Dusklight-derived»).

| Idea | Estado aquí |
|---|---|
| Uber shader (`aurora-switch-uber-shader.patch`, `switch/src/uber_wgsl.hpp`, `uber_layout.hpp`; d5795cd) | **No lo tenemos.** Un solo shader WGSL que interpreta todo el estado GX desde un bloque uniforme de 4,4 KB; dibuja mientras compila el shader exacto en vez de saltar el dibujo. Sin texturas indirectas (los letreros del boxeo las usan). Se apaga solo si los cuadros se hunden con dibujos uber en pantalla: en Switch es lento. Por defecto apagado (`AURORA_UBER`). Portarlo es trabajo de días: otro Aurora y el backend deko3d (Tint→uam) |
| Estado redundante + caché de análisis de shader (gx-cpu, de souldb) | Ya cubierto en el Aurora de KartPadNX: ignora escrituras CP/XF iguales y cachea config→pipeline+shaderInfo (4 vías + memo por generación) |
| Barrido de afinidad (`affinity baseline/main/split`) | Ya cubierto: guest núcleo 1, gx_hle solo en el 2 (prio 41), workers en el 0; mix_worker en el 2 con prio 44 |
| Caché de blobs Dawn/NVK, recuperación de descriptores | No aplica: usamos deko3d (dksh) |
| Texturas `no_cache` (vídeo THP) siempre sucias | No aplica a Wii Sports |
| Presupuesto de caché de archivos 64→256 MB (hitches por releer del SD) | Revisar si hay tirones al cargar en este juego |
