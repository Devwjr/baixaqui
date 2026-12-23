import json
import re
import subprocess
from pathlib import Path
from typing import Callable, Optional

from .bunkr import (
    analisar_album,
    analisar_album_bunkrsearch,
    baixar_album,
    is_bunkr_album_url,
    is_bunkrsearch_album_url,
)
from .platforms import get_yt_dlp_path

# Seletores de formato com cadeia de fallback.
# O `bv*+ba` e obrigatorio: muitos videos nao tem formato progressivo
# (video+audio juntos), entao `best[ext=mp4]` simplesmente nao existe.
QUALIDADES = {
    "1": {
        "label": "MP3",
        "desc": "Apenas audio (192kbps)",
        "ext": "mp3",
        "args": ["-x", "--audio-format", "mp3", "--audio-quality", "192K"],
    },
    "2": {
        "label": "MP4",
        "desc": "Video com audio",
        "ext": "mp4",
        "args": ["-f", "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b", "--merge-output-format", "mp4"],
    },
    "3": {
        "label": "MP4 HD",
        "desc": "Melhor qualidade disponivel",
        "ext": "mp4",
        "args": ["-f", "bv*+ba/b", "--merge-output-format", "mp4"],
    },
}


def get_base_args() -> list[str]:
    """Args comuns. Nada de player_client fixo: isso capava a 360p no yt-dlp
    atual (o workaround de bloqueio antigo). Os defaults ja passam do bloqueio
    e devolvem todos os formatos, ate 2160p."""
    return [
        "--user-agent",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "--referer", "https://www.youtube.com",
        "--geo-bypass",
        "--no-playlist",
    ]


def extrair_erro(stderr: str) -> str:
    """Reduz o stderr gigante do yt-dlp para a linha que importa."""
    if not stderr:
        return "Erro desconhecido"

    linhas = [linha.strip() for linha in stderr.splitlines() if linha.strip()]
    erros = [linha for linha in linhas if linha.startswith("ERROR:")]
    if erros:
        return re.sub(r"^ERROR:\s*", "", erros[-1])

    # ultima linha que nao seja aviso/baixa-info
    ignorar = ("WARNING:", "NOTE:", "[debug]")
    utis = [linha for linha in linhas if not linha.startswith(ignorar)]
    return utis[-1] if utis else linhas[-1]


def analyze_url(url: str) -> dict:
    if is_bunkrsearch_album_url(url):
        return analisar_album_bunkrsearch(url)
    if is_bunkr_album_url(url):
        return analisar_album(url)

    ytdlp = get_yt_dlp_path()
    args = [
        ytdlp,
        "--dump-json",
        "--no-download",
        "--no-playlist",
        *get_base_args(),
        url,
    ]

    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=60, check=False)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Tempo esgotado ao analisar a URL (60s)")

    if result.returncode != 0:
        raise RuntimeError(extrair_erro(result.stderr))

    try:
        info = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise RuntimeError("Resposta invalida do yt-dlp")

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
        "plataforma": info.get("extractor_key") or info.get("extractor", "Desconhecida"),
        "url_original": info.get("webpage_url", url),
        "formatos": formatos,
    }


def download(
    url: str,
    qualidade: str,
    output_dir: Path,
    on_progress: Optional[Callable[[float, str, str], None]] = None,
    on_status: Optional[Callable[[str], None]] = None,
) -> Path:
    """Baixa `url` no formato `qualidade` em `output_dir`.

    on_progress(progresso%, velocidade, eta)
    on_status(texto curto para a barra)
    """
    if is_bunkrsearch_album_url(url):
        info = analisar_album_bunkrsearch(url)
        return baixar_album(info, output_dir, on_progress, on_status)

    if is_bunkr_album_url(url):
        info = analisar_album(url)
        return baixar_album(info, output_dir, on_progress, on_status)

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
    saida_bruta = []
    fase = {"atual": ""}

    def mudar_fase(nova: str):
        if fase["atual"] != nova and on_status:
            fase["atual"] = nova
            on_status(nova)

    for line in iter(proc.stdout.readline, ""):
        linha = line.strip()
        if not linha:
            continue
        saida_bruta.append(linha)

        if "[download]" in linha and "%" in linha:
            match = re.search(r"(\d+\.?\d*)%", linha)
            if match:
                mudar_fase("Baixando")
                progresso = float(match.group(1))

                velocidade = ""
                speed_match = re.search(r"at\s+([\d.]+\S+/s)", linha)
                if speed_match:
                    velocidade = speed_match.group(1)

                eta = ""
                eta_match = re.search(r"ETA\s+(\d+:\d+(?::\d+)?)", linha)
                if eta_match:
                    eta = eta_match.group(1)

                if on_progress:
                    on_progress(progresso, velocidade, eta)

        if "[download] Destination:" in linha:
            nome_arquivo = linha.split("Destination:")[-1].strip()

        if "[Merger]" in linha:
            mudar_fase("Mesclando formatos")
            merge_match = re.search(r'Merging formats into "(.+?)"', linha)
            if merge_match:
                nome_arquivo = merge_match.group(1)

        if "[ExtractAudio]" in linha:
            mudar_fase("Convertendo audio")
            dest_match = re.search(r"Destination:\s*(.+)$", linha)
            if dest_match:
                nome_arquivo = dest_match.group(1).strip()

        if "has already been downloaded" in linha:
            already_match = re.search(r"\[download\]\s+(.+?)\s+has already", linha)
            if already_match:
                nome_arquivo = already_match.group(1)

    proc.wait()

    if proc.returncode != 0:
        raise RuntimeError(extrair_erro("\n".join(saida_bruta)))

    if not nome_arquivo:
        # fallback: arquivo mais recente no diretorio
        arquivos = sorted(
            (f for f in output_dir.glob("*") if f.is_file()),
            key=lambda f: f.stat().st_mtime,
            reverse=True,
        )
        for arq in arquivos:
            if arq.suffix.lower() in (".mp3", ".mp4", ".webm", ".m4a", ".opus", ".mkv"):
                nome_arquivo = str(arq)
                break

    if not nome_arquivo:
        raise RuntimeError("Nao foi possivel encontrar o arquivo baixado")

    caminho = Path(nome_arquivo)
    if not caminho.exists():
        raise RuntimeError(f"Arquivo final nao existe: {caminho}")

    return caminho
