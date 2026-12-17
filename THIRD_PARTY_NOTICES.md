# Avisos de componentes de terceros

Transcano distribuye un ejecutable que incluye software de terceros. Este
documento resume sus licencias; las licencias completas de los paquetes
instalados se conservan en sus propios archivos y en los metadatos incluidos en
el ejecutable.

| Componente | Uso | Licencia | Proyecto |
| --- | --- | --- | --- |
| faster-whisper | Transcripción local | MIT | <https://github.com/SYSTRAN/faster-whisper> |
| CTranslate2 | Motor de inferencia | MIT | <https://github.com/OpenNMT/CTranslate2> |
| PyAV (`av`) | Decodificación de audio y vídeo | BSD-3-Clause | <https://github.com/PyAV-Org/PyAV> |
| MoviePy | Composición y exportación de vídeo | MIT | <https://github.com/Zulko/moviepy> |
| Proglog | Progreso de MoviePy | MIT | <https://github.com/Zulko/proglog> |
| Pillow | Renderizado de subtítulos e iconos | MIT-CMU | <https://github.com/python-pillow/Pillow> |
| NumPy | Procesamiento de imágenes | BSD-3-Clause | <https://github.com/numpy/numpy> |
| imageio | Soporte de vídeo para MoviePy | BSD-2-Clause | <https://github.com/imageio/imageio> |
| imageio-ffmpeg | Integración con FFmpeg | BSD-2-Clause | <https://github.com/imageio/imageio-ffmpeg> |
| huggingface_hub | Descarga del modelo | Apache-2.0 | <https://github.com/huggingface/huggingface_hub> |
| tokenizers | Tokenización del texto | Apache-2.0 | <https://github.com/huggingface/tokenizers> |
| ONNX Runtime | Inferencia del detector de voz | MIT | <https://github.com/microsoft/onnxruntime> |
| FFmpeg | Codificación y decodificación de vídeo | GPL-3.0-or-later | <https://ffmpeg.org/> |
| Noto Sans Bold | Fuente de los subtítulos | Apache-2.0 | <https://github.com/notofonts/noto-fonts> |

## FFmpeg

El ejecutable incluye un binario estático de FFmpeg proporcionado por el
proyecto `imageio-ffmpeg`. Ese binario está licenciado bajo la GNU General
Public License, versión 3 o posterior. Su código fuente y la información sobre
las compilaciones utilizadas están disponibles en:

- <https://github.com/imageio/imageio-ffmpeg>
- <https://ffmpeg.org/download.html>
- <https://github.com/BtbN/FFmpeg-Builds>

Texto de la GPL: <https://www.gnu.org/licenses/gpl-3.0.txt>.

## Noto Sans

La fuente `transcano/assets/NotoSans-Bold.ttf` se distribuye junto a su texto de
licencia en `transcano/assets/licenses/NotoSans-LICENSE.txt` (Apache License
2.0).
