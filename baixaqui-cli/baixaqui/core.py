import json
import subprocess
import re
import os
from pathlib import Path
from typing import Optional, Callable

from .platforms import get_yt_dlp_path


QUALIDADES = {
    "1": {"label": "MP3", "desc": "Apenas audio", "args": ["-x", "--audio-format", "mp3", "--audio-quality", "192K"]},
    "2": {"label": "MP4", "desc": "Video com audio", "args": ["-f", "best[ext=mp4]/bestvideo+bestaudio/best", "--merge-output-format", "mp4"]},
    "3": {"label": "MP4 HD", "desc": "Melhor qualidade", "args": ["-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best", "--merge-output-format", "mp4"]},
}


def get_base_args() -> list[str]:
    return [
        "--extractor-args", "youtube:player_client=android,web",
        "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "--referer", "https://www.youtube.com",
        "--geo-bypass",
        "--no-playlist",
    ]


def analyze_url(url: str) -> dict:
    ytdlp = get_yt_dlp_path()
    args = [
        ytdlp,
        "--dump-json",
        "--no-download",
        "--no-playlist",
        *get_base_args(),
        url,
    ]

    result = subprocess.run(
        args,
        capture_output=True,
        text=True,
        timeout=60,
    )

    if result.returncode != 0:
        erro = result.stderr.strip() or "Erro ao analisar URL"
        raise RuntimeError(erro)

    info = json.loads(result.stdout)

    formatos = []
    for f in info.get("formats", []):
        formatos.append({
            "id": f.get("format_id", ""),
            "ext": f.get("ext", ""),
            "resolucao": f.get("resolution", "N/A"),
            "nota": f.get("format_note", "N/A"),
            "tamanho": f.get("filesize"),
        })

    return {
        "titulo": info.get("title", "Video"),
        "miniatura": info.get("thumbnail", ""),
        "duracao": info.get("duration", 0),
        "uploader": info.get("uploader", "Desconhecido"),
        "formatos": formatos,
    }


def download(
    url: str,
    qualidade: str,
    output_dir: Path,
    on_progress: Optional[Callable[[float, float, str], None]] = None,
    on_status: Optional[Callable[[str], None]] = None,
) -> Path:
    ytdlp = get_yt_dlp_path()
    qual_info = QUALIDADES.get(qualidade, QUALIDADES["2"])

    output_template = str(output_dir / "%(title)s.%(ext)s")

    args = [
        ytdlp,
        *qual_info["args"],
        *get_base_args(),
        "--newline",
        "-o", output_template,
        url,
    ]

    if on_status:
        on_status("Preparando download...")

    proc = subprocess.Popen(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    nome_arquivo = ""

    for line in iter(proc.stdout.readline, ""):
        line = line.strip()

        if "[download]" in line and "%" in line:
            match = re.search(r"(\d+\.?\d*)%", line)
            if match:
                progresso = float(match.group(1))
                velocidade = ""
                speed_match = re.search(r"at\s+([\d.]+\S+/s)", line)
                if speed_match:
                    velocidade = speed_match.group(1)
                eta_match = re.search(r"ETA\s+(\d+:\d+)", line)
                eta = eta_match.group(1) if eta_match else ""

                if on_progress:
                    on_progress(progresso, 0, velocidade)
                if on_status and velocidade:
                    on_status(f"Baixando... {velocidade} | ETA {eta}")

        if "[download] Destination:" in line:
            nome_arquivo = line.split("Destination:")[-1].strip()

        if "[Merger]" in line:
            merge_match = re.search(r'Merging formats into "(.+?)"', line)
            if merge_match:
                nome_arquivo = merge_match.group(1)

        if "[ExtractAudio]" in line or "has already been downloaded" in line:
            already_match = re.search(r"\[download\]\s+(.+?)\s+has already", line)
            if already_match:
                nome_arquivo = already_match.group(1)

    proc.wait()

    if proc.returncode != 0:
        raise RuntimeError(f"yt-dlp encerrou com codigo {proc.returncode}")

    if not nome_arquivo:
        arquivos = sorted(
            output_dir.glob("*"),
            key=lambda f: f.stat().st_mtime if f.is_file() else 0,
            reverse=True,
        )
        for arq in arquivos:
            if arq.suffix.lower() in (".mp3", ".mp4", ".webm", ".m4a", ".opus", ".mkv"):
                nome_arquivo = str(arq)
                break

    if not nome_arquivo:
        raise RuntimeError("Nao foi possivel encontrar o arquivo baixado")

    return Path(nome_arquivo)
