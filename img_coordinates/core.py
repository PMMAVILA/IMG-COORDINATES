"""Núcleo de IMG COORDINATES: validación, sello visual y escritura de EXIF.

Sin dependencias de interfaz gráfica, para poder probarlo de forma aislada.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import piexif
from PIL import Image, ImageDraw, ImageFont, ImageOps

SUPPORTED_EXTENSIONS = (".jpg", ".jpeg", ".png")
# Medidas tomadas de la foto de ejemplo del cliente (2016x1512 px).
STAMP_FILL = (252, 179, 52)       # relleno ámbar del texto
STAMP_OUTLINE = (158, 41, 7)     # contorno rojo del texto
STAMP_BOX_ALPHA = 0.31            # oscurecimiento (negro) del recuadro de fondo
FONT_PATH = Path(__file__).parent / "fonts" / "DejaVuSans.ttf"   # incluida en el proyecto
EM_RATIO = 0.0202                 # tamaño de letra (~40 px en 2016 px de ancho)
LINE_PITCH = 1.43                 # separación entre líneas, en em
SUPERSAMPLE = 4                   # suavizado del texto


# --------------------------------------------------------------- validación
def parse_coordinate(text: str, kind: str) -> float:
    """Convierte texto a grados decimales y valida el rango.

    kind: 'lat' (-90..90) o 'lon' (-180..180). Acepta coma o punto decimal.
    """
    limit, name = (90.0, "Latitud") if kind == "lat" else (180.0, "Longitud")
    raw = (text or "").strip().replace(",", ".")
    if not raw:
        raise ValueError(f"{name}: valor vacío.")
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"{name}: '{text}' no es un número decimal válido.") from None
    if not -limit <= value <= limit:
        raise ValueError(f"{name}: {value} fuera de rango (-{limit:g} a {limit:g}).")
    return value


def parse_datetime(date_text: str, time_text: str) -> datetime:
    """Fecha dd/mm/aaaa y hora HH:MM (o HH:MM:SS)."""
    date_text, time_text = (date_text or "").strip(), (time_text or "").strip()
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            t = datetime.strptime(time_text, fmt).time()
            break
        except ValueError:
            t = None
    if t is None:
        raise ValueError(f"Hora '{time_text}' inválida. Use HH:MM.")
    try:
        d = datetime.strptime(date_text, "%d/%m/%Y").date()
    except ValueError:
        raise ValueError(f"Fecha '{date_text}' inválida. Use dd/mm/aaaa.") from None
    return datetime.combine(d, t)


# -------------------------------------------------------------------- sello
def stamp_lines(dt: datetime, lat: float, lon: float, label: str = "") -> list[str]:
    lines = [dt.strftime("%d/%m/%Y %H:%M"), f"{lat:.4f},{lon:.4f}"]
    if label.strip():
        lines.append(label.strip())
    return lines


def draw_stamp(img: Image.Image, dt: datetime, lat: float, lon: float,
               label: str = "") -> Image.Image:
    """Copia de img con el sello del cliente: recuadro oscuro semitransparente
    pegado a la esquina inferior derecha y texto ámbar con contorno rojo."""
    out = img.convert("RGB")
    W, H = out.size
    # el ejemplo usa guion largo (–) tanto en el signo menos como en la etiqueta
    lines = [t.replace("-", "\u2013") for t in stamp_lines(dt, lat, lon, label)]
    ss = SUPERSAMPLE
    em = max(8.0, EM_RATIO * min(W, H * 4 / 3))   # referencia: ancho de una foto 4:3
    font = ImageFont.truetype(str(FONT_PATH), round(em * ss))
    measure = ImageDraw.Draw(Image.new("L", (1, 1)))
    # Si la etiqueta es muy larga, reduce hasta que el recuadro quepa en la foto.
    while em > 8 and max(measure.textlength(t, font=font) for t in lines) / ss > W * 0.95:
        em -= 0.5
        font = ImageFont.truetype(str(FONT_PATH), round(em * ss))
    widths = [measure.textlength(t, font=font) / ss for t in lines]
    pad_x, pitch, cap = 0.11 * em, LINE_PITCH * em, 0.729 * em
    box_w = round(max(widths) + 2 * pad_x)
    box_h = round(cap + 0.30 * em + pitch * (len(lines) - 1) + 0.43 * em)
    left, top = W - box_w, H - box_h
    # 1) fondo: la foto original oscurecida
    region = out.crop((left, top, W, H))
    region = Image.blend(region, Image.new("RGB", region.size, (0, 0, 0)), STAMP_BOX_ALPHA)
    # 2) texto a mayor resolución y reducido (bordes suaves, contorno fino)
    layer = Image.new("RGBA", (box_w * ss, box_h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    stroke = max(1, round(0.055 * em * ss))
    for i, (t, wt) in enumerate(zip(lines, widths)):
        baseline = (0.30 * em + cap + i * pitch) * ss
        d.text(((box_w - pad_x - wt) * ss, baseline), t, font=font, anchor="ls",
               fill=STAMP_FILL, stroke_width=stroke, stroke_fill=STAMP_OUTLINE)
    layer = layer.resize((box_w, box_h), Image.LANCZOS)
    region.paste(layer, (0, 0), layer)
    out.paste(region, (left, top))
    return out


# --------------------------------------------------------------------- EXIF
def _dms(value: float) -> tuple:
    value = abs(value)
    deg = int(value)
    minutes = int((value - deg) * 60)
    seconds = round(((value - deg) * 60 - minutes) * 60 * 10000)
    if seconds >= 60 * 10000:       # evita 60" por redondeo
        seconds -= 60 * 10000
        minutes += 1
    if minutes >= 60:
        minutes -= 60
        deg += 1
    return ((deg, 1), (minutes, 1), (seconds, 10000))


def build_exif(existing: bytes | None, dt: datetime, lat: float, lon: float,
               size: tuple[int, int]) -> bytes:
    try:
        exif = piexif.load(existing) if existing else {}
    except Exception:
        exif = {}
    for ifd in ("0th", "Exif", "GPS", "Interop", "1st"):
        exif.setdefault(ifd, {})
    exif["thumbnail"] = None        # la miniatura anterior ya no corresponde
    exif["1st"] = {}
    stamp = dt.strftime("%Y:%m:%d %H:%M:%S").encode()
    exif["0th"][piexif.ImageIFD.DateTime] = stamp
    exif["0th"][piexif.ImageIFD.Orientation] = 1   # la rotación ya se aplicó
    exif["Exif"][piexif.ExifIFD.DateTimeOriginal] = stamp
    exif["Exif"][piexif.ExifIFD.DateTimeDigitized] = stamp
    exif["Exif"][piexif.ExifIFD.PixelXDimension] = size[0]
    exif["Exif"][piexif.ExifIFD.PixelYDimension] = size[1]
    exif["GPS"] = {
        piexif.GPSIFD.GPSVersionID: (2, 3, 0, 0),
        piexif.GPSIFD.GPSLatitudeRef: b"N" if lat >= 0 else b"S",
        piexif.GPSIFD.GPSLatitude: _dms(lat),
        piexif.GPSIFD.GPSLongitudeRef: b"E" if lon >= 0 else b"W",
        piexif.GPSIFD.GPSLongitude: _dms(lon),
    }
    return piexif.dump(exif)


def read_exif_datetime(path: Path) -> datetime | None:
    """Fecha de captura existente en la foto, si la hay."""
    try:
        exif = piexif.load(str(path))
        raw = exif["Exif"].get(piexif.ExifIFD.DateTimeOriginal)
        return datetime.strptime(raw.decode(), "%Y:%m:%d %H:%M:%S") if raw else None
    except Exception:
        return None


# ---------------------------------------------------------------- proceso
def unique_path(path: Path) -> Path:
    """Nunca sobrescribe: agrega _1, _2... si el archivo ya existe."""
    if not path.exists():
        return path
    n = 1
    while (cand := path.with_name(f"{path.stem}_{n}{path.suffix}")).exists():
        n += 1
    return cand


def process_image(src: Path, out_dir: Path, dt: datetime, lat: float, lon: float,
                  label: str = "", stamp: bool = True, write_exif: bool = True) -> Path:
    """Genera una copia marcada de src en out_dir. El original no se modifica."""
    src, out_dir = Path(src), Path(out_dir)
    if src.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Formato no compatible: {src.suffix}")
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = unique_path(out_dir / f"{src.stem}_marcada{src.suffix.lower()}")
    with Image.open(src) as opened:
        existing = opened.info.get("exif")
        img = ImageOps.exif_transpose(opened)
        img.load()
    if stamp:
        img = draw_stamp(img, dt, lat, lon, label)
    kwargs: dict = {}
    if write_exif:
        kwargs["exif"] = build_exif(existing, dt, lat, lon, img.size)
    elif existing:
        try:
            keep = piexif.load(existing)
            keep["0th"][piexif.ImageIFD.Orientation] = 1
            keep["thumbnail"], keep["1st"] = None, {}
            kwargs["exif"] = piexif.dump(keep)
        except Exception:
            pass
    if dst.suffix == ".png":
        img.save(dst, **kwargs)
    else:
        img.convert("RGB").save(dst, quality=95, **kwargs)
    return dst
