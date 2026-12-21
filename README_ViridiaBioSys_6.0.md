# ViridiaBioSys 6.0 — paquete integral para Termux

Esta entrega consolida en un solo paquete la arquitectura original y las mejoras que ya están implementadas y cubiertas por pruebas. Está diseñada para integrarse sobre `~/Botanical_Intelligence`, no para reemplazar el proyecto por una demo.

## Funciones incluidas

- BioScanner: seleccionar una imagen del almacenamiento o abrir la cámara del teléfono.
- BioMorph: descriptores visuales de color, geometría, proporciones y bordes.
- Biblioteca fotográfica local por especie/órgano, con persistencia.
- Comparación asociativa contra ejemplos etiquetados por el usuario.
- Corrección de una identificación: guarda la fotografía y la etiqueta corregida como ejemplo futuro.
- Contraste de candidatos con GBIF y Wikipedia a través de los proveedores existentes.
- BioIntelligence: consultas al modelo OpenAI configurado mediante API.
- Voz en navegador: dictado y síntesis de voz en español cuando el navegador/dispositivo lo soporta.
- Semillero, memoria científica, evaluación, feedback, enciclopedia e interfaz original.
- Instalador con respaldo y comando `viridia`.

## Límites importantes

- El análisis morfológico implementado usa descriptores clásicos y una máscara verde heurística; no es un modelo de visión neuronal entrenado ni segmentación botánica validada.
- La similitud con ejemplos es una distancia relativa, no una probabilidad calibrada ni una identificación definitiva.
- Guardar correcciones mejora la biblioteca local de comparación; no reentrena el LLM ni una red neuronal.
- No afirma detectar estomas, tricomas, células o anatomía interna en fotografías ordinarias.
- El dictado y la voz dependen de las API de voz del navegador, permisos y disponibilidad de idioma. No es un servicio de voz offline garantizado.
- OpenAI API requiere una clave y facturación/crédito de API independiente de ChatGPT Plus/Free. Pl@ntNet requiere su propia clave.
- Las consultas GBIF/Wikipedia/Commons requieren internet.

## Instalación

1. En Termux, asegúrate de tener el proyecto original en `~/Botanical_Intelligence`.
2. Extrae este ZIP en Descargas o en `$HOME`.
3. Instala Pillow si falta:

```bash
pkg update
pkg install python python-pillow unzip -y
```

4. Entra a la carpeta extraída `ViridiaBioSys_6.0_Termux` y ejecuta:

```bash
bash install_viridia.sh
```

El instalador crea `~/Viridia_backup_FECHA_HORA.tar.gz` antes de copiar. No borra las carpetas `database/` ni `backups/` del proyecto existente.

## Ejecutar y probar

```bash
cd ~/Botanical_Intelligence
python -m unittest discover -v
viridia
```

Abre `http://127.0.0.1:8000` en el navegador del teléfono. Detén el servidor con `CTRL+C`.

## Claves opcionales

Configura `OPENAI_API_KEY` y/o `PLANTNET_API_KEY` como variables de entorno en Termux. No pegues claves en el código ni incluyas archivos de claves en ZIP compartidos.

## Integridad de la entrega

El paquete conserva los módulos y pruebas de la revisión original más las extensiones de la rama 5.2.2. La batería automatizada incluida se ejecutó antes de empaquetar: **117 pruebas, OK**. Eso valida los tests locales, no garantiza que proveedores externos, cámara o voz funcionen en todos los teléfonos.
