# Transcano 🌋

Aplicación de escritorio y herramienta de línea de comandos para **transcribir
el audio de un vídeo en español y quemar los subtítulos en la imagen**. Todo el
procesamiento se realiza localmente con **faster-whisper** y **MoviePy**, sin
subir los vídeos a ningún servicio.

Incluye una interfaz gráfica con **Tkinter** y un flujo de GitHub Actions que
genera un `Transcano.exe` para Windows sin necesidad de compilarlo en un equipo
Windows.

## Uso desde Windows (ejecutable)

El ejecutable se publica como artifact en cada ejecución del workflow y, al
crear una etiqueta `v*`, también en **Releases**. En un repositorio privado,
el propietario descarga el archivo y lo comparte con quien quiera.

1. Descarga `Transcano-windows-x64.zip` y descomprímelo.
2. Ejecuta `Transcano.exe`. No hace falta instalar Python, FFmpeg ni permisos de
   administrador.
3. Pulsa **Examinar…**, elige un vídeo y ajusta el adelanto si lo necesitas.
4. Pulsa **Generar vídeo subtitulado**.
5. Al terminar, el resultado estará en la misma carpeta del vídeo original como
   `<nombre>_subtitulado.mp4`. Si ya existe, se usará `_subtitulado_2.mp4`,
   `_subtitulado_3.mp4`, etc. Nunca se sobrescribe un archivo.

La primera vez que se procesa un vídeo se descarga el modelo `medium`
(aproximadamente **1,5 GB**) en `%LOCALAPPDATA%\Transcano\models` y se reutiliza
en las siguientes ejecuciones. Después se puede procesar sin conexión.

> **Nota:** el ejecutable no está firmado comercialmente. Windows SmartScreen
> puede mostrar un aviso; hay que entrar en «Más información» y pulsar
> «Ejecutar de todas formas».

## Interfaz gráfica

La ventana permite:

- Seleccionar el vídeo de entrada (`.mp4`, `.mkv`, `.mov`, `.avi`, `.webm`,
  `.m4v`).
- Ver dónde se guardará el resultado antes de empezar.
- Ajustar el adelanto de los subtítulos entre `-10` y `10` segundos (por
  defecto `0,15` segundos; `0` lo desactiva).
- Seguir la carga del modelo, la transcripción y el quemado con barra de
  progreso y registro de actividad.
- Cancelar un proceso en curso. Si se cancela o falla, no queda un vídeo
  incompleto con el nombre final. Si la primera descarga del modelo se resiste
  a cancelarse, un segundo clic en la X permite cerrar la aplicación.
- Abrir la carpeta del resultado al terminar.

La interfaz y el procesamiento se comunican mediante callbacks y una cola de
eventos: el trabajo pesado se ejecuta en un hilo secundario y Tkinter solo se
actualiza desde el hilo principal.

### Ejecutarla desde el código

```bash
uv sync --group dev
uv run python transcano_gui.py
```

En Linux también funciona si Tkinter está instalado en el sistema. En Windows
se incluye con Python. La interfaz usa el FFmpeg portátil que instala
`imageio-ffmpeg` y la fuente incluida en `transcano/assets`, así que no depende
de rutas de fuentes del sistema.

## Uso por línea de comandos

La CLI se conserva y comparte exactamente el mismo motor que la interfaz:

```bash
uv sync
uv run python main.py /ruta/al/video.mp4
```

Ajustar el adelanto de los subtítulos:

```bash
uv run python main.py video.mp4 --offset 0.25   # más adelantados
uv run python main.py video.mp4 --offset 0       # sin corrección
uv run python main.py video.mp4 --offset -0.15   # retrasarlos
```

El modelo se guarda en la caché de usuario de Transcano
(`~/.cache/Transcano/models` en Linux, `%LOCALAPPDATA%\Transcano\models` en
Windows). La primera ejecución descarga el modelo `medium`.

## Qué hace

1. **Transcribe** el audio con faster-whisper usando el modelo `medium`, CPU,
   `int8`, detección de voz (VAD) y español como idioma.
2. **Renderiza** cada subtítulo como imagen con Pillow: texto blanco con borde
   negro, ajuste automático de línea al 85 % del ancho y reducción de fuente si
   el bloque supera el 60 % de la altura.
3. **Compone** las imágenes sobre el vídeo con MoviePy y exporta H.264 + AAC
   en `yuv420p` para que el MP4 sea compatible con reproductores de Windows y
   móviles. Si el vídeo original tiene dimensiones impares, se recorta como
   máximo un píxel por el borde derecho e inferior. La exportación se hace en
   un archivo temporal y se renombra al finalizar.

## Estructura

```text
main.py                      # Entrada de la CLI
transcano_gui.py             # Entrada de la interfaz y autocomprobación
transcano/
├── gui.py                   # Ventana Tkinter
├── pipeline.py              # Orquestación, validación y resultado
├── transcribe.py            # Vídeo → segmentos (faster-whisper)
├── burn.py                  # Segmentos → subtítulos quemados (MoviePy)
├── events.py                # Progreso, callbacks y cancelación
├── resources.py             # Fuente, FFmpeg y rutas de datos portables
├── selfcheck.py             # Comprobación de recursos empaquetados
└── assets/                  # Fuente, iconos y licencias
tests/                       # Pruebas unitarias y de integración
Transcano.spec               # Configuración de PyInstaller (un solo .exe)
packaging/LEEME-Windows.txt  # Instrucciones incluidas en el ZIP de Windows
.github/workflows/build-windows.yml
```

## Pruebas

```bash
uv sync --group dev
uv run pytest
```

Las pruebas no descargan Whisper: la transcripción se simula. Sí se genera un
vídeo pequeño con FFmpeg y se ejecuta el quemado real de subtítulos, además de
comprobar cancelación, errores, progreso, rutas y la CLI.

Para comprobar los recursos portables (fuente, FFmpeg e imports nativos):

```bash
uv run python transcano_gui.py --self-test
```

## Compilar el ejecutable

PyInstaller no permite compilar de forma cruzada un `.exe` de Windows desde
Linux. Por eso la compilación se hace en `windows-latest` con el workflow
incluido.

Cada ejecución del workflow:

1. Instala Python 3.11 y las dependencias bloqueadas en `uv.lock`.
2. Ejecuta `pytest`.
3. Construye `dist/Transcano` con `Transcano.spec`.
4. Ejecuta `Transcano.exe --self-test` y una prueba de arranque de la ventana.
5. Sube el artifact `Transcano-windows-x64` con el `.exe`, el ZIP para
   distribuir y `SHA256SUMS.txt`.
6. Si el commit tiene una etiqueta `v*`, publica esos archivos en Releases.

El ejecutable incluye Python, Faster-Whisper, CTranslate2, FFmpeg, MoviePy, la
fuente y el resto de dependencias. **No incluye el modelo Whisper**, que se
descarga aparte, para no aumentar el tamaño del instalador en varios GB.

### Subir el proyecto a un repositorio privado

El directorio actual no es todavía un repositorio Git. Desde la raíz del
proyecto, con GitHub CLI (`gh`) autenticado:

```bash
git init -b main
git add .
git commit -m "Aplicación de escritorio Transcano para Windows"
gh repo create transcano --private --source=. --remote=origin --push
```

El `.gitignore` excluye `.venv`, compilaciones y la carpeta `videos/` con los
vídeos de prueba grandes.

### Lanzar la compilación

- **Prueba manual:** en GitHub, entra en **Actions → Build Windows executable →
  Run workflow**. Al terminar, descarga `Transcano-windows-x64` desde la
  ejecución.
- **Versión permanente:** publica una etiqueta:

  ```bash
  git tag v0.2.0
  git push origin v0.2.0
  ```

  El workflow construirá el ejecutable y creará la release `v0.2.0`. En un
  repositorio privado, solo tú y las personas con acceso al repositorio podréis
  verla; para compartirla, descarga el ZIP y envíalo por el medio que prefieras.

El workflow usa el `GITHUB_TOKEN` automático con permiso `contents: write`; no
hay que configurar secretos adicionales. Los artifacts caducan a los 90 días,
mientras que las releases con etiqueta permanecen.

## Notas para desarrollo

- La aplicación usa únicamente Tkinter/`ttk` y no requiere dependencias gráficas
  adicionales.
- Al procesar, las importaciones pesadas de MoviePy y Faster-Whisper se hacen de
  forma diferida para que la ventana abra antes.
- Los errores inesperados de la interfaz se guardan en
  `%LOCALAPPDATA%\Transcano\ultimo-error.log` (o la carpeta de caché
  equivalente).
- Las licencias de los componentes redistribuidos están resumidas en
  [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
