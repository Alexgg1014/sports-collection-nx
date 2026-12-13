# FIGHT, ROUND, KO y la cuenta en Switch

En PC salen. En Switch no salen FIGHT, ROUND ni los números de la cuenta, y la cuenta deja un disco negro. Investigado el 2026-11-07 sin consola.

## Qué son

Modelos 3D de nw4r::g3d en `US/SportsStatic/local.carc`, carpeta `G3D/`:

| Archivo | Modelo | Texturas | Animaciones |
|---|---|---|---|
| `box_fight_model.brres` | fight | `fight_tex_ENG` I8 512x256, `fight_ind_ENG` I8 512x256, `box_env` I8 64x64 | CHR0, CLR0 |
| `box_round_model.brres` | round1, round2, final_round | texto I4 512x128, máscara I8 32x512, marco I8 32x64, fondo I8 512x8 | CHR0, SRT0 |
| `box_KO_model.brres` | KO | `KO_tex_JPN` I8 512x256, `KO_ind_JPN` I8 512x277, `box_env` | CHR0, CLR0 |
| `box_count10.brres` | count10_1 a count10_10 | `count10_N_tex` y `_ind` I8 256x256, `box_env` | CHR0, CLR0 |

Los cuatro son translúcidos y suman su color a la imagen (mezcla `SRCALPHA, ONE`).

**FIGHT, KO y la cuenta tienen alfa 0 en su material.** Su alfa sale del registro de color C0 (TEV0 alfa = A0), y el material lo guarda a 0. Solo se ven porque la animación de color CLR0 sube el alfa de C0 de 0 a 255 y lo baja otra vez en 60 cuadros (KO: 120). Si esa animación no llega a la GPU, el modelo existe pero no suma nada: invisible.

Además usan textura indirecta: la etapa 0 lee `box_env` desplazada por la textura `_ind`, con matriz indirecta 0.

**ROUND no usa CLR0 ni textura indirecta.** Su alfa es la máscara (`round_mask`) más la mitad, menos el texto por la constante K. La animación de matriz de textura (SRT0) mueve la máscara, y la de huesos (CHR0) mueve el marco.

El disco negro de la cuenta no puede ser el número: el número suma color, y sumar negro no se ve. Es otra pieza que sí se dibuja.

Herramientas: `scripts/carc_extract.py ARCHIVO.carc DESTINO` desempaqueta; `scripts/brres_info.py X.brres` lista texturas y materiales, y sus funciones `shaders_and_mats` y `clr0` dan las etapas TEV y la animación de color.

## Descartado con el log de run55

- **Shader que falla.** El backend deko3d salta para siempre un dibujo cuyo shader uam rechaza, pero el log no tiene ningún "uam refused". `dksh_local.bin` tuvo 249 shaders en los dos arranques: no hubo shaders nuevos.
- **Shader que tarda.** `skip_unready_pipelines=true` salta un dibujo mientras su pipeline compila, pero al empezar la pelea compilan en 3-7 ms de media. Un cuadro o dos de los 60.
- **XF con escrituras parciales.** Aurora de Switch solo admite matrices completas; no hay avisos en el log.
- **Registros de color en Aurora.** El decodificado de 0xE0-0xE7 es igual en PC y en Switch.
- **Traducción de coma flotante.** Switch usa las variantes con FPSCR (`Ppc*StateInline`) y PC las simples; `fctiwz` da el mismo valor en las dos. No encontré diferencia de resultado.

## Sigue abierto

1. El juego no llega a dibujarlos en Switch (CPU).
2. Se dibujan, pero C0 queda con alfa 0: la animación de color no llega.
3. Se dibujan con el estado correcto, y se pierden en la GPU: mezcla, etapa indirecta o una copia de pantalla que Switch pone en lugar de la textura.

Una pista para 3: `KEEP_FLUSHED_COPIES_EDITS` (post_rekey) conserva una copia EFB si su RAM muestreada no cambió. Toma 64 palabras con un paso de tamaño/64. En una textura I8 512x256 ese paso es una fila de bloques y cae siempre en la columna izquierda, que en un texto centrado es cero. Haría falta, además, que la textura caiga en la misma dirección que una copia vieja. Poco probable, pero la medición lo dice (`copy=1`).

## Medición preparada: NRO 01c3a950

`perf.cfg`: `wsports_banner_diag 1`. Código en `scripts/banner_diag_edits.py`, aplicado por `stage_switch.py` y `post_rekey.py`.

- `[banner] load ...`: el juego carga una de esas texturas (las 120 primeras).
- `[banner] frame ...`: un dibujo con una de ellas llega a Aurora, como mucho cada 10 cuadros y 80 veces. Saca viewport, recorte, proyección, matriz de posición, las tres texturas (`copy=1` si es una copia de pantalla) y el volcado `[gx_diag] DRAW`, con las etapas TEV y los registros de color.

Cómo leerlo:

| Log | Significa |
|---|---|
| Sin `load` | El juego no los dibuja: problema de CPU (animación, visibilidad) |
| `load` sin `frame` | El HLE tira el dibujo antes de Aurora |
| `reg1` con alfa 0 siempre | La CLR0 no llega (`reg1` es C0) |
| `copy=1` | Switch cambió la textura por una copia de pantalla |
| Todo correcto | Se pierde en la GPU: mirar mezcla y etapa indirecta en deko3d |

Prueba: una pelea de boxeo hasta ver el inicio (FIGHT) y el round 2, o hasta una cuenta. Después, FTP sin volver a entrar.

## Resultado de run57 (NRO 01c3a950)

- **ROUND sí llega a Aurora** (cuadros 1149-1309): máscara I8 32x512 y texto I4 512x128, mezcla aditiva `SRCALPHA, ONE`, profundidad con comparación y sin escritura, etapas TEV iguales a las del archivo, matriz de posición con escala que crece de 0,002 a 22 (la animación de huesos funciona). Si no se ve, se pierde en la GPU o lo tapa la profundidad.
- FIGHT no salió en el volcado: 63 de los 80 los gastó un dibujo del menú con la misma textura I8 512x256 (al lado, IA8 64x64). La NRO 50448542 excluye ese dibujo y sube el tope a 160.

## run60 (NRO 31d85397, `wsports_banner_nodepth 1`)

Con la prueba de profundidad apagada salen ROUND, FIGHT y los números. Falta WINNER: es `G3D/all_win.brres` (I8 512x128, entorno RGB565 32x32), fuera de la firma. En `SportsStatic` hay una familia entera de estos letreros (`all_win/lose/tie/VS`, `bbl_*`, `bwg_*`, `glf_*`), así que hace falta un arreglo general, no una lista.

Sospecha principal: `ztex_skip` (Aurora de KartPadNX, por defecto 1) tira todo dibujo con textura de profundidad. Lo añadieron para la pantalla de contrarreloj de Mario Kart. Los juegos de Wii suelen resetear la profundidad con un quad con textura Z antes de dibujar encima; sin él, la profundidad de la escena tapa los letreros. Prueba subida: `ztex_skip 0` y `wsports_banner_nodepth 0`.

El Aurora de Switch usa además Z invertida (`UseReversedZ = true` en gx.hpp); el de PC no. Es la otra diferencia a mirar si `ztex_skip 0` no basta.
