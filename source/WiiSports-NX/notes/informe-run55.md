## FPS

281 s con imagen. Mediana 43, peor 5 % 32, segundos bajo 57: 267 (95 %). CPU 1020 MHz.

Segundos lentos que coinciden con cada causa (pueden solaparse):

- listas de dibujo >100 ms/s: 245
- espera del hilo GX >100 ms/s: 117
- compilando shaders: 41
- modo síncrono de GPU: 15
- lectura de disco >50 ms/s: 4

Tramos de 10 s:

| s | FPS medio | peor cuadro ms | p95 ms | síncrono | shaders | listas ms/s | disco ms/s |
|---|---|---|---|---|---|---|---|
| 0 | 55 | 755 | 33 | 4 | 6 | 0 | 13 |
| 10 | 54 | 74 | 28 | 6 | 64 | 20 | 7 |
| 20 | 41 | 794 | 794 | 1 | 21 | 22 | 20 |
| 30 | 34 | 1268 | 106 | 1 | 114 | 187 | 0 |
| 40 | 54 | 33 | 26 | 0 | 27 | 195 | 0 |
| 50 | 50 | 37 | 29 | 0 | 4 | 168 | 0 |
| 60 | 45 | 31 | 30 | 0 | 4 | 158 | 0 |
| 70 | 43 | 30 | 27 | 0 | 10 | 129 | 0 |
| 80 | 43 | 29 | 27 | 0 | 0 | 127 | 0 |
| 90 | 42 | 30 | 27 | 0 | 0 | 126 | 0 |
| 100 | 42 | 29 | 28 | 0 | 0 | 126 | 0 |
| 110 | 42 | 30 | 27 | 0 | 0 | 126 | 0 |
| 120 | 43 | 29 | 27 | 0 | 0 | 126 | 0 |
| 130 | 42 | 30 | 27 | 0 | 0 | 127 | 0 |
| 140 | 43 | 30 | 27 | 0 | 0 | 127 | 0 |
| 150 | 43 | 31 | 29 | 0 | 0 | 128 | 0 |
| 160 | 47 | 30 | 30 | 0 | 1 | 146 | 0 |
| 170 | 47 | 27 | 26 | 0 | 0 | 133 | 0 |
| 180 | 47 | 29 | 28 | 0 | 2 | 160 | 0 |
| 190 | 48 | 27 | 27 | 0 | 1 | 176 | 0 |
| 200 | 43 | 33 | 33 | 0 | 4 | 161 | 0 |
| 210 | 41 | 33 | 33 | 0 | 0 | 159 | 0 |
| 220 | 46 | 31 | 30 | 0 | 0 | 142 | 0 |
| 230 | 52 | 28 | 26 | 0 | 0 | 146 | 0 |
| 240 | 50 | 29 | 29 | 0 | 2 | 170 | 0 |
| 250 | 33 | 863 | 863 | 3 | 32 | 160 | 1 |
| 260 | 36 | 60 | 34 | 1 | 10 | 218 | 0 |
| 270 | 32 | 152 | 66 | 3 | 3 | 193 | 0 |
| 280 | 34 | 33 | 33 | 1 | 0 | 213 | 33 |

## GPU por tramo

- cuadros 1-1463: 46.6/s, grabación 9.26 ms, peor 2050.90 ms, 34.1 envíos por cuadro
- cuadros 1464-2788: 44.1/s, grabación 3.71 ms, peor 161.89 ms, 10.2 envíos por cuadro
- cuadros 2789-4064: 42.5/s, grabación 2.73 ms, peor 25.13 ms, 2.0 envíos por cuadro
- cuadros 4065-5304: 41.3/s, grabación 2.48 ms, peor 7.85 ms, 2.0 envíos por cuadro
- cuadros 5305-6544: 41.3/s, grabación 2.48 ms, peor 9.09 ms, 2.0 envíos por cuadro
- cuadros 6545-7855: 43.7/s, grabación 2.63 ms, peor 21.00 ms, 2.0 envíos por cuadro
- cuadros 7856-9226: 45.7/s, grabación 2.90 ms, peor 20.13 ms, 2.0 envíos por cuadro
- cuadros 9227-10493: 42.2/s, grabación 2.80 ms, peor 9.27 ms, 2.0 envíos por cuadro
- cuadros 10494-11758: 42.1/s, grabación 5.23 ms, peor 69.98 ms, 20.2 envíos por cuadro

