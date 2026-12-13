# spm-nx (Eladerino/spm-nx), repaso 2026-11-09

Super Paper Mario en Switch sobre WiiCompiled + Aurora + deko3d. Clon de solo lectura en
`external/spm-nx` (40c2c4c, 2026-11-09). GPL-3.0; viene de NewSuperPaperBros (JosiahG); su `deko/`
viene de SwitchWaker (MPL-2.0). No menciona dusklight ni souldb. Commits de Brandon (Glynn).
No hay permiso pedido: de momento solo ideas.

Misma arquitectura que la nuestra (hilo del juego, decodificador GX, GX worker que reproduce
registros, frame worker de Aurora), y los mismos síntomas: 2D pesado a ~40, 3D a 30-36.

## Qué hicieron y si nos aplica

| Suyo | Efecto en su consola | Nosotros |
|---|---|---|
| `gxsvclate`: en una espera al worker, el servicio de tiempo (VI, alarmas, audio) solo corre tras 4 ms | 3D 30 -> 36 FPS | No aplica tal cual: `ProducerWait` (gx_hle_thread.cpp) no corre el servicio mientras espera. Mirar si `ServiceDeferredTimingDuringGxWork` (gx_vertex.cpp) procesa retraces a mitad de cuadro y fuerza 2 retraces por cuadro: es la misma causa que ellos describen |
| `gxfutex`: despertar sin pérdidas | ninguno medible | nada que hacer |
| Hash Zobrist incremental del layout de vértices (caché del escaneo de DL) | 1,4-1,6 ms/cuadro estimado; sin probar en consola | Tenemos la misma caché (`vtxLayoutHash` en gx_dl.cpp) pero ya con XXH3 sobre filas (`dl_vat_row_mask`), más barato que sus 650 FNV. Ganancia menor; candidato si el perfil de gx_hle lo pide |
| Solapar cuadros (anillo que da la vuelta, CopyDisp como registro, sin rebobinar) | diseño 2-4 ms del hilo del juego en 3D; fases 1-2 de hoy, sin probar | Lo mismo que buscamos para 2P; esperar a que lo validen en consola |
| Arranques lentos: frame worker y GX worker pelean por el core 2 | hasta ~8 FPS en 2D | Nuestro frame_worker, gx_worker y presenter comparten la máscara 0x5. En run66 el gx_worker espera ~436 ms/s. Prueba A/B barata: separar frame_worker y gx_worker de núcleo |

## Descartado por ellos (no repetir)

Retoques pequeños del traductor (fusión compare-branch, sqrt intrínseco, puertas CR/call-guard):
por debajo del ruido. Reverb nativo: sin ganancia.

## Prueba montada (NRO 406148ed, 2026-11-09)

PGO ws-run67 + selector del puntero izquierdo (cruceta abajo) + reparto de núcleos en vivo con + y −
(`scripts/live_core_split.py`, aplicado por stage_switch.py): normal, frame worker al núcleo de
gx_hle, o GX worker allí. El log marca `[diag] core split N` y `[THREAD] live split`. Sin consola.

## Resultado run68 (406148ed, box 2P)

normal ~42-49 FPS; 1 (frame worker al núcleo 2) ~40, igual; 2 (GX worker al núcleo 2 con gx_hle)
18-27, mucho peor. El reparto de serie se queda. La pelea por núcleo de spm-nx no es nuestro freno.

## Repaso 2026-11-29 (spm-nx 0.5.1, desde 40c2c4c)

- `sealdefer` (9af488a, por defecto): el sellado del present (espera del copy-latch, AuroraGxSync,
  aurora_end_frame, precalentamiento del cuadro siguiente) queda pendiente y lo ejecuta el hilo del
  juego después, en un punto de disparo. Medido en consola: 3,7-5,2 ms por cuadro en sus escenas 3D
  pesadas. Es su versión del solape de cuadros. Nuestro equivalente sería `VI_HLE_PresentFrame` +
  la espera de DrawDone en gx_copy.cpp. Candidato fuerte si tras KartPadNX 0.5.0 el 2P deja de ser
  de GPU.
- `applymemo` (6b1a918/12ec5e7, por defecto): memoriza el paquete que GX__CallDisplayList vuelve a
  aplicar en cada acierto de la caché (desc/fmt y arrays) con contadores de generación. Nuestro
  perfil de gx_hle en box 2P pone GXSetVtxAttrFmt/ApplyAuroraVtxAttrFmt arriba: mismo sitio.
- `zfreeze` perezoso (c48eb48): la transformación del plano de referencia solo se hace donde se lee.
- El resto (traductor, sqrt nativo, hit index, bbox) es específico de SPM o por debajo del ruido.
Solo ideas: no hay permiso de Eladerino para copiar código.
