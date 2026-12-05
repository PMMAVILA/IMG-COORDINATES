# IMG COORDINATES

Aplicación de escritorio (Windows) de PMMAVILA DEV'S para marcar fotografías de campo
con **fecha/hora y coordenadas** ingresadas manualmente, según el Anexo Técnico del contrato.

- **Sello visual** réplica del ejemplo del cliente: recuadro oscuro semitransparente en la esquina inferior derecha, texto ámbar con contorno rojo (tipografía DejaVu Sans incluida, licencia en `img_coordinates/fonts`):
  `02/12/2026 08:00` / `-6.3593,-76.7757` / `OR-SAN MARTIN`.
- **Metadatos EXIF**: fecha de captura y GPS (opcional, activable).
- Procesamiento individual o por lotes; datos distintos por foto o aplicados a varias a la vez.
- Validación de rangos (lat −90..90, lon −180..180), confirmación antes de escribir,
  **originales intactos** (se crean copias `*_marcada.jpg`) y **nunca sobrescribe** (`_1`, `_2`…).
- Formatos: JPG/JPEG y PNG. Procesamiento 100 % local, sin conexión.

## Uso
```bash
pip install -r requirements.txt
python main.py
```
Ejecutable portable para Windows (un solo `.exe`, sin instalación): lo compila GitHub Actions en cada push (pestaña Actions → artefacto `IMG_COORDINATES-portable`), o localmente con `build_windows.bat`.

## Pruebas
```bash
pip install pytest && pytest
```

> Las coordenadas y fechas son las que ingresa el usuario; el programa no certifica su autenticidad (Cláusula 11 del contrato).
