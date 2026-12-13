# Wii Sports Resort en Switch: plan

Objetivo de Alex, en este orden: tenis de mesa a 2 jugadores, duelo de espadas a 2 jugadores y, si se puede, baloncesto. El movimiento tiene que ir bien: sin MotionPlus no se puede jugar a esos deportes.

Este proyecto copia el camino del port de Wii Sports (`D:\XboxGames\Switch\WiiSports-NX`), que ya funciona en consola, y no modifica nada de esa carpeta. Las herramientas de Wii Sports-NX se usan en modo de solo lectura. El toolkit de KartPadNX tiene una copia propia en `tools/kartpad-toolkit`.

## 1. Disco

- Se usa el pack USA «Wii Sports + Wii Sports Resort» (`SP2E01`), el mismo disco que Wii Sports-NX. Resort está en `US/sys/resort/WiiSports2P.dol` (7,3 MB, sha256 `74df8d65…ae7a`).
- El menú del pack entra en `/US/sys/resort` antes de arrancar el juego, así que esa carpeta hace de raíz del disco. Pasa lo mismo con Wii Sports y `US/sys/sports`.
- ResortCompiled (el port de PC) está hecho para el PAL `RZTP01`. `scripts/prepare_disc.py` acepta los dos discos y elige solo según lo que encuentra. Si Alex consigue el PAL, se vuelve a ejecutar con ese disco y las direcciones de ResortCompiled sirven directamente.
- Los dos ejecutables son casi iguales: 34.166 funciones en el pack y 34.213 en el PAL. `scripts/pal_to_pack.py` empareja 33.107 funciones por el orden y el tamaño. Lo comprobé por un camino independiente (Mario Kart → pack frente a Mario Kart → PAL → pack): **534 direcciones coinciden y ninguna se contradice**.

## 2. Qué se reutiliza y qué cambia

### Se reutiliza tal cual

| Pieza | De dónde |
|---|---|
| Capa de Switch de KartPadNX: deko3d, memoria plana, audio, hilos | toolkit, sin cambios |
| Lector de RVZ, análisis con dtk, emparejado con Mario Kart, re-clavado | `scripts/rvz.py`, `analyze.py`, `xmatch.py`, `rekey.py` |
| Arreglos de GX sin direcciones: texobj copiados, NBT, listas de dibujo, copias EFB conservadas, alias de memoria | `post_rekey.py` |
| Arreglos de hilos: código del juego solo en su hilo (`WsportsOnGuestThread`), EE por hilo | `post_rekey.py` |
| Reintento de envíos a la GPU (2348-0006), guarda en cargas, protección al liberar bloques | `stage_switch.py`, `wsports_gpu_guard.cpp` |
| Miis de la Switch, Joy-Con en vertical, selector de agarre | `wsports_miis.cpp`, `wsports_wiimote.cpp` |
| Parches de ResortCompiled 0001, 0003, 0006, 0007, 0012, 0021, y además **0004** (ver abajo) | ResortCompiled |

### Re-clavado a direcciones de Resort

Lo automático: `rekey.py` pasa 673 de 785 direcciones de Mario Kart (Wii Sports: 647 de 768) y desactiva 60 enganches que no tienen pareja (Wii Sports: 69). Hay 3 que ResortCompiled clavó a mano y que van en `projects/wsr/names.txt`.

Lo que Wii Sports-NX tenía fijo, ya pasado a Resort con `scripts/port_from_ws.py`:

| Qué | Wii Sports | Resort (pack) | Cómo se sacó |
|---|---|---|---|
| r13 | 804FF500 | 806FA6C0 | `__init_registers` |
| GXDrawDone / FinishInterrupt / CopyTex | 800FDB00 / 800FDE60 / 800FEEF0 | 8003B0F0 / 8003B470 / 8003C500 | original de Mario Kart en los dos mapas |
| GX breakpoints, InitFogAdjTable | 800FC040… | 80039630, 800396D0, 800395E0, 8003EE90 | igual, y coincide con ResortCompiled |
| DVDReadPrio | 80159530 | 8009AA80 | igual |
| OSLoadContext, cuerpo de IOS_Open | 8010FD20, 801043F4 | 8004D350, 80041244 | igual |
| `__ieee754_sqrt`, `sqrt` | 800D1D7C, 800D1FC8 | 80016EE8, 80017134 | por nombre |
| KPADReadEx | 800DB150 | 800CBEA0 | mismo código instrucción por instrucción |
| WPADIsDpdEnabled, OSReadROM, barra de sensores | — | 80023040, 80053EB0, 80022FE0 | PAL de ResortCompiled → pack |
| Callback de draw-done | 804F9184 | 806F658C | `stw -16692(r13)` |
| Callbacks aux de AX (A/B/C) | 804F94A8/A4/A0 | 806F68B8/B4/B0 | `stw` en `AXRegisterAux*Callback` |
| `__ArenaLo` | 80511118 | 807ECBF8 | OSInit: `lis 0x807F / addi -13320` |
| RFLiIsWorking | 801AC4D0 | 800FF930 (offset 0x1B20) | función anterior a RFLiSetWorking |
| Película de MotionPlus (parche 0004) | — | 8005AD30 (SCFindBoolItem 0x24), 8004F800 | PAL → pack, comprobado leyendo el código |

Resort pregunta en el arranque si ya se vio la película de MotionPlus. Si no, intenta lanzar `sys/mpls_movie/player.dol`, y eso se quedaría colgado en negro. El parche 0004 responde «ya vista».

### Nuevo para Resort

1. **MotionPlus** (apartado 3).
2. **Lanzador** (apartado 4).
3. **Carpeta propia en la SD**: `/switch/wiisportsresort/` y `wiisportsresort.nro`, para no pisar Wii Sports ni KartPadNX.

## 3. MotionPlus con el giroscopio de los Joy-Con

### Cómo lo hace ResortCompiled en PC (`docs/DualSense-motion.md`, `resort_wiimote_kbm.cpp`)

- No reimplementa la detección de gestos. Entrega muestras de mando al nivel de KPAD y deja que el código traducido del propio juego calcule velocidades, ángulos y dirección. Así espadas y tenis de mesa se comportan como en la Wii.
- Funciones que engancha (PAL → pack): `KPADReadEx` (800CB890 → 800CBEA0), `KPADGetUnifiedWpadStatus` (800CD620 → 800CDC40), `WPADGetMplsStatus` (800242E0 → 80024390), `WPADControlMpls` (800254C0 → 80025570) y `WPADGetMplsCalibration` (80025830 → 800258E0).
  - `WPADGetMplsCalibration` da una calibración fija, la que en la Wii llegaría por Bluetooth.
  - `WPADControlMpls` debe completar su callback. Sin eso, el SDK se queda calibrando y el giro se va a cero en unos 225 ms.
- Codificación: valores de 14 bits centrados en 8192, con marcas de velocidad lenta y rápida. La calibración son 4352 cuentas a 270 y 1200 °/s, los mismos números que usa Dolphin.
- Llama al resolvedor de MotionPlus traducido del juego (PAL 800CFCB0 → pack 800D02B0) por cada muestra. El puntero a su zona de trabajo está en `r13-15184` en el PAL. **En el pack hay que volver a sacar ese desplazamiento** leyendo el código; no se puede copiar sin más.
- Agrupa las muestras en intervalos de 5 ms y da como mucho 16 por lectura. Usa las marcas de tiempo del sensor, no el reloj del cuadro.
- Calcula el sesgo del giroscopio solo cuando el mando está quieto (giro bajo y estable, cerca de 1 g). No aprende el sesgo durante un golpe. R3 recentra.

### Cómo lo hacen los Dolphin de Switch (`resort-motion-referencias.md` en la carpeta compartida)

Los dos ports son dolphin-nx de NaGa y Porpoise (nezumiiruka). Ninguno tiene lógica propia de MotionPlus: usan el núcleo de Dolphin sin cambios. Lo que sí sirve de ellos:

- **Ejes.** Joy-Con en vertical: acelerómetro = (x, y, −z) y giroscopio = (−x, −y, z). En horizontal: acelerómetro = (y, −x, −z) y giroscopio = (−y, x, z). El Joy-Con izquierdo suelto va girado media vuelta respecto al derecho, que es la trampa que ya vimos en Wii Sports.
- **Sensores.** Abren los sensores por estilo de mando y los vuelven a abrir cuando se acopla, se separa o se reconecta un Joy-Con.
- **Par de Joy-Con.** El derecho hace de Wii Remote y el izquierdo da el Nunchuk.
- **Puntero con giroscopio.** NaGa usa un giro total de 70° y un 1 % de acelerómetro. Recentrar con L3 o R3.
- **Su punto débil:** solo leen la última muestra en cada consulta. Nosotros leemos todas las muestras nuevas (`hidGetSixAxisSensorStates` con `sampling_number`) con su marca de tiempo, igual que hace ResortCompiled con SDL en PC. Para espadas y tenis de mesa cuenta cada muestra de un golpe rápido.

### Diseño en Switch

1. **Un Joy-Con por jugador como Wii Remote con MotionPlus.** Tenis de mesa, espadas y baloncesto no usan Nunchuk. Para 2 jugadores bastan dos Joy-Con, uno por persona, sin abrir el applet de la Switch. Si un jugador usa el izquierdo, se gira media vuelta.
2. **Lectura de sensores en el hilo de entrada,** el mismo temporizador que ya usa `wsports_wiimote.cpp`. Se guardan todas las muestras desde la última lectura, se agrupan en intervalos de 5 ms y se pasan como mucho 16 al juego.
3. **Al juego le llega lo mismo que en ResortCompiled:** KPAD con MotionPlus, la calibración fija y el callback completado. El cálculo sigue siendo el del juego.
4. **Sesgo del giroscopio:** se aprende cuando el mando está quieto, nunca durante un golpe. Un botón recentra (R3 o el stick, como en ResortCompiled y en Dolphin).
5. **Puntero:** con el giroscopio, igual que en Wii Sports-NX. El táctil queda de respaldo en modo portátil.
6. **Probar antes en PC:** las pruebas de `scripts/test_motion.py` de ResortCompiled (signos, codificación, rechazo del sesgo, llamada al SDK traducido) se adaptan al pack, sin consola. Después, una NRO con un registro de movimiento en la SD para que Alex juegue y luego se lean los datos.

Riesgo conocido: el lector KPAD de Wii Sports-NX ya escribe estados de 0xF0 bytes, el mismo tamaño que el KPAD de Resort. Faltan los campos de MotionPlus; esa parte se trae de `resort_wiimote_kbm.cpp`.

### El KPAD del pack no es el del PAL (2026-11-08)

Leído en el DOL del pack con `scripts/ppcdis.py` (capstone). El SDK de mando del pack es más nuevo que el del PAL, así que no basta con pasar direcciones:

| Dato | PAL (ResortCompiled) | Pack | Dónde se ve |
|---|---|---|---|
| Estado KPAD por mando | 0x8076A718, 0x668 bytes | **0x80770240, 0x688 bytes** | `mulli 0x688` en KPADReadEx 800CBEA0 |
| Modo MotionPlus pedido | +0x659 | **+0x679** | KPADEnableMpls 800CCF40 / KPADDisableMpls 800CCF10 |
| Puntero a la zona del resolvedor | r13−15184 | **r13−15160** (−0x3B38) | resolvedor 800D02B0, reserva en 800CDEE0 |
| Zona del resolvedor por mando | 0xDB0; anillo en +0xDA0/+0xDA4, cuenta +0xDA8 | igual | 800CF620, 800D0280 |
| `KPADUnifiedWpadStatus` | 0x40 bytes, formato en +0x3E | **0x42 bytes, formato en +0x40** | `mulli 0x42` en 800CDC40; el juego mira +0x40 en 80278760 |
| Campos MotionPlus crudos | estado +0x36, pitch +0x38, yaw +0x3A, roll +0x3C | igual (lento: roll 2, pitch 4, yaw 8) | 800CF350, 800CF440, 800CF530 |
| `KPADStatus` | 0xF0, MotionPlus en +0xB0..+0xEC | igual | `mulli 0xf0`; el juego lee +0xBC.. en 80278670 |
| Calibración | rápida/lenta: 3 × (cero, escala) + °/s | igual | 800D00E0 la pide con `WPADGetMplsCalibration` |
| Resolvedor | (chan, salida, 2, 1, status, f1 = dt) | igual | llamada real en 800CC5DC |
| Recentrar | 800CE180 | 800CE780 | |

El juego reserva la zona del resolvedor él mismo (80278A54 → 800CD0C0), así que existe antes de cada deporte. El resolvedor llama a `WPADProbe` y a `WPADGetMplsStatus`: si el tipo no es 5–7 (MotionPlus), no hace nada.

### Lo que hace la NRO (implementado en `platform/switch/wsports_wiimote.cpp`)

- Cada muestra nueva del Joy-Con, de la más vieja a la más nueva y con su propio `delta_time`, pasa a ejes de MotionPlus (−x, −y, z) × 2π. Así lo hacen los dos Dolphin de Switch con el Joy-Con en vertical.
- Se resta el sesgo aprendido en reposo, con los umbrales de ResortCompiled.
- Se codifica en cuentas de 14 bits y se le pasa al resolvedor traducido del juego. El resultado (velocidad, ángulo y ejes) va a `KPADStatus +0xB0`.
- Si en un cuadro no llega ninguna muestra, se repite la última postura con velocidad 0.
- `WPADProbe` da tipo 5 (6 con Nunchuk) en cuanto el juego pide MotionPlus. `WPADGetMplsStatus` devuelve el modo pedido. `WPADControlMpls` completa su callback al momento. `WPADGetMplsCalibration` da la calibración fija. `WPADGetInfoAsync` dice extensión conectada.
- Pulsar el stick recentra: el puntero y, si hay MotionPlus, la función de recentrado del propio juego.
- `controls.cfg` admite `gyro_sign_pitch`, `gyro_sign_roll` y `gyro_sign_yaw` (1 o −1), por si en consola sale un eje al revés. `mpls_log 1` escribe una línea por segundo en el log.

## 4. Lanzador: Wii Sports o Wii Sports Resort

Lo que pidió Alex: abrir una sola app y elegir el juego en un menú.

- Una NRO pequeña, «Wii Sports Pack», con dos opciones. Al elegir, llama a `envSetNextLoad()` con `wiisports.nro` o `wiisportsresort.nro` y se cierra. hbloader abre directamente el juego elegido, sin volver al hbmenu.
- Cada juego sigue siendo su propia NRO con su carpeta. Juntar los dos en una sola NRO sería mucho más difícil: los dos juegos usan los mismos nombres internos y el doble de memoria.
- La NRO de Wii Sports que ya funciona no se toca. El lanzador solo necesita saber dónde está.
- Pendiente de comprobar en consola: que las dos NRO de KartPadNX arrancan bien cuando las abre otra NRO (mismo modo de lanzamiento y misma memoria).

## 5. Orden de trabajo

1. ✅ Carpeta, scripts, disco extraído, análisis, re-clavado y adaptación del runtime.
2. NRO que arranque hasta el menú principal. Compilada, sin probar en consola: ver `ESTADO.md`.
3. MotionPlus en Switch, primero con las pruebas de PC.
4. Tenis de mesa a 2 jugadores, luego espadas a 2 jugadores, luego baloncesto.
5. Lanzador.

## 6. Riesgos

- El error de GPU 2348-0006 de Wii Sports probablemente salga también aquí: es la misma capa. Lo que se aprenda en un port vale para el otro.
- Resort es mayor: 34.000 funciones frente a 15.000 en Wii Sports. Hay que vigilar la memoria y el tiempo de compilación.
- 60 enganches de Mario Kart quedan desactivados, como pasó en Wii Sports. Si algo falla, primero se mira `work/reports/rekey.md`.
- Las 4 funciones del PAL que no tienen pareja (como KPADReadEx) se buscan a mano comparando el código.
