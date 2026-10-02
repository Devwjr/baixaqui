import os
import shutil
import subprocess
import sys
from pathlib import Path


def get_so() -> str:
    if sys.platform == "win32":
        return "windows"
    elif sys.platform == "darwin":
        return "mac"
    else:
        return "linux"


def get_default_download_dir() -> Path:
    so = get_so()

    if so == "windows" or so == "mac":
        home = Path.home()
        downloads = home / "Downloads"
        if downloads.exists():
            return downloads
        return home

    else:
        xdg = os.environ.get("XDG_DOWNLOAD_DIR")
        if xdg:
            return Path(xdg)
        home = Path.home()
        downloads = home / "Downloads"
        if downloads.exists():
            return downloads
        return home


def check_yt_dlp() -> bool:
    return shutil.which("yt-dlp") is not None


def get_yt_dlp_path() -> str:
    path = shutil.which("yt-dlp")
    if path:
        return path
    return "yt-dlp"


def check_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


def get_ffmpeg_path() -> str:
    return shutil.which("ffmpeg") or "nao encontrado"


def get_yt_dlp_version() -> str:
    """Versao do yt-dlp instalado (ou 'nao encontrado')."""
    if not check_yt_dlp():
        return "nao encontrado"
    try:
        out = subprocess.run(
            [get_yt_dlp_path(), "--version"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        return out.stdout.strip() or "desconhecida"
    except (subprocess.SubprocessError, OSError):
        return "desconhecida"


def get_runtime_js() -> str:
    """Runtime JavaScript disponivel pro yt-dlp (deno > node)."""
    for binario in ("deno", "node"):
        if shutil.which(binario):
            return binario
    return "nenhum"


def get_terminal_width() -> int:
    try:
        return os.get_terminal_size().columns
    except (OSError, ValueError):
        return 80


def clear_screen():
    so = get_so()
    if so == "windows":
        os.system("cls")
    else:
        os.system("clear")
