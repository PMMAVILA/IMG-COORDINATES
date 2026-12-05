"""Núcleo de IMG COORDINATES: validación, sello visual y escritura de EXIF.

Sin dependencias de interfaz gráfica, para poder probarlo de forma aislada.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import piexif
from PIL import Image, ImageDraw, ImageFont, ImageOps

SUPPORTED_EXTENSIONS = (".jpg", ".jpeg", ".png")
STAMP_COLOR = (255, 106, 0)      # naranja, como en el ejemplo del cliente
STAMP_OUTLINE = (0, 0, 0)
FONT_CANDIDATES = (
    "arialbd.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf",
    "LiberationSans-Bold.ttf", "FreeSansBold.ttf",
)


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


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def draw_stamp(img: Image.Image, dt: datetime, lat: float, lon: float,
               label: str = "") -> Image.Image:
    """Devuelve una copia de img con el sello en la esquina inferior derecha."""
    out = img.convert("RGB")
    w, h = out.size
    lines = stamp_lines(dt, lat, lon, label)
    size = max(10, round(min(w, h * 1.43) * 0.055))
    draw = ImageDraw.Draw(out)
    font = _load_font(size)
    # Si alguna línea es muy larga (etiqueta extensa), reduce hasta que quepa.
    while size > 10 and max(draw.textlength(s, font=font) for s in lines) > w * 0.92:
        size -= 1
        font = _load_font(size)
    stroke = max(1, size // 12)
    margin = round(w * 0.025)
    line_h = round(size * 1.2)
    y = h - margin - line_h * len(lines)
    for s in lines:
        x = w - margin - draw.textlength(s, font=font)
        draw.text((x, y), s, font=font, fill=STAMP_COLOR,
                  stroke_width=stroke, stroke_fill=STAMP_OUTLINE)
        y += line_h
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
