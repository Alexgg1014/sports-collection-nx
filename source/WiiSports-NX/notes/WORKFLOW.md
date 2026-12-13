# Flujo de trabajo: menos pruebas manuales, más avance

Problema: cada prueba cuesta a Alex abrir el juego, jugar, cerrar y abrir FTP, y a menudo el log no decía lo necesario. Lo que falla casi todo es solo de Switch, así que PC no lo reproduce.

## Qué hay disponible

| Herramienta | Estado | Sirve para |
|---|---|---|
| `nxlink` | Instalado en devkitPro | Enviar la NRO por red y ver el log en vivo en el PC |
| `wsports_script.txt` | Ya existe en la NRO | Jugar sin mandos con entrada grabada |
| `perf.cfg` y `controls.cfg` | Ya existen | Cambiar opciones sin compilar |
| Capturador y vigía `[diag]` | Hecho, sin probar | Pila del juego en cada crash o congelada |
| Compilación incremental | 3-5 min | Cambios en runtime; retraducir son unos 40 min |
| Nextendo/Ryujinx | No corre el juego | `svcCreateSharedMemory` (0x50) sin implementar |
| Versión PC del runtime de Switch | No es pública | `pc-harvest` no está en el repo de KartPadNX |

## Plan por orden de valor

### 1. Piloto automático en consola

La NRO juega sola: entra al boxeo y lanza golpes con movimiento reproducido. Alex solo abre el juego una vez, y luego abre el FTP.

- Guion por eventos, no por segundos: esperar a cada pantalla en vez de contar tiempo, porque en consola las cargas varían.
- Mismo guion para boxeo, tenis y boliche, con 1 a 4 jugadores.
- Al final escribe un resumen por escena: FPS, peor cuadro, envíos a GPU, copias por cuadro.

### 2. Grabar y reproducir el movimiento real

Hoy PC y consola reciben movimiento distinto.

- Grabar una sola vez 30 segundos de golpes reales a un archivo en la SD.
- Reproducirlo en consola con el piloto automático, y en PC en mi máquina.
- Si PC crashea con esos datos, tengo depurador y puntos de vigilancia de memoria sin necesitar a Alex.

### 3. Sin FTP manual

- `nxlink -s` manda la NRO y deja el log en vivo en el PC. Solo requiere dejar hbmenu con el cargador de red abierto.
- O un servidor FTP en segundo plano (`sys-ftpd`), que convive con el juego. Es un módulo de sistema: **lo decide Alex**, porque toca su CFW.

### 4. Reinicio tras un crash

El capturador ya escribe el log. Falta que después reinicie el juego solo, sin pantalla de error. Con eso una noche de pruebas puede recorrer una lista de opciones sin nadie delante.

Sin confirmar: que `appletRestartProgram` funcione desde el capturador y en este modo de lanzamiento.

### 5. Una matriz de opciones por NRO

Una NRO con todo como opción de `perf.cfg`, y un script en el PC que prueba combinaciones y compara resultados. Regla: nada de una build por valor.

## Reglas para no volver a atorarnos

1. Antes de la siguiente prueba, preguntar qué información falta y hacer que el log la dé.
2. Ninguna hipótesis se llama causa sin medición.
3. Si dos pruebas seguidas no aclaran nada, se para y se mejora el diagnóstico.
4. Antes de usar a Alex, comprobar si el piloto automático puede hacerlo.
5. Cada arreglo queda detrás de una opción para poder apagarlo sin compilar.

## Después de la herramienta

Orden de `OPTIMIZACION.md`: cerrar el crash, medir tenis limpio, entender las copias de Mii, limitar el trabajo en vuelo de la GPU (idea de lm-nx y SwitchWaker, ver `REFERENCIAS-PORTS.md`), recuperar el hilo gráfico.
