import os
import sys
import subprocess
import shutil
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

    if so == "windows":
        home = Path.home()
        downloads = home / "Downloads"
        if downloads.exists():
            return downloads
        return home

    elif so == "mac":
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
