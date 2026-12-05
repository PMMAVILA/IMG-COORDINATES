from datetime import datetime

import piexif
import pytest
from PIL import Image

from img_coordinates import core

DT = datetime(2026, 12, 2, 8, 0)


def make_jpg(path, size=(415, 290), orientation=None):
    exif = {"0th": {}, "Exif": {}, "GPS": {}, "Interop": {}, "1st": {}, "thumbnail": None}
    if orientation:
        exif["0th"][piexif.ImageIFD.Orientation] = orientation
    Image.new("RGB", size, (200, 200, 200)).save(path, exif=piexif.dump(exif))
    return path


@pytest.mark.parametrize("text,kind,expected", [
    ("-6.3593", "lat", -6.3593), ("-76,7757", "lon", -76.7757), ("90", "lat", 90.0)])
def test_parse_ok(text, kind, expected):
    assert core.parse_coordinate(text, kind) == expected


@pytest.mark.parametrize("text,kind", [
    ("90.1", "lat"), ("-91", "lat"), ("180.5", "lon"), ("-181", "lon"), ("", "lat"), ("abc", "lon")])
def test_parse_invalid(text, kind):
    with pytest.raises(ValueError):
        core.parse_coordinate(text, kind)


def test_parse_datetime():
    assert core.parse_datetime("02/12/2026", "08:00") == DT
    with pytest.raises(ValueError):
        core.parse_datetime("31/02/2026", "08:00")
    with pytest.raises(ValueError):
        core.parse_datetime("02/12/2026", "25:00")


def test_stamp_text_matches_client_example():
    assert core.stamp_lines(DT, -6.3593, -76.7757, "OR-SAN MARTIN") == [
        "02/12/2026 08:00", "-6.3593,-76.7757", "OR-SAN MARTIN"]


def test_process_writes_exif_stamp_and_keeps_original(tmp_path):
    src = make_jpg(tmp_path / "foto.jpg")
    before = src.read_bytes()
    dst = core.process_image(src, tmp_path / "out", DT, -6.3593, -76.7757, "OR-SAN MARTIN")
    assert src.read_bytes() == before
    exif = piexif.load(str(dst))
    assert exif["Exif"][piexif.ExifIFD.DateTimeOriginal] == b"2026:12:02 08:00:00"
    assert exif["GPS"][piexif.GPSIFD.GPSLatitudeRef] == b"S"
    assert exif["GPS"][piexif.GPSIFD.GPSLongitudeRef] == b"W"
    (d, _), (m, _), (s, sd) = exif["GPS"][piexif.GPSIFD.GPSLatitude]
    assert abs(d + m / 60 + s / sd / 3600 - 6.3593) < 1e-5
    # el sello cambió píxeles en la esquina inferior derecha
    with Image.open(dst) as out:
        corner = out.crop((out.width // 2, out.height * 2 // 3, out.width, out.height))
        assert any(px[0] > 200 and px[2] < 80 for px in corner.getdata())  # naranja


def test_no_overwrite(tmp_path):
    src = make_jpg(tmp_path / "foto.jpg")
    a = core.process_image(src, tmp_path / "out", DT, 1, 1)
    b = core.process_image(src, tmp_path / "out", DT, 1, 1)
    assert a != b and a.exists() and b.exists()


def test_orientation_is_baked(tmp_path):
    src = make_jpg(tmp_path / "v.jpg", size=(200, 100), orientation=6)
    dst = core.process_image(src, tmp_path / "out", DT, 1, 1)
    with Image.open(dst) as out:
        assert out.size == (100, 200)
    assert piexif.load(str(dst))["0th"][piexif.ImageIFD.Orientation] == 1


def test_png_and_exif_off(tmp_path):
    src = tmp_path / "a.png"
    Image.new("RGB", (300, 200), "white").save(src)
    dst = core.process_image(src, tmp_path / "out", DT, 10, 20, stamp=True, write_exif=False)
    assert dst.suffix == ".png" and dst.exists()


def test_unsupported_format(tmp_path):
    f = tmp_path / "a.bmp"
    f.write_bytes(b"x")
    with pytest.raises(ValueError):
        core.process_image(f, tmp_path / "out", DT, 1, 1)
