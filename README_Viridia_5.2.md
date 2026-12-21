# ViridiaBioSys 5.2 — revisión morfológica, biblioteca y voz

Esta revisión conserva la arquitectura 5.1: servidor HTTP local, `viridia_api.py`, Viridia Core, proveedores, memoria, Semillero, paneles existentes y scripts de fases 1/2. No sustituye el proyecto por una aplicación nueva.

## Novedades

### BioScanner / BioMorph
- Nuevo `morphology.py` para extraer descriptores visuales reproducibles: proporción de píxeles verdosos, medias RGB, saturación, luminosidad, proporción de la región verdosa, ocupación, circularidad aproximada, densidad de bordes y proporción de imagen.
- Los análisis se pueden comparar con ejemplos etiquetados que el usuario guarda en la Biblioteca morfológica.
- El comparador local calcula similitud por distancia entre descriptores y devuelve candidatos ordenados.
- El botón «Interpretar con BioIntelligence» envía la imagen y la ficha de descriptores al modelo de visión configurado en `OPENAI_MODEL`, junto con instrucciones para distinguir observación de inferencia.

**Límites científicos:** el descriptor verde es una heurística RGB; cambia con luz, fondo, cámara y estado de la planta. La densidad de bordes no detecta nervaduras botánicas de forma específica ni equivale a anatomía microscópica. La similitud del comparador no es una probabilidad calibrada. El conjunto de fotografías etiquetadas es un clasificador inicial por comparación, no un modelo neuronal ni un LLM ajustado/fine-tuned. Para un entrenamiento supervisado sólido se necesitarán muchas imágenes por especie, órganos comparables, etiquetas revisadas y un conjunto de validación independiente.

### Biblioteca fotográfica propia
- Las fotos etiquetadas se guardan en `database/morphology_images/`.
- Los metadatos y descriptores se guardan en `database/morphology.json`.
- El almacenamiento se mantiene separado del Semillero de reproducción, para no confundir semillas con muestras morfológicas generales.
- El servidor re-encode las imágenes de biblioteca a JPEG y limita la carga original a 4 MB y 20 megapíxeles.

### BioIntelligence con visión y voz
- El asistente puede recibir una imagen del escáner y su pregunta como entrada visual mediante la API Responses.
- «Conversar por voz» usa reconocimiento de voz del navegador (Web Speech API) y lee automáticamente la respuesta con síntesis de voz.
- También hay dictado independiente, lectura manual y controles para detener micrófono/voz.

La voz depende de las funciones disponibles en el navegador Android y de los permisos del micrófono. El análisis LLM requiere una `OPENAI_API_KEY` válida y acceso/billing de API; una suscripción ChatGPT no incluye automáticamente saldo API. El análisis morfológico local no necesita clave de OpenAI.

### Pantalla de análisis visible
BioScanner muestra una vista previa de la foto seleccionada, cuatro etapas de procesamiento y una ficha por descriptor. Explica qué mide cada valor y qué no puede inferirse. En Android, el selector de archivos del navegador permite escoger manualmente una imagen de las ubicaciones que Android ofrezca (Descargas, Imágenes, Galería, etc.). No se concede acceso general al almacenamiento: el usuario elige explícitamente cada archivo mediante el selector del sistema.

### Seguridad de credenciales
Los mensajes de error HTTP de proveedores se filtran para no devolver una clave API completa si el proveedor la repite en su respuesta. Si una clave real apareció en una grabación, captura o chat, debe revocarse y generarse otra inmediatamente. La clave nueva se configura solo en Termux, nunca en el HTML ni en un archivo que se comparta.

## Instalación en Termux

Requiere Python 3.10+ y Pillow.

```bash
pkg update -y
pkg install python -y
pkg install python-pillow -y
```

Si `python-pillow` no está disponible:

```bash
python -m pip install --upgrade pip
python -m pip install Pillow
```

Para integrar esta revisión sobre el proyecto existente, primero haz una copia de seguridad completa. No borres `database/`, `backups/`, `viridia_datos.json` ni tus archivos de claves. Extrae el ZIP sobre `~/Botanical_Intelligence` y luego ejecuta:

```bash
cd ~/Botanical_Intelligence
python -m py_compile main.py viridia_api.py morphology.py semillero.py
python -m unittest discover -v
python main.py
```

Abre `http://127.0.0.1:8000` en el navegador del teléfono.

## Pruebas de esta revisión

- 115 pruebas automatizadas superadas tras la revisión de la interfaz de análisis.
- Pruebas nuevas de extracción de descriptores, validación de imágenes, persistencia de biblioteca y comparación con muestras etiquetadas.
- `py_compile` correcto para los módulos modificados.
- JavaScript inline validado con `node --check`.
- Prueba HTTP local de `/health`, panel BioScanner, `/api/morphology/analyze` y `/api/morphology/library`.

La validación local no sustituye pruebas de campo con fotografías botánicas reales, ni verifica las credenciales o disponibilidad externa de OpenAI/Pl@ntNet.
