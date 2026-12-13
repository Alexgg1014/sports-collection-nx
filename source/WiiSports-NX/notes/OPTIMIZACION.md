# Optimización de Wii Sports en Switch

Objetivo de Alex: 60 FPS en tenis de 2 a 4 jugadores y boxeo de 2, boliche al 100 %. Golf y béisbol, después.

Primero el crash al golpear: sin estabilidad, medir FPS no sirve.

## Medido en consola

| Escena | Condición | FPS | Grabación CPU por cuadro | Envíos a GPU por cuadro |
|---|---|---|---|---|
| Pelea de boxeo | hilo GX activo | 55-57 | no medido | no medido |
| Pelea de boxeo | hilo GX apagado | 41-50 | no medido | no medido |
| Pelea de boxeo (run55, 252 s) | hilo GX, mezcla y reverberación apagados | mediana 43 | hilo del juego 86 % de un núcleo: 19,9 ms por cuadro, 3,4 de ellos en listas de dibujo | 2,0 |
| Tramo tranquilo (run26) | sin diagnóstico | 59 | 6,3 ms | 3,6 |
| Menú de tenis | protección síncrona | 10-13 | 48-72 ms | 447-670 |
| Partida de tenis | con `gpu_steady_v9` | 26-28 | 62-65 ms | 640-670 |

El tenis nunca se ha medido sin `gpu_steady_v9` y sin la protección síncrona activa.

En run55 el freno es la CPU: el hilo del juego va al 86 % (máximo 100 %) y la GPU espera poco (valla de cuadro 0-15 ms según el tramo, sin relación con los FPS). Para 60 FPS hacen falta 16,7 ms por cuadro: sobran unos 3,3 ms. Las listas de dibujo son 3,4 ms y el hilo GX las saca del hilo del juego, así que la prueba que más promete es la del hilo GX otra vez activo (ya puesto en la SD, sin probar desde el arreglo del crash).

## Tenis de 2 jugadores (run24, la del reporte de 12-13 y 26 FPS)

Esa prueba llevaba `gpu_steady_v9 1` en `perf.cfg` y el guard de copias con umbral 16. La SD de hoy no tiene ninguno de los dos: v9 está apagado y el umbral es 40. El tenis no se ha probado desde entonces.

- **Menú (Single game / Best of 3 / 5) a 12-13 FPS:** casi todos los segundos en modo síncrono de GPU (el guard se volvía a encender cada segundo). Cada operación espera a la anterior: 640-670 envíos y 62-72 ms de grabación por cuadro. Ningún hilo pasa del 23 %: todos esperan. Sin modo síncrono, el mismo menú iba a 50.
- **Partido a 26-28 FPS:** ningún hilo lleno (juego 41 %, hilo GX 49 %, worker de Aurora 57 %, frame worker 30 %). Tres causas medidas:
  1. `gpu_steady_v9` activo. KartPadNX midió su coste: unos 80 envíos y 3-6 ms más de grabación por cuadro, y la espera GX del juego de 6 a 45-230 ms/s.
  2. 600-620 listas de dibujo por cuadro, 2,4 veces las del boxeo (252). En el hilo GX son 208 ms/s.
  3. Dos `GXDrawDone` por cuadro. Cada uno hace que el juego espere a que el hilo GX y Aurora terminen todo lo anterior, así que los tres hilos se turnan en lugar de trabajar a la vez. El boxeo también tiene dos, pero con la mitad de listas llegó a 56.
- **Menú antes del modo síncrono, 50 FPS:** 72 esperas por cuadro de las funciones que leen el formato de vértices (`gxh_vtx_shadow 0`). Con `gxh_vtx_shadow 1` responden sin esperar al hilo GX; no se ha probado en este juego.

Siguiente prueba de tenis: tal como está la SD (sin v9, umbral 40, hilo GX activo). Si el partido no llega a 60, probar uno a uno `dl_class_cache 1`, `dl_vat_gen_skip 1`, `dl_vat_row_mask 1` y `gxh_vtx_shadow 1`, todos en `perf.cfg`, sin NRO nueva.

## Lo que frena hoy, de mayor a menor sospecha

1. **Modo síncrono de la GPU.** Con él, cada operación espera a la anterior. Es lo que da 10 FPS en menús. Se dispara con 40 copias de 128x128 en 33 ms o con 128 KiB de disco en 500 ms.
2. **Copias de Mii repetidas.** Texturas de 128x128 con mips que el juego rehace muchas veces por cuadro. Falta saber por qué. En hardware real parecen hacerse una vez. Si se rehacen por un fallo del port, arreglarlo vale más que cualquier otra cosa.
3. **Hilo GX apagado.** Cuesta unos 10 FPS en boxeo. Con él activo salen las letras L/R en el VS y falta la barra de vida.
4. **Hilo de sonido no alojado.** En Mario Kart corre aparte. Aquí no, porque la comprobación compara la primera instrucción y este juego tiene otro tamaño de marco: `stwu r1,-32(r1)` contra `-16`. La dirección sí coincide.
5. **Nativos de Mario Kart.** Matrices, vectores y escena se quitaron por ir atados a sus direcciones. Portarlos es trabajo grande.
6. **Atajos de listas de dibujo.** `lyt_direct`, `dl_class_cache`, `dl_vat_gen_skip` y `dl_vat_row_mask` ya van a 1 por defecto (run65, líneas `[opt]`). Siguen apagadas por la basura de comandos: `gxh_ef_dummy_strip`, `gxh_inline_capture`, `gxh_vertex_payload_shadow` y `gxh_vtx_setter_batch`; también `wsports_snd_host`.

## Plan, una NRO por grupo y opciones en `perf.cfg`

1. Cerrar el crash. Prueba pendiente: `fake_motion 1` en `controls.cfg`.
2. `wsports_snd_host 1`: alojar el hilo de sonido. Si funciona, además libera el hilo principal y prueba la ruta que Mario Kart usa siempre.
3. Tenis sin diagnóstico: medir FPS reales.
4. Contar copias por cuadro con `gx_diag 1` en el menú de tenis y buscar por qué se repiten.
5. Volver a activar el hilo GX cuando se entienda el fallo del VS.
6. Probar uno a uno los atajos de listas de dibujo.

## Descartado

`GXSetDrawSync` es del medidor de rendimiento de EGG (`EGG::ProcessMeter`), no afecta al dibujo. `MusicAttenuation` no escribe nada: `TickGuest` sale al entrar y el offset de volumen coincide con el juego.

## Tenis a 2 (2026-11-09)

Sin medida reciente: lo último es run24 (26-28 FPS con v9 activo). Allí ningún hilo iba lleno: 600-620 listas por cuadro y dos `GXDrawDone` hacen que juego, hilo GX y Aurora se turnen. La NRO 83d899fd cambia el modo de espera en vivo con + y − (normal, al final del cuadro, sin espera) y graba perfiles de los hilos del juego, GX, Aurora y audio. Es la medida que falta antes de tocar nada más.

### run67 (2026-11-09): modos de DrawDone en consola

NRO 83d899fd, box 2P y tenis 2P. Los tres modos (espera normal, al final del cuadro, sin espera) dan
lo mismo: ~40 FPS en box 2P, 39-42 en todos. Alex tampoco notó diferencia. La espera de DrawDone no
es el freno en 2P: en run66 (857f1d50, box 2P) guest 61 %, gx_hle 42 %, gx_worker 54 %, y los dos
workers esperan ~440 ms/s, o sea que el hilo del juego tampoco va lleno. Se queda el modo normal.
Siguiente sospechoso: el propio cuadro del juego (dos vistas = el doble de DL) y la GPU; mirar el
perfil de run67 (prof-race-*.bin) por funciones calientes del guest antes de tocar más hilos.
Perfil PGO ws-run67 generado de esas mismas capturas (la mitad de muestras sin líneas: código sin
-gline-tables, p. ej. libnx/newlib).
