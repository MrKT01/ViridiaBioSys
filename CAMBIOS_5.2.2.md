# ViridiaBioSys 5.2.2 — BioScanner asociativo

## Cambios
- Se conserva BioScanner: selector de fotografía del dispositivo y entrada separada para tomar una foto con la cámara trasera (según soporte del navegador Android).
- El análisis conserva una copia JPEG normalizada de la foto, vinculada al ID del análisis.
- Nueva asociación de candidatos: similitud con la biblioteca morfológica local + contraste de nombre/taxonomía con GBIF y extracto de Wikipedia en español, con enlace y advertencia de fuente secundaria.
- Nuevo flujo de corrección: el usuario introduce la especie correcta; la foto y sus descriptores se guardan como ejemplo etiquetado para futuras comparaciones.
- El feedback no reentrena un LLM ni actualiza pesos neuronales. Actualiza el conjunto local de ejemplos del clasificador por distancia.
- Se conserva Pl@ntNet como comprobación independiente cuando haya clave API.

## Límites
- Los descriptores RGB, geometría de máscara verde y densidad de bordes son heurísticos; no detectan nervaduras, tricomas, estomas ni anatomía microscópica.
- Wikipedia es fuente enciclopédica secundaria; GBIF aporta contraste taxonómico. Ninguna coincidencia aislada confirma una especie.
- La calidad depende del fondo, luz, escala, órgano, enfoque y número/calidad de fotos etiquetadas.
