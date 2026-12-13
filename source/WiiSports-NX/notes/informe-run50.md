## Crash

`CRASH desc 0x101 pc 00000001369d4640 lr 0000000000014000 sp 000000004a698df0 far 000000059b503279 esr 92000005`

- live (80510bf0): nw4r::g3d::DrawResMdlLoop(byteCode) <- nw4r::g3d::DrawResMdlDirectly <- nw4r::g3d::ScnMdlSimple::G3dProc <- nw4r::g3d::ScnObjGather::DrawOpa <- nw4r::g3d::ScnRoot::DrawOpa <- func_800AA888 <- func_801E8AE4 <- func_801E69A0
- ambient (80510bf0): nw4r::g3d::DrawResMdlLoop(byteCode) <- nw4r::g3d::DrawResMdlDirectly <- nw4r::g3d::ScnMdlSimple::G3dProc <- nw4r::g3d::ScnObjGather::DrawOpa <- nw4r::g3d::ScnRoot::DrawOpa <- func_800AA888 <- func_801E8AE4 <- func_801E69A0

## FPS

460 s con imagen. Mediana 62, peor 5 % 41, segundos bajo 57: 188 (40 %). CPU 1020 MHz.

Segundos lentos que coinciden con cada causa (pueden solaparse):

- listas de dibujo >100 ms/s: 168
- espera del hilo GX >100 ms/s: 22
- modo síncrono de GPU: 8
- compilando shaders: 5
- lectura de disco >50 ms/s: 3

Tramos de 10 s:

| s | FPS medio | peor cuadro ms | p95 ms | síncrono | shaders | listas ms/s | disco ms/s |
|---|---|---|---|---|---|---|---|
| 0 | 55 | 758 | 33 | 4 | 424 | 0 | 14 |
| 10 | 61 | 17 | 17 | 0 | 0 | 0 | 0 |
| 20 | 62 | 77 | 17 | 3 | 0 | 4 | 6 |
| 30 | 62 | 17 | 17 | 0 | 0 | 5 | 0 |
| 40 | 62 | 17 | 17 | 0 | 0 | 5 | 0 |
| 50 | 62 | 17 | 17 | 0 | 0 | 5 | 0 |
| 60 | 63 | 17 | 17 | 0 | 0 | 5 | 0 |
| 70 | 62 | 17 | 17 | 0 | 0 | 5 | 0 |
| 80 | 63 | 17 | 17 | 0 | 0 | 5 | 0 |
| 90 | 62 | 17 | 17 | 0 | 0 | 5 | 0 |
| 100 | 62 | 17 | 17 | 0 | 0 | 5 | 0 |
| 110 | 62 | 17 | 17 | 0 | 0 | 5 | 0 |
| 120 | 62 | 17 | 17 | 0 | 0 | 6 | 0 |
| 130 | 62 | 17 | 17 | 0 | 0 | 6 | 0 |
| 140 | 62 | 17 | 17 | 0 | 0 | 6 | 0 |
| 150 | 62 | 17 | 17 | 0 | 0 | 5 | 0 |
| 160 | 62 | 25 | 17 | 0 | 0 | 5 | 0 |
| 170 | 62 | 17 | 17 | 0 | 0 | 5 | 0 |
| 180 | 62 | 17 | 17 | 0 | 0 | 5 | 0 |
| 190 | 62 | 17 | 17 | 0 | 0 | 5 | 0 |
| 200 | 62 | 17 | 17 | 0 | 0 | 5 | 0 |
| 210 | 63 | 17 | 17 | 0 | 0 | 5 | 0 |
| 220 | 62 | 17 | 17 | 0 | 0 | 5 | 0 |
| 230 | 62 | 17 | 17 | 0 | 0 | 5 | 0 |
| 240 | 62 | 17 | 17 | 0 | 0 | 5 | 0 |
| 250 | 62 | 17 | 17 | 0 | 0 | 5 | 1 |
| 260 | 60 | 51 | 28 | 2 | 0 | 8 | 1 |
| 270 | 47 | 126 | 35 | 1 | 0 | 27 | 0 |
| 280 | 29 | 1295 | 1295 | 3 | 0 | 97 | 18 |
| 290 | 54 | 34 | 26 | 0 | 0 | 209 | 0 |
| 300 | 46 | 42 | 30 | 0 | 2 | 148 | 0 |
| 310 | 44 | 31 | 30 | 0 | 0 | 152 | 0 |
| 320 | 43 | 30 | 30 | 0 | 0 | 148 | 0 |
| 330 | 47 | 30 | 30 | 0 | 0 | 146 | 0 |
| 340 | 50 | 27 | 27 | 0 | 0 | 141 | 0 |
| 350 | 49 | 27 | 27 | 0 | 2 | 163 | 0 |
| 360 | 44 | 30 | 30 | 0 | 0 | 152 | 0 |
| 370 | 44 | 30 | 30 | 0 | 0 | 156 | 0 |
| 380 | 47 | 30 | 30 | 0 | 0 | 132 | 0 |
| 390 | 50 | 29 | 29 | 0 | 0 | 188 | 0 |
| 400 | 46 | 30 | 30 | 0 | 0 | 192 | 0 |
| 410 | 43 | 31 | 30 | 0 | 0 | 150 | 0 |
| 420 | 44 | 30 | 30 | 0 | 0 | 169 | 0 |
| 430 | 49 | 27 | 26 | 0 | 0 | 195 | 0 |
| 440 | 49 | 28 | 27 | 0 | 0 | 154 | 0 |
| 450 | 51 | 176 | 33 | 0 | 2 | 187 | 0 |

## GPU por tramo

- cuadros 1-1683: 56.1/s, grabación 7.41 ms, peor 35.09 ms, 17.1 envíos por cuadro
- cuadros 1684-3484: 60.0/s, grabación 6.12 ms, peor 9.35 ms, 2.0 envíos por cuadro
- cuadros 3485-5285: 60.0/s, grabación 6.15 ms, peor 28.62 ms, 2.0 envíos por cuadro
- cuadros 5286-7086: 60.0/s, grabación 6.01 ms, peor 22.50 ms, 2.0 envíos por cuadro
- cuadros 7087-8887: 60.0/s, grabación 5.89 ms, peor 10.10 ms, 2.0 envíos por cuadro
- cuadros 8888-10688: 60.0/s, grabación 6.26 ms, peor 11.16 ms, 2.0 envíos por cuadro
- cuadros 10689-12489: 60.0/s, grabación 6.08 ms, peor 13.40 ms, 2.0 envíos por cuadro
- cuadros 12490-14289: 60.0/s, grabación 6.13 ms, peor 13.01 ms, 2.0 envíos por cuadro
- cuadros 14290-16090: 60.0/s, grabación 6.22 ms, peor 24.28 ms, 2.0 envíos por cuadro
- cuadros 16091-17396: 43.5/s, grabación 8.85 ms, peor 2112.50 ms, 29.5 envíos por cuadro
- cuadros 17397-18801: 46.8/s, grabación 2.91 ms, peor 25.91 ms, 2.0 envíos por cuadro
- cuadros 18802-20137: 44.5/s, grabación 2.70 ms, peor 9.90 ms, 2.0 envíos por cuadro
- cuadros 20138-21478: 44.7/s, grabación 3.05 ms, peor 31.86 ms, 2.0 envíos por cuadro
- cuadros 21479-22847: 45.6/s, grabación 2.84 ms, peor 21.30 ms, 2.0 envíos por cuadro
- cuadros 22848-24155: 43.6/s, grabación 2.88 ms, peor 29.49 ms, 2.0 envíos por cuadro

