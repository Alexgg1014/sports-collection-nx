# WiiSports-NX: estado

Wii Sports nativo en Switch a partir del pack USA `SP2E01`. Objetivo: boxeo estable.

Estado actual: [HANDOFF-AK.md](HANDOFF-AK.md). Lo de abajo es el historial del arranque.

## Hecho (2026-11-04)

- `work/extracted/sys/main.dol` es `US/sys/sports/SportsPackUP.dol`, sha1 `57fa1924a967c4ecbd28c6ec6a61b7e823653dd8`.
- WiiCompiled fijado en `1912292c`, el commit de KartPadNX. Traductor compilado sin errores.
- dtk 1.8.4: 14.881 funciones, solo 353 con nombre. `MAP.txt`: 14.949 entradas.
- Traducción: 14.955 funciones en 39 s. Con datos y shards ocupa 277 MB.
- `mfspr` no soportados: 10 archivos generados, registros de sistema. Falta confirmar que son funciones que el runtime sustituye.

## Reproducir

1. `tools/dtk/dtk-windows-x86_64.exe dol split config.yml out`, desde `work/dtk`.
2. `py -3 scripts/analyze_ws.py`
3. Desde `external/wiicompiled`, con `tools/dotnet/dotnet.exe`: `translate-recursive 0x80006310`, `generate-data-init` y `emit-build-shards`, con `--project projects/wsports/recomp.yml`.

- Mario Kart PAL verificado por hash. `xmatch`: 5.453 funciones emparejadas (4.030 exactas). `rekey`: 647 de 768 direcciones; 69 registros nativos desactivados y 4 stubs; 61 coincidencias de baja confianza en `work/reports/rekey.md`.
- Retraducido con esos hooks. Configuración de PC correcta; compilación lanzada, log en `work/logs/build1.log`.

## Herramientas

`tools/` contiene .NET 8, LLVM-MinGW 20260922, CMake 4.4.5, Ninja 1.13.2 y dtk 1.8.4. `work/tree` es una copia de runtime, generated y aurora-main.

## Siguiente

1. Resolver lo que falle al compilar y buscar el primer arranque en PC.
2. Cambiar constantes `RMCP` por el ID del juego y revisar las coincidencias dudosas.
3. Mandos: en este commit `kpad.cpp` son 27 líneas, sin Wiimote real. Traer de ResortCompiled `kpad.cpp`, `wpad.cpp` y `wii_remote_input.cpp`, que ya llevan Nunchuk por puerto.
4. 2 jugadores: dos Wiimote y dos Nunchuk virtuales. Boxeo pide dos sensores por jugador, cuatro Joy-Con en total.
5. Capa Switch de KartPadNX y medir boxeo.

## Regla de trabajo

Alex pidió no iterar a prueba y error. Antes de arrancar el juego: auditoría estática (`scripts/audit.py`, informe en `work/reports/audit.md`), arreglar por lotes y una sola prueba. Para bloqueos, leer logs y `mem1.bin` antes de relanzar.

## Lote aplicado tras la auditoría

`scripts/post_rekey.sh`, `scripts/patch_dol.py` y `scripts/apply_batch.py`: lecturas VI en el DOL, fuentes IPL, barra de sensores, breakpoints GX, offset RFL 0x1B20, portada de arranque, texobj copiados, NBT, draws vacíos, `work/disc_ws` con raíz en `US/sys/sports` y `RFL_Res.dat` en la NAND.

Causa del panic ARC: el menú del pack entra en `/US/sys/sports` antes de lanzar el juego.

## Pendiente conocido

- Mandos: 0 hooks KPAD en este commit. Decidir entre traer `wiimote` de WiiCompiled a88b7b5 / ResortCompiled o usar el contrato de KartPadNX, cuyos parches van contra 1912292.
- 172 stubs GX fatales; 24 con referencias, casi todas internas a funciones con hook.
- 121 direcciones sin adaptar.

## Mandos: decisión de Alex

Debe saltar el applet de Switch para cambiar modo de sujeción u orden. Reglas por deporte:

- Deportes de un Joy-Con: un Joy-Con por jugador o perfil.
- Boxeo: dos Joy-Con por jugador.

## Reglas

No publicar código traducido, DOL ni NRO del juego: `work/` y `disc/` son locales.
