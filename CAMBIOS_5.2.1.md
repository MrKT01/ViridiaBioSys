# ViridiaBioSys 5.2.1 — corrección del análisis visible

- El selector de BioScanner ya no fuerza el modo cámara; permite elegir archivos desde el selector Android.
- Vista previa de la imagen antes de analizar.
- Progreso visible en cuatro etapas.
- Ficha explicativa de cada descriptor: canales RGB, saturación, luminosidad, región verdosa, geometría y textura.
- Se aclara que el filtro de bordes no identifica nervaduras y que la similitud no es una probabilidad taxonómica.
- Selector de fotos de referencia en la biblioteca morfológica.
- Se filtran claves API en respuestas de error de proveedores.
- No se otorga acceso general al almacenamiento: Android comparte solo el archivo seleccionado por el usuario.
- Validación: 115 pruebas unitarias, py_compile y node --check correctos.
