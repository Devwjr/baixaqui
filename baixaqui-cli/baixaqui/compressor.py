"""Compressor de arquivos do BaixaAqui.

Reduz o tamanho de videos e audios baixados em massa re-encodando com ffmpeg,
e compacta qualquer outro arquivo em .zip. Segue o mesmo padrao do core.py:
funcoes puras com callbacks de progresso, sem depender de UI.
"""

import json
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Callable, Optional

from .platforms import check_ffmpeg, get_ffmpeg_path

# Presets de video: CRF (quanto menor, melhor qualidade/maior arquivo),
# escala = maior lado maximo (None = mantem resolucao), preset x264.
PRESETS_VIDEO = {
    "leve": {
        "label": "Leve",
        "desc": "Quase sem perda, reducao pequena",
        "crf": 23,
        "escala": None,
        "preset": "medium",
        "audio": "160k",
    },
    "balanceado": {
        "label": "Balanceado",
        "desc": "Boa reducao com qualidade visual otima",
        "crf": 27,
        "escala": 1280,
        "preset": "medium",
        "audio": "128k",
    },
    "forte": {
        "label": "Forte",
        "desc": "Reduzao maxima, perda visivel na qualidade",
        "crf": 31,
        "escala": 854,
        "preset": "slow",
        "audio": "96k",
    },
}

# Bitrate de audio por preset (usado tambem sozinho em arquivos de audio).
PRESETS_AUDIO = {
    "leve": "160k",
    "balanceado": "128k",
    "forte": "96k",
}

EXT_VIDEO = {
    ".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v",
    ".flv", ".ts", ".mts", ".wmv", ".3gp", ".mpg", ".mpeg",
}
EXT_AUDIO = {
    ".mp3", ".m4a", ".aac", ".opus", ".ogg", ".wav",
    ".flac", ".wma", ".aiff", ".alac",
}

# Codec de audio de saida por extensao de origem.
_AUDIO_CODEC = {
    ".mp3": ("libmp3lame", ".mp3"),
    ".m4a": ("aac", ".m4a"),
    ".aac": ("aac", ".aac"),
    ".opus": ("libopus", ".opus"),
    ".ogg": ("libvorbis", ".ogg"),
}


def classificar(caminho: Path) -> str:
    """Retorna 'video', 'audio' ou 'outro' pela extensao."""
    ext = caminho.suffix.lower()
    if ext in EXT_VIDEO:
        return "video"
    if ext in EXT_AUDIO:
        return "audio"
    return "outro"


def _ffprobe(caminho: Path) -> dict:
    """Le metadata do arquivo via ffprobe (duracao, dimensao, streams)."""
    ffprobe = shutil.which("ffprobe") or "ffprobe"
    args = [
        ffprobe,
        "-v", "error",
        "-show_entries", "stream=index,codec_type,codec_name,width,height",
        "-show_entries", "format=duration",
        "-of", "json",
        str(caminho),
    ]
    try:
        out = subprocess.run(
            args, capture_output=True, text=True, timeout=30, check=False,
        )
    except (subprocess.SubprocessError, OSError):
        return {}

    if out.returncode != 0:
        return {}

    try:
        data = json.loads(out.stdout)
    except json.JSONDecodeError:
        return {}

    info = {
        "duracao": None,
        "largura": None,
        "altura": None,
        "tem_video": False,
        "tem_audio": False,
    }

    try:
        dur = float(data.get("format", {}).get("duration") or 0)
        if dur > 0:
            info["duracao"] = dur
    except (TypeError, ValueError):
        pass

    for stream in data.get("streams", []):
        tipo = stream.get("codec_type")
        if tipo == "video":
            info["tem_video"] = True
            if info["largura"] is None and stream.get("width"):
                info["largura"] = int(stream["width"])
                info["altura"] = int(stream.get("height") or 0)
        elif tipo == "audio":
            info["tem_audio"] = True

    return info


def _escala_para(largura: int, altura: int, cap: int) -> Optional[str]:
    """Filtro de escala que reduz o maior lado para `cap` sem aumentar."""
    if largura >= altura:
        if largura <= cap:
            return None
        return f"scale={cap}:-2"
    if altura <= cap:
        return None
    return f"scale=-2:{cap}"


def montar_cmd_video(
    entrada: Path,
    saida: Path,
    preset: dict,
    codec: str = "h264",
    meta: Optional[dict] = None,
) -> list[str]:
    """Monta o comando ffmpeg para re-encodar um video."""
    meta = meta or {}
    crf = preset["crf"]

    if codec == "h265":
        # x265 no mesmo CRF fica com qualidade melhor que x264: compensa.
        crf = max(18, crf - 4)
        vcodec = "libx265"
    else:
        vcodec = "libx264"

    cmd = [get_ffmpeg_path(), "-y", "-hide_banner", "-loglevel", "error",
           "-i", str(entrada), "-c:v", vcodec, "-crf", str(crf),
           "-preset", preset["preset"]]

    largura = meta.get("largura") or 0
    altura = meta.get("altura") or 0
    cap = preset.get("escala")
    if cap and largura and altura:
        filtro = _escala_para(largura, altura, cap)
        if filtro:
            cmd += ["-vf", filtro]

    if meta.get("tem_audio", True):
        cmd += ["-c:a", "aac", "-b:a", preset["audio"]]
    else:
        cmd.append("-an")

    if saida.suffix.lower() in (".mp4", ".mov", ".m4v"):
        cmd += ["-movflags", "+faststart"]

    cmd += ["-progress", "pipe:1", "-nostats", str(saida)]
    return cmd


def montar_cmd_audio(entrada: Path, saida: Path, bitrate: str) -> list[str]:
    """Monta o comando ffmpeg para re-encodar um audio."""
    ext = entrada.suffix.lower()
    vcodec, _ = _AUDIO_CODEC.get(ext, ("libmp3lame", ".mp3"))

    return [
        get_ffmpeg_path(), "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(entrada),
        "-c:a", vcodec, "-b:a", bitrate,
        "-progress", "pipe:1", "-nostats",
        str(saida),
    ]


def _rodar_ffmpeg(
    cmd: list[str],
    duracao: Optional[float],
    on_progress: Optional[Callable[[float, str], None]] = None,
    on_status: Optional[Callable[[str], None]] = None,
) -> None:
    """Executa o ffmpeg e alimenta o callback de progresso.

    stdout e stderr juntos num pipe so (evita deadlock); linhas de progresso
    sao key=value e o resto vira buffer de erro.
    """
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    buffer_erro: list[str] = []
    chaves_progresso = (
        "out_time", "frame", "fps", "bitrate", "total_size", "stream",
        "speed", "progress", "drop_frames", "dup_frames", "out_time_us",
        "out_time_ms",
    )

    for linha in proc.stdout:
        linha = linha.rstrip("\n")
        if not linha:
            continue

        if linha.startswith(chaves_progresso):
            if on_progress and duracao:
                partes = linha.split("=", 1)
                if len(partes) == 2 and partes[0] in ("out_time_us", "out_time_ms", "out_time"):
                    try:
                        if partes[0] == "out_time":
                            h, m, s = partes[1].split(":")
                            segs = int(h) * 3600 + int(m) * 60 + float(s)
                        else:
                            segs = float(partes[1]) / 1_000_000
                        pct = min(100.0, max(0.0, segs / duracao * 100))
                        on_progress(pct, "Codificando")
                    except (ValueError, ZeroDivisionError):
                        pass
            continue

        buffer_erro.append(linha)
        if len(buffer_erro) > 40:
            buffer_erro.pop(0)

    proc.stdout.close()
    proc.wait()

    if proc.returncode != 0:
        erro = "\n".join(buffer_erro[-6:]) or "ffmpeg falhou"
        raise RuntimeError(erro)


def comprimir_arquivo(
    entrada: Path,
    preset: str = "balanceado",
    codec: str = "h264",
    output_dir: Optional[Path] = None,
    substituir: bool = False,
    min_kb: int = 0,
    dry_run: bool = False,
    limpar: bool = False,
    on_progress: Optional[Callable[[float, str], None]] = None,
    on_status: Optional[Callable[[str], None]] = None,
) -> dict:
    """Comprime um unico arquivo. Retorna um dict com o resultado.

    Nunca toca no original: codifica para um temporario e so move se houver
    ganho real de espaco. Com `substituir`, o original e sobrescrito; com
    `limpar`, o original e apagado **so depois** de um resultado `ok`.
    """
    entrada = Path(entrada)
    tipo = classificar(entrada)

    resultado = {
        "arquivo": entrada,
        "tipo": tipo,
        "antes": entrada.stat().st_size,
        "depois": None,
        "poupanca": 0.0,
        "status": "",
        "saida": None,
    }

    if tipo == "outro":
        resultado["status"] = "ignorado (nao e midia)"
        return resultado

    if min_kb and resultado["antes"] < min_kb * 1024:
        resultado["status"] = "ignorado (muito pequeno)"
        return resultado

    if not check_ffmpeg():
        raise RuntimeError("ffmpeg nao encontrado. Instale para comprimir midia.")

    meta = _ffprobe(entrada) if tipo == "video" else {}

    # Define o caminho de saida.
    if output_dir is None:
        output_dir = entrada.parent
    output_dir = Path(output_dir)

    mesmo_local = output_dir.resolve() == entrada.parent.resolve()
    if substituir:
        nome_final = entrada.name
    elif mesmo_local:
        nome_final = f"{entrada.stem}_compressed{entrada.suffix}"
    else:
        nome_final = entrada.name

    saida_final = output_dir / nome_final

    # Audio sai sempre como .mp3 quando nao tem equivalente direto.
    if tipo == "audio":
        _, ext_saida = _AUDIO_CODEC.get(entrada.suffix.lower(), ("libmp3lame", ".mp3"))
        saida_final = saida_final.with_suffix(ext_saida)
        if substituir:
            saida_final = entrada.with_suffix(ext_saida)

    if dry_run:
        resultado["status"] = "simulado"
        resultado["saida"] = saida_final
        if limpar:
            resultado["status"] = "simulado (original seria apagado)"
        return resultado

    output_dir.mkdir(parents=True, exist_ok=True)

    # Temporario escondido no mesmo disco (para poder mover sem copiar).
    tmp = output_dir / f".{entrada.stem}.tmp{saida_final.suffix}"

    if tipo == "video":
        cmd = montar_cmd_video(entrada, tmp, PRESETS_VIDEO[preset], codec, meta)
        dur = meta.get("duracao")
    else:
        cmd = montar_cmd_audio(entrada, tmp, PRESETS_AUDIO[preset])
        dur = None

    if on_status:
        on_status(f"Comprimindo {entrada.name}")

    try:
        _rodar_ffmpeg(cmd, dur, on_progress, on_status)
    except Exception:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise

    if not tmp.exists() or tmp.stat().st_size == 0:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise RuntimeError(f"ffmpeg nao gerou saida para {entrada.name}")

    depois = tmp.stat().st_size
    resultado["depois"] = depois
    resultado["poupanca"] = (1 - depois / resultado["antes"]) * 100 if resultado["antes"] else 0

    if depois >= resultado["antes"]:
        # Nao valeu a pena: descarta o temporario e mantem o original.
        tmp.unlink(missing_ok=True)
        resultado["depois"] = None
        resultado["poupanca"] = 0.0
        resultado["status"] = "sem ganho (mantido original)"
        return resultado

    shutil.move(str(tmp), str(saida_final))
    resultado["status"] = "ok"
    resultado["saida"] = saida_final

    # Apaga o original SOGRA depois de um resultado com ganho real.
    if limpar and entrada.exists() and saida_final.resolve() != entrada.resolve():
        try:
            entrada.unlink()
            resultado["limpo"] = True
        except OSError:
            resultado["limpo"] = False

    return resultado


def coletar_arquivos(caminho: Path) -> list[Path]:
    """Lista arquivos de um arquivo unico ou de uma pasta (recursivo)."""
    caminho = Path(caminho)
    if caminho.is_file():
        return [caminho]
    if caminho.is_dir():
        return sorted(
            p for p in caminho.rglob("*")
            if p.is_file() and not p.name.startswith(".")
            and not p.stem.endswith("_compressed")
        )
    return []


def processar(
    caminho: Path,
    preset: str = "balanceado",
    codec: str = "h264",
    output_dir: Optional[Path] = None,
    substituir: bool = False,
    min_kb: int = 0,
    dry_run: bool = False,
    limpar: bool = False,
    on_progress: Optional[Callable[[float, str], None]] = None,
    on_status: Optional[Callable[[str], None]] = None,
    on_item: Optional[Callable[[int, int, str], None]] = None,
) -> list[dict]:
    """Comprime um arquivo ou toda uma pasta. Retorna a lista de resultados."""
    arquivos = coletar_arquivos(caminho)
    resultados: list[dict] = []

    for i, arq in enumerate(arquivos, 1):
        if on_item:
            on_item(i, len(arquivos), arq.name)

        try:
            res = comprimir_arquivo(
                arq, preset, codec, output_dir,
                substituir, min_kb, dry_run, limpar, on_progress, on_status,
            )
        except Exception as e:  # nao aborta a lote inteiro por 1 arquivo
            res = {
                "arquivo": arq,
                "tipo": classificar(arq),
                "antes": arq.stat().st_size if arq.exists() else 0,
                "depois": None,
                "poupanca": 0.0,
                "status": f"erro: {e}",
                "saida": None,
            }
        resultados.append(res)

    return resultados


def archivar(
    caminho: Path,
    output: Optional[Path] = None,
    formato: str = "zip",
    dry_run: bool = False,
    on_status: Optional[Callable[[str], None]] = None,
) -> dict:
    """Compacta arquivos/pasta num unico arquivo (.zip ou .7z)."""
    caminho = Path(caminho)
    arquivos = coletar_arquivos(caminho)

    if not arquivos:
        raise RuntimeError("Nenhum arquivo para compactar")

    total_antes = sum(f.stat().st_size for f in arquivos)

    if output is None:
        base = caminho if caminho.is_dir() else caminho.parent
        nome = caminho.name if caminho.is_dir() else caminho.stem
        ext = ".7z" if formato == "7z" else ".zip"
        output = base / f"{nome}{ext}"
    output = Path(output)

    if dry_run:
        return {
            "saida": output,
            "antes": total_antes,
            "depois": None,
            "poupanca": 0.0,
            "status": "simulado",
            "total": len(arquivos),
        }

    if on_status:
        on_status(f"Compactando {len(arquivos)} arquivo(s)...")

    if formato == "7z":
        _archivar_7z(caminho, arquivos, output)
    else:
        _archivar_zip(caminho, arquivos, output)

    depois = output.stat().st_size
    poupanca = (1 - depois / total_antes) * 100 if total_antes else 0

    return {
        "saida": output,
        "antes": total_antes,
        "depois": depois,
        "poupanca": poupanca,
        "status": "ok",
        "total": len(arquivos),
    }


def _raiz(caminho: Path, arquivos: list[Path]) -> Path:
    """Pasta base para calcular os nomes relativos dentro do archive."""
    if caminho.is_dir():
        return caminho
    return arquivos[0].parent


def _archivar_zip(caminho: Path, arquivos: list[Path], output: Path) -> None:
    raiz = _raiz(caminho, arquivos)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for f in arquivos:
            zf.write(f, f.relative_to(raiz))


def _archivar_7z(caminho: Path, arquivos: list[Path], output: Path) -> None:
    setenv = shutil.which("7z") or shutil.which("7za")
    if not setenv:
        raise RuntimeError("7z nao encontrado. Instale p7zip para usar --formato 7z.")
    raiz = _raiz(caminho, arquivos)
    args = [setenv, "a", "-t7z", "-mx=9", str(output)] + [str(f) for f in arquivos]
    out = subprocess.run(args, cwd=str(raiz), capture_output=True, text=True, check=False)
    if out.returncode != 0:
        raise RuntimeError((out.stderr or out.stdout or "7z falhou").strip())


def resumo(resultados: list[dict]) -> dict:
    """Totais de um lote de compressao."""
    antes = sum(r["antes"] for r in resultados)
    depois = sum(r["depois"] for r in resultados if r["depois"] is not None)
    ok = sum(1 for r in resultados if r["status"] == "ok")
    pulados = sum(1 for r in resultados if r["status"].startswith("ignorado"))
    sem_ganho = sum(1 for r in resultados if r["status"].startswith("sem ganho"))
    erros = sum(1 for r in resultados if r["status"].startswith("erro"))

    processados = [r for r in resultados if r["depois"] is not None]
    antes_proc = sum(r["antes"] for r in processados)
    depois_proc = sum(r["depois"] for r in processados)

    return {
        "antes": antes,
        "depois": depois,
        "poupanca": (1 - depois / antes) * 100 if antes else 0,
        "poupanca_processados": (1 - depois_proc / antes_proc) * 100 if antes_proc else 0,
        "ok": ok,
        "pulados": pulados,
        "sem_ganho": sem_ganho,
        "erros": erros,
        "total": len(resultados),
    }
