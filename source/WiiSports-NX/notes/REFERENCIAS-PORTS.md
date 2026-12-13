# Referencias de otros ports (2026-11-07)

Solo lectura. Clones superficiales en `D:\XboxGames\Switch\refs-ports\wii-gc-2026-11-07` (34 repos, sin submódulos). Las líneas citan esos clones en su commit de ese día; las rutas `nuestro:` citan `work/switch/ws/build/wiicompiled-fpscr/runtime/src`.

- **[V]** verificado en código o documento leído.
- **[I]** inferencia mía. No probado en consola.
- Las cifras son de cada autor. Ninguna medida por nosotros.

Excluido: todo lo de souldb. Melee-NX lo declara como fuente, así que dejé de leerlo tras ver README y DEPS, y borré su `aurora-switch-gx-cpu.patch` del clon sin abrirlo. Nada de Melee-NX se usa aquí.

## Hallazgos ordenados (crash primero, FPS después)

| # | Hallazgo | Repo y sitio | Licencia | Reutilizar |
|---|---|---|---|---|
| 1 | El estado de interrupciones no viaja con el hilo guest al cambiar de fibra | driftdroid `runtime/src/fiber_manager.cpp:514-537` | GPL-3.0 | Solo idea, pedir permiso. Son 2 líneas, se reescriben |
| 2 | Compilar Switch con la FP de referencia para descartar o confirmar la FP | KartPadNX `switch/patches/runtime/02-runtime-cpu.patch:2103-2127` | GPL-3.0 | Sí, permiso de Kawaii con crédito |
| 3 | Comprobadores que abortan al romperse el contrato de registros, y hash de pila | SwitchWakerHD `docs/switch-port.md:524,641-642` | MPL-2.0 | Idea. Código solo bajo MPL y con permiso |
| 4 | 2348: limitar lo que hay en vuelo en vez de sincronizar cada operación | lm-nx `LMNX-Deko3D/third_party/plume/plume_deko3d_commands.cpp:1251-1305`; SwitchWaker `switch/deko/aurora/dk_encode.cpp:25,1045` | MIT | Código sí con aviso MIT; se pide permiso por norma del proyecto |
| 5 | Las copias Mii son la construcción normal de caras; BP 0x66 explica las subidas pequeñas | wiiparty-recomp `docs/DECOMP_PROGRESS.md:853-854` | GPL-3.0 | Solo idea |
| 6 | Tanda de velocidad en Switch: 22,21 a 18,98 ms por cuadro | driftdroid commit `ef99dbe9` | GPL-3.0 | Solo idea |

## 1. Corrupción solo en ARM o Switch

**Resultado:** ningún repo documenta corrupción de memoria guest causada por fctiwz, FMA o GQR en ARM. Lo que hay coincide con nuestro código, salvo las diferencias de abajo.

Estado de nuestra capa **[V]**:

| Punto | Cómo está | Dónde |
|---|---|---|
| fctiwz NaN y saturación | NaN da 0x80000000, satura. Coincide con Dolphin JitArm64 y con `gabi::ftoi` de SwitchWakerHD | `02-runtime-cpu.patch:3101-3115`; SwitchWakerHD `tools/verify/README.md:169` |
| Contracción FMA | Apagada: `-ffp-contract=off` en código traducido | KartPadNX `switch/cmake/FullApp.cmake:87` |
| fres, frsqrte | Tablas de Dolphin, semántica de referencia | WiiCompiled `runtime/include/isa/ppc_isa_float.h:218-260`, licencia GPL-2.0-or-later |
| FPSCR[NI] y denormales | Va a FPCR.FZ, reaplicado al cambiar de fibra | `nuestro: fiber_manager.cpp:540` |
| GQR y psq | La vía rápida solo cambia comprobaciones de página; el tipo GQR se sigue probando | `02-runtime-cpu.patch:2296-2420` |
| Alineación | Sin nada relevante en ningún repo | Búsqueda en docs |
| `-ffast-math` en el runtime HLE | Igual en PC y Switch, no es diferencia | WiiCompiled `runtime/cmake/PublicProducts.cmake:29`; `FullApp.cmake:243` |

Diferencias reales entre PC y Switch **[V]**:

- `KARTPAD_PS_NAN_X86_PARITY` y `KARTPAD_SCALAR_FP_EXCEPTIONS` valen 0 en Switch y 1 en PC (`02-runtime-cpu.patch:2110-2140`). El comentario dice que `-D<name>=1` restaura el comportamiento anterior para bisecar.
- `PpcFmaddsStateInline` hace `std::fma(a, c, b)` sin redondear `c` a 25 bits (`02-runtime-cpu.patch:3122`). PC sí lo redondea, y el Espresso también según SwitchWakerHD `docs/switch-port.md:754`. Da valores algo distintos, y no parece causa de punteros rotos **[I]**.
- fctiwz deja `0xFFF8` en la palabra alta en Switch y 0 en PC (`02-runtime-cpu.patch:3116`, `ppc_isa_float.h:358`). Solo importa si el juego lee esa palabra.

**Acción:** una NRO con ambas macros a 1. Si el crash sigue igual, la FP queda descartada de una vez. Exige recompilar todos los shards, no retraducir **[I]**. Probar antes los puntos 1 y 3.

**El síntoma sí tiene precedente, aunque no en FP [V]:** registros guardados pisados en la pila. WiiCompiled lo sufrió en Mario Kart: "A stale r1 once let such a callback overwrite a live frame's save area" (`translator/.../CxxLinearCodeGenerator.RegisterResidency.cs:303-304`). Otro caso: `runtime/include/guest_interrupt_context.h:6-9`, un r29 residente leído mal vía postVRetrace.

- Comprobé un caso en nuestro código generado: `ctx->gpr[1] = r1` antes de `InvokeDirectCpu` (`shard_40f9beb8...cpp:498-501`).
- No comprobé todas las vías, en concreto las llamadas directas a nativos.

## 2. Hilo de sonido y AX

**Hallazgo principal [V]:** driftdroid vio que el indicador de interrupciones era global, no por hilo. Un hilo que sale sin pedirlo, como el de sonido despertado por un bloque de audio, volvía con lo que dejó el otro.

- Su efecto: `disabled` pegado, y audio, alarmas y retraces diferidos apagados en silencio.
- Arreglo: guardar el valor antes del cambio de fibra y restaurarlo después (`fiber_manager.cpp:524,537`).
- En lo nuestro: `OsHostThread::t_eeEnabled` es por hilo host, así que lo comparten todas las fibras (`nuestro: hle/os/os_interrupt.cpp`, `OS_HLE_InterruptsEnabled`). `fiber_manager.cpp` no lo guarda ni restaura. WiiCompiled al día y NSMB tampoco.

**Riesgo para nuestro crash [I]:** al revés del caso de driftdroid, un hilo que se durmió dentro de su sección con EE=0 puede volver con EE=1. Entonces `Audio_HLE_PollDeferred`, llamado durante trabajo GX (`hle/gx/gx_vertex.cpp`, `hle/vi.cpp:564`), entraría en plena sección crítica. Encaja con daños en datos de AX o nw4r, y depende del tiempo como el fallo que vemos. No está probado. Es el experimento más barato de esta lista.

Otros puntos:

- **Hilo de sonido aparte:** driftdroid tiene `sound_core.cpp`, apagado por defecto. Da unos 2 ms menos por cuadro, pero Retro Rewind online crashea con él (`docs/switch.md`). Dos lecciones: los mensajes enviados dentro de la interrupción se retienen hasta que vuelve (`sound_core.cpp:46-50`), y las esperas no deben rendirse, porque dejaban a dos hilos tocando lo mismo. Conviene tenerlo en cuenta en `wsports_snd_host 1`, que no debe tomarse como arreglo del crash.
- **AXFX:** Strikers tiene decomp de AX y AXFX (`smstrikers-port/src/Dolphin/ax/AXOut.c`, `axfx/`). Sirve para leer qué hace el juego, no como solución. Licencia sin archivo único en la raíz; su README ofrece su código propio bajo CC0.
- **Pila de interrupción:** KartPadNX usa la del hilo interrumpido bajo su SP, como en hardware (`03-runtime-os.patch:2695-2698`). No hay otro modelo documentado salvo Wii Party, que entrega la excepción real con `save_context` (`docs/DECOMP_PROGRESS.md:247-248`).
- **nw4r::snd:** nada más específico en ningún repo.

## 3. Copias EFB

**Copias Mii [V]:**

- Wii Party: la librería dibuja cada parte de la cara en el EFB y copia. Cada parte se decodifica en el mismo búfer pequeño (36x32, 38x32, 44x32) y escribe BP 0x66 antes de la siguiente (`docs/DECOMP_PROGRESS.md:853-854`). Esos tamaños son los de nuestro `HANDOFF-AK.md`.
- WiiCompiled-Switch registró en Mario Kart la copia de `RFLiSetupCopyTex`: formato 5, 128x128, clear 1, seguida de GXPixModeSync (`docs/HARDWARE_RESULTS_2026-10-06_GX_COPY_TEX_PIX_MODE_SYNC_FRONTIER.md:33-37`). Licencia GPL-3.0-only.
- Conclusión **[I]:** la secuencia es normal, y no prueba por sí sola un fallo del port. Falta saber si son muchas caras o la misma cara repetida. Con `gx_diag 1`, contar destinos distintos y BP 0x66 por ráfaga. Si el destino se repite con el mismo contenido, hay fallo nuestro o del HLE.

**Evitar snapshots completos [V]:**

- SwitchWaker termina cada pasada con una barrera y hace la copia con el motor de copia si el formato coincide, o con una conversión con shaders fijos (`switch/deko/aurora/dk_encode.cpp:18-19,606`). Para peek de profundidad copia solo la zona pedida (`:29-33`).
- Nuestro recorte de iconos ya sigue esa línea (`scripts/stage_switch.py:160-169`). RGB5A3 exige conversión, así que el motor de copia no aplica directamente **[I]**.
- lm-nx: conversión por GPU sin sincronizar la CPU, y lectura asíncrona uno o dos cuadros después (`docs/RENDERING.md:217-235`). Sus cortes de 1 s por lecturas de copia están en `:368-381`.
- NSMB quitó la espera al hilo GX en `GXSetCopyClear` porque solo encola BP (commit `443f3431`, `aurora-main/lib/dolphin/gx/GXFrameBuffer.cpp:381`). Útil en ráfagas de copias con el hilo GX. Aurora es MIT; el cambio está en un repo GPL-3.0.

**AsyncDisplay y XFB [V]:** driftdroid sigue dependiendo de que los callbacks VI hagan avanzar AsyncDisplay (`runtime/src/hle/gx/gx_vertex.cpp:289`, `hle/vi.cpp:450`). BrawlRecompiled llama al DrawDone callback guardado (`wiicompiled/runtime/src/hle/gx/gx_stubs.cpp:54-66`), igual que nuestro arreglo de run19. Sin licencia en la raíz: no copiar.

## 4. nvhost 2348-0006

**Ningún repo lo documenta**, salvo KartPadNX. La búsqueda web tampoco dio nada. No hay causa publicada.

Mecanismo verificado **[V]**:

- `rc=0xd5c` es módulo 348, descripción 6: `LibnxNvidiaError_Timeout` (libnx `nx/include/switch/result.h:155-159`).
- libnx reintenta `Busy` durmiendo 100 ms, pero `Timeout` lo devuelve (`nx/source/nvidia/gpu_channel.c:95-111`).
- El anillo tiene 0x800 entradas (`gpu_channel.h:6`, `gpu_channel.c:26`). Con AutoKick el umbral es 8, así que `entries=2041` es un kick automático de la cola local casi llena (`gpu_channel.c:69`, deko3d `source/dk_queue.cpp:177-178`).
- En KartPadNX, `submit()` no hace `dkQueueFlush`; solo `submit_readback()` lo hace (`switch/deko/device.cpp:303-311,330-342`). Las entradas se acumulan entre flushes.
- En tus logs hay fallos con `entries=2041/2048`, `words=6`, y también con solo 53-73 entradas al hacer kick. `error_info` devuelve error, sin datos de fallo de canal. Por eso una sola ráfaga grande no lo explica todo.
- La cola de KartPadNX usa 1 MiB, igual que SwitchWaker; lm-nx usa 16 MiB y umbral de 64 KiB (`plume_deko3d.cpp:867-868`).

Hipótesis **[I]:** el anillo del kernel se llena porque se envía más rápido de lo que la GPU consume, y el kick agota su espera. Encaja con que lo evite la protección síncrona, y con que un log más lento llegara más lejos. No está medido.

Técnica candidata **[V en su repo]**, lm-nx: anillo de 32 cercas. Antes de enviar cada segmento espera la cerca de esa posición, así nunca hay más de 32 en vuelo (`plume_deko3d_commands.cpp:1251-1305`). Sus notas:

- Esperar tras cada segmento daba unas 300 idas y vueltas CPU/GPU por cuadro.
- Un límite de 4 costaba unos 22 ms de espera por cuadro.
- De 4 a 32 subió de 15,7 a 17,7 FPS (`docs/deko3d-devlog.md:70`).

SwitchWaker envía cada 256 draws (`dk_encode.cpp:25,1045`).

**Acción [I]:** cambiar el modo síncrono por: flush cada N operaciones y esperar la cerca de hace M lotes. Probar N=64 y M=8 como opciones de `perf.cfg`, contando `num_entries` máximo. Si aguanta sin caídas, los menús dejan de ir a 10-13 FPS. El reintento de 5 ms ya está en `scripts/stage_switch.py:176`; registra cuántos reintentos hay, porque esa cifra mide la presión sobre el anillo.

`nvChannelSetTimeout` y `nvioctlChannel_SetSubmitTimeout` existen en libnx, pero ningún repo los usa. No sé si afectan a este timeout.

## 5. Rendimiento medido en Switch

| Técnica | Repo | Cifra del autor | Aplica a nosotros |
|---|---|---|---|
| Tanda: 80 nativos pequeños llamados directo, primitivas inmediatas en bloque, textura sin revalidar si no cambió, caché de display lists con pista de sucesor, PSMTX y memcpy nativos | driftdroid `ef99dbe9` | 22,21 a 18,98 ms, 12 karts a 1020 MHz | Sí, pero sus direcciones son de Mario Kart |
| Núcleo propio para el hilo principal | SwitchWakerHD `docs/switch-port.md:662` | Por rondas, sin cifra aislada | Probar con el hilo GX |
| GQR estáticos: escanear `mtspr` al traducir | SwitchWakerHD `docs/switch-port.md:755` | 2.082 de 2.106 accesos sin comprobación | Sí, es general |
| Saltar la comparación de CR o FPCC que nadie lee | SwitchWakerHD `docs/switch-port.md:580` | Parte de su ronda 7 | KartPadNX ya lo hace |
| 32 segmentos en vuelo | lm-nx | +13 % | Sí, ver punto 4 |
| Caché SQLite real de Dawn | mkwii-switch-builder `README-Switch-Port.md` | Quitó la silueta negra al arrancar | Solo si usamos Dawn con caché en disco |
| Quitar `dkQueueWaitIdle` cada 300 cuadros | driftdroid `ce83b2cf` | Tirón cada ~5 s | Comprobar que no lo tenemos |

mgrr-nx apunta el coste de `msr fpcr` en A57 como hipótesis, con 73.525 cambios en su código (`x360_work/OPTIMIZATIONS.md:10`). Su prueba `g2nf` dio medianas de 1,00 (`NOTES.md:134`), así que no lo perseguiría.

Las notas previas de banjo-nx, lm-nx y SwitchWaker siguen en `optimizacion-referencias-ports-2026-11.md` y no las repito.

## Repos

| Repo | Qué es | Licencia | Código |
|---|---|---|---|
| KawaiiBunga/KartPadNX | Nuestra base | GPL-3.0 | Sí, permiso y crédito |
| dorPXP/driftdroid | MKW Android y Switch, Aurora + Dawn deko3d | GPL-3.0 | Idea |
| WitherBlitz/NSMB-Wii-Multiplayer-Recompilation | NSMBW en Android, ARM | GPL-3.0 | Idea |
| patchzyy/Wiicompiled, aurora-wiicompiled | Base; 187 commits sobre nuestro pin, incluye aarch64 | GPL-3.0; MIT | Base ya usada |
| yashin-sh/WiiCompiled-Switch | MKW Switch, bring-up con 395 documentos | GPL-3.0-only | Idea |
| Tobias103435/mkwii-switch-builder | Empaquetador sobre DriftDroid | GPL-3.0 | Idea |
| LockingFR/mkw-switch-recomp | Solo docs de investigación | Sin licencia | Nada |
| JBuildr/MKW-Quest3 | MKW en ARM, Quest 3 | GPL-3.0 | Idea, sin nada útil a estas preguntas |
| StevensND/lm-nx | Luigi's Mansion, recomp en Switch, deko3d | MIT en LICENSE; GitHub dice NOASSERTION | Sí con aviso; plume lleva su propia nota |
| centollOS/SwitchWaker | Wind Waker decomp, Aurora, deko3d | MIT | Sí con aviso |
| centollOS/SwitchWakerHD | WWHD recomp PPC a ARM, deko3d | MPL-2.0 | Por archivo bajo MPL |
| new-coke/strikers | Strikers decomp, Aurora + NVK | Propio CC0, mezcla | Revisar por archivo |
| arelkair/wiiparty-recomp | Wii Party, motor propio, Direct3D | GPL-3.0 | Idea |
| josiahg2502-glitch/BrawlRecompiled | Brawl en PC | Sin licencia | Nada |
| malinkin-s/mgrr-nx, Thorhax/usf4-nx, VibePorter/Lazarus, fungalspores/prototype-switch | Xbox 360 en Switch | GPL-3.0 | Idea, apenas usados |
| devkitPro/deko3d, switchbrew/libnx | Referencia | Zlib, ISC | Dependencias |
| dolphin-emu/dolphin | `JitArm64_FloatingPoint.cpp`, solo lectura por API | GPL-2.0-or-later | Idea |

Solo búsqueda por palabras, sin lectura detenida: wii-recomp, DolRecomp, muscle-march-recomp, dragoon, WiindowsPlay, CaptainToadRecomp, mkwii-ps5, NWiiRecomp, conker-lr-recomp, SlipstreamCE, Wario-Land-Shake-It, guia-port-switch.

**No encontrado:** otro Wii o GC recompilado en Switch aparte de la familia Mario Kart, Luigi's Mansion y Wind Waker. Wii Sports Resort ya estaba en `external/` y es solo PC. Ningún repo fue inaccesible.
