#!/usr/bin/env python3
"""Pipeline: baixa um album do Bunkr, comprime e apaga os originais.

Uso:
    python3 pipeline_albums.py <url> [<url> ...] [--preset balanceado] [--sem-limpar]

Fluxo por album (respeitando a ordem escolhida: um por vez):
    1. baixa todos os arquivos do album (retomavel - pula os que ja existem)
    2. comprime a pasta com ffmpeg
    3. apaga os originais SOGRA depois de compressao com sucesso
    4. reporta economia de espaco

Se qualquer etapa falhar, o album e pulado e o proximo e tentado.
"""

import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).parent / "baixaqui-cli"))

from baixaqui.bunkr import (  # noqa: E402
    USER_AGENT,
    _nome_seguro,
    _url_assinada,
    analisar_album_bunkrsearch,
    baixar_album,
)
from baixaqui.compressor import PRESETS_VIDEO, processar, resumo  # noqa: E402
from baixaqui.utils import formatar_tamanho  # noqa: E402

PASTA_BASE = Path(__file__).parent / "downloads"


def host_saudavel(info: dict) -> tuple[str, bool]:
    """Probe rapido: assina o 1o arquivo e testa o host de midia.

    Evita horas de backoff quando um node do CDN esta fora do ar
    (ex.: pc9.scdn.st devolvendo 403 para todo mundo).
    Retorna (host, saudavel). Erros estranhos sao considerados sadio
    para nao pular album sem motivo.
    """
    if not info.get("arquivos"):
        return ("", True)
    arquivo = info["arquivos"][0]
    try:
        url, _tipo = _url_assinada(arquivo.pagina)
    except Exception as e:
        log(f"  probe: nao conseguiu assinar ({e}) - seguindo normalmente")
        return ("", True)
    host = urlparse(url).netloc
    req = Request(url, headers={
        "User-Agent": USER_AGENT,
        "Referer": arquivo.pagina,
        "Range": "bytes=0-1023",
    })
    try:
        with urlopen(req, timeout=25) as r:
            return (host, r.status in (200, 206))
    except Exception as e:
        texto = str(e)
        if any(c in texto for c in ("403", "503", "429")):
            return (host, False)
        log(f"  probe: erro incomum ({texto}) - seguindo normalmente")
        return (host, True)


def espaco_livre_gb(pasta: Path) -> float:
    alvo = pasta if pasta.exists() else pasta.parent
    return shutil.disk_usage(alvo).free / 1024**3


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def etapa_baixar(url: str, destino: Path) -> tuple[dict, Path, str | None]:
    """Analisa, faz o probe do host e baixa.

    Retorna (info, pasta, erro_parcial). erro_parcial e None quando
    todos os arquivos baixaram; caso contrario descreve a falha mas a
    pasta pode conter arquivos validos (download parcial).
    """
    info = analisar_album_bunkrsearch(url)
    titulo = info["titulo"]
    log(f"Album: {titulo} | {info['total_arquivos']} arquivos | "
        f"{formatar_tamanho(info['total_tamanho'])}")

    host, saudavel = host_saudavel(info)
    if host:
        if saudavel:
            log(f"Host de midia: {host} - saudavel")
        else:
            log(f"Host de midia: {host} FORA DO AR (403/503). "
                f"Album pulado - retry quando o node voltar.")
            return (info, destino / _nome_seguro(titulo), "host-fora-do-ar")
    if not saudavel:
        return (info, destino / _nome_seguro(titulo), "host-fora-do-ar")

    def on_status(s):
        log(f"  {s}")

    def on_progress(pct, vel, eta):
        # log discreto: so quando cruza marcos de 25%
        pass

    try:
        pasta = baixar_album(info, destino, on_progress, on_status)
        return (info, pasta, None)
    except Exception as e:
        # download parcial: a pasta ja foi criada e pode ter arquivos bons
        pasta = destino / _nome_seguro(titulo)
        existentes = len([f for f in pasta.glob("*") if f.is_file()]) if pasta.exists() else 0
        if existentes:
            log(f"  download PARCIAL: {existentes} arquivo(s) ok, resto falhou")
            return (info, pasta, str(e))
        return (info, pasta, str(e))


def etapa_comprimir(pasta: Path, preset: str, limpar: bool) -> dict:
    resultados = processar(
        pasta,
        preset=preset,
        codec="h264",
        limpar=limpar,
        on_status=lambda s: log(f"  {s}"),
        on_item=lambda i, n, nome: log(f"  [{i}/{n}] {nome}"),
    )
    return resumo(resultados)


def processar_album(url: str, preset: str, limpar: bool) -> bool:
    log("=" * 70)
    log(f"URL: {url}")
    log(f"Espaco livre antes: {espaco_livre_gb(PASTA_BASE):.1f} GB")

    try:
        info, pasta, erro = etapa_baixar(url, PASTA_BASE)
    except Exception as e:
        log(f"FALHA no download: {e}")
        return False

    if erro == "host-fora-do-ar":
        return False
    if erro:
        tem_arquivos = pasta.exists() and any(f.is_file() for f in pasta.glob("*"))
        if not tem_arquivos:
            log(f"FALHA no download: {erro}")
            return False
        log(f"Continuando com download parcial ({erro})")

    log(f"Download ok: {pasta}")
    tamanho = sum(f.stat().st_size for f in pasta.rglob("*") if f.is_file())
    log(f"Tamanho baixado: {formatar_tamanho(tamanho)} | "
        f"livre: {espaco_livre_gb(PASTA_BASE):.1f} GB")

    try:
        tot = etapa_comprimir(pasta, preset, limpar)
    except Exception as e:
        log(f"FALHA na compressao: {e}")
        return False

    log(f"Comprimidos: {tot['ok']} | sem ganho: {tot['sem_ganho']} | "
        f"erros: {tot['erros']} | pulados: {tot['pulados']}")
    log(f"Antes: {formatar_tamanho(tot['antes'])} -> Depois: "
        f"{formatar_tamanho(tot['depois'])} | Economia: {tot['poupanca']:.1f}%")
    log(f"Espaco livre depois: {espaco_livre_gb(PASTA_BASE):.1f} GB")
    return tot["erros"] == 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Baixa, comprime e limpa albums do Bunkr")
    parser.add_argument("urls", nargs="+", help="URLs dos albums")
    parser.add_argument("-p", "--preset", default="balanceado",
                        choices=list(PRESETS_VIDEO))
    parser.add_argument("--sem-limpar", action="store_true",
                        help="Mantem os arquivos originais")
    args = parser.parse_args()

    if not shutil.which("ffmpeg"):
        log("ffmpeg nao encontrado")
        return 1

    PASTA_BASE.mkdir(parents=True, exist_ok=True)

    ok, falhas = [], []
    for url in args.urls:
        minimo_gb = 5.0
        if espaco_livre_gb(PASTA_BASE) < minimo_gb:
            log(f"Espaco insuficiente ({espaco_livre_gb(PASTA_BASE):.1f} GB < "
                f"{minimo_gb} GB). Abortando.")
            falhas.append(url)
            break

        if processar_album(url, args.preset, not args.sem_limpar):
            ok.append(url)
        else:
            falhas.append(url)
            # rate-limit: espera antes do proximo album
            if falhas:
                log("Aguardando 90s antes do proximo album (cooldown)...")
                time.sleep(90)

    log("=" * 70)
    log(f"CONCLUIDO: {len(ok)} ok, {len(falhas)} falha")
    for u in ok:
        log(f"  OK    {u}")
    for u in falhas:
        log(f"  FALHA {u}")
    return 0 if not falhas else 1


if __name__ == "__main__":
    sys.exit(main())
