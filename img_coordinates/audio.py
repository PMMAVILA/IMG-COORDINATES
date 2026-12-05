"""Audio de bienvenida. Usa el reproductor nativo de Windows (MCI), sin dependencias."""
from __future__ import annotations

import sys
from pathlib import Path

STARTUP_SOUND = Path(__file__).parent / "assets" / "a-chambear.mp3"
_ALIAS = "imgcoord_start"


def _mci(command: str) -> int:
    import ctypes
    return ctypes.windll.winmm.mciSendStringW(command, None, 0, None)


def play_startup() -> None:
    """Reproduce el audio en segundo plano. Nunca debe impedir abrir la app."""
    if sys.platform != "win32" or not STARTUP_SOUND.exists():
        return
    try:
        _mci(f'open "{STARTUP_SOUND}" type mpegvideo alias {_ALIAS}')
        _mci(f"play {_ALIAS}")
    except Exception:
        pass


def stop() -> None:
    if sys.platform == "win32":
        try:
            _mci(f"close {_ALIAS}")
        except Exception:
            pass
