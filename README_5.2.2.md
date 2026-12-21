# ViridiaBioSys 5.2.2

## Instalar
Extrae este ZIP y ejecuta en Termux:

```bash
pkg install unzip python-pillow -y
bash ~/Viridia_522/install_viridia.sh
```

Si extraes en otra carpeta, ajusta la ruta del script. El instalador crea una copia de seguridad del proyecto original antes de copiar los archivos. No borres `database/` ni `backups/`.

## Iniciar

```bash
cd ~/Botanical_Intelligence
python -m unittest discover -v
python main.py
```
Abre `http://127.0.0.1:8000`.

## Flujo BioScanner
1. Elige una foto de almacenamiento o usa «Tomar fotografía ahora».
2. Selecciona el órgano (hoja, flor, fruto, etc.).
3. Pulsa «Analizar patrones» y revisa los descriptores explicados.
4. Si tienes una hipótesis, escribe una especie candidata y pulsa «Asociar especie con Wikipedia + GBIF».
5. Si la hipótesis es incorrecta, introduce el nombre correcto en la sección de corrección. La imagen se conserva como ejemplo etiquetado y se utiliza en comparaciones posteriores.
6. Pl@ntNet sigue disponible como segunda identificación independiente si se configura `PLANTNET_API_KEY`.

## Qué aprende
El sistema incorpora ejemplos etiquetados a su biblioteca local y recalcula similitudes futuras. No entrena automáticamente el LLM ni una red neuronal. La salida de similitud no es una probabilidad calibrada.
