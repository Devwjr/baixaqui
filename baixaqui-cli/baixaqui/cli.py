import sys
from pathlib import Path
from typing import Optional, Union

import click
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.prompt import Confirm, Prompt
from rich.table import Table

from . import __version__
from .ascii_art import SEPARADOR, print_banner
from .bunkr import is_bunkr_album_url
from .compressor import (
    PRESETS_VIDEO,
    archivar,
    classificar,
    processar,
    resumo,
)
from .core import QUALIDADES, analyze_url, download
from .platforms import (
    check_ffmpeg,
    check_yt_dlp,
    get_default_download_dir,
    get_ffmpeg_path,
    get_runtime_js,
    get_so,
    get_yt_dlp_version,
)
from .utils import eh_url, formatar_duracao, formatar_tamanho

console = Console()


def verificar_dependencias():
    if not check_yt_dlp():
        console.print()
        console.print(Panel(
            "[bold red]yt-dlp nao encontrado![/bold red]\n\n"
            "[yellow]Instale com:[/yellow]\n"
            "  [cyan]pip install yt-dlp[/cyan]\n"
            "  ou baixe em: [link=https://github.com/yt-dlp/yt-dlp]https://github.com/yt-dlp/yt-dlp[/link]",
            title="⚠️  Dependencia faltando",
            border_style="red",
        ))
        sys.exit(1)

    if not check_ffmpeg():
        console.print()
        console.print(Panel(
            "[bold yellow]ffmpeg nao encontrado (opcional, mas recomendado)[/bold yellow]\n\n"
            "Necessario para conversao de audio (MP3) e merge de formatos.\n"
            "[yellow]Instale com:[/yellow]\n"
            "  [cyan]Ubuntu/Debian:[/cyan] sudo apt install ffmpeg\n"
            "  [cyan]Mac:[/cyan] brew install ffmpeg\n"
            "  [cyan]Windows:[/cyan] winget install ffmpeg",
            title="⚠️  Aviso",
            border_style="yellow",
        ))
        console.print()


def mostrar_erro(prefixo: str, erro: Union[Exception, str]):
    texto = str(erro).strip()
    # stderr do yt-dlp e gigante: fica so com a parte util
    linhas = [linha for linha in texto.splitlines() if linha.strip()]
    if len(linhas) > 6:
        texto = "\n".join(linhas[-6:])
    console.print(f"\n[red]{prefixo}:[/red] {texto}")


def mostrar_info_video(info: dict):
    table = Table(show_header=False, box=box.ROUNDED, border_style="cyan", padding=(0, 1))
    table.add_column("Campo", style="bold")
    table.add_column("Valor")

    if info.get("is_album"):
        table.add_row("Álbum", info["titulo"])
        table.add_row("Plataforma", info.get("plataforma", "Bunkr"))
        table.add_row("Arquivos", str(info.get("total_arquivos", 0)))
        tamanho = formatar_tamanho(info.get("total_tamanho"))
        if info.get("arquivos_com_tamanho", 0) != info.get("total_arquivos", 0):
            tamanho += f" (tamanho conhecido em {info.get('arquivos_com_tamanho', 0)} arquivos)"
        table.add_row("Espaço estimado", tamanho)
        console.print()
        console.print(table)
        return

    duracao = formatar_duracao(int(info["duracao"])) if info.get("duracao") else "N/A"
    table.add_row("Titulo", info["titulo"])
    table.add_row("Autor", info.get("uploader", "Desconhecido"))
    table.add_row("Duracao", duracao)
    table.add_row("Plataforma", info.get("plataforma", "Desconhecida"))
    table.add_row("Formatos", f"{len(info.get('formatos', []))} disponiveis")

    console.print()
    console.print(table)


def perguntar_url() -> Optional[str]:
    while True:
        url = Prompt.ask("  [bold cyan]Cole a URL do video[/bold cyan]").strip()
        if not url:
            console.print("[red]URL vazia. Tente novamente.[/red]")
            continue
        if not eh_url(url):
            console.print("[red]Isso nao parece uma URL (precisa comecar com http/https).[/red]")
            continue
        return url


def barra_progresso():
    """Barra de progresso compartilhada pelos downloads."""
    return Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}[/bold blue]"),
        BarColumn(bar_width=40, complete_style="bold green", finished_style="bold green"),
        TextColumn("[bold]{task.percentage:>5.1f}%[/bold]"),
        TextColumn("[cyan]{task.fields[velocidade]}[/cyan]"),
        TextColumn("[dim]{task.fields[eta]}[/dim]"),
        console=console,
    )


def executar_download(url: str, qualidade: str, pasta: Path) -> Path:
    """Roda o download com barra de progresso. Retorna o caminho do arquivo."""
    with barra_progresso() as progress:
        task = progress.add_task("Baixando", total=100, velocidade="", eta="")

        def on_progress(prog, vel, eta):
            progress.update(task, completed=prog, velocidade=vel, eta=eta)

        def on_status(status):
            progress.update(task, description=status)

        return download(
            url=url,
            qualidade=qualidade,
            output_dir=pasta,
            on_progress=on_progress,
            on_status=on_status,
        )


def mostrar_sucesso(arquivo: Path):
    if arquivo.is_dir():
        itens = [item for item in arquivo.iterdir() if item.is_file() and not item.name.endswith(".part")]
        tamanho = sum(item.stat().st_size for item in itens)
        console.print()
        console.print(Panel(
            f"[bold green]Álbum baixado![/bold green]\n\n"
            f"Arquivos: [cyan]{len(itens)}[/cyan]\n"
            f"Tamanho: [cyan]{formatar_tamanho(tamanho)}[/cyan]\n"
            f"Local:   [dim]{arquivo}[/dim]",
            title="✅ Sucesso",
            border_style="green",
        ))
        console.print()
        return

    console.print()
    console.print(Panel(
        f"[bold green]Download concluido![/bold green]\n\n"
        f"Arquivo: [cyan]{arquivo.name}[/cyan]\n"
        f"Tamanho: [cyan]{formatar_tamanho(_tamanho(arquivo))}[/cyan]\n"
        f"Local:   [dim]{arquivo.parent}[/dim]",
        title="✅ Sucesso",
        border_style="green",
    ))
    console.print()


def _tamanho(arquivo: Path) -> Optional[int]:
    try:
        return arquivo.stat().st_size
    except OSError:
        return None


def modo_interativo():
    print_banner(console)
    verificar_dependencias()

    pasta_padrao = get_default_download_dir()

    console.print(f"  [dim]Pasta de downloads: {pasta_padrao}[/dim]")
    console.print(SEPARADOR)
    console.print()

    url = perguntar_url()

    console.print()
    with console.status("[bold cyan]Analisando URL...[/bold cyan]", spinner="dots"):
        try:
            info = analyze_url(url)
        except Exception as e:
            mostrar_erro("Erro ao analisar URL", e)
            return

    mostrar_info_video(info)
    console.print(SEPARADOR)
    console.print()

    if info.get("is_album"):
        qual = "2"
        qual_info = {"label": "Arquivos originais", "desc": "Preserva o formato de cada item do álbum"}
    else:
        console.print("  [bold]Escolha o formato de saida:[/bold]\n")
        tabela_fmt = Table(show_header=False, box=None, padding=(0, 2))
        tabela_fmt.add_column("Num", style="bold cyan")
        tabela_fmt.add_column("Formato", style="bold")
        tabela_fmt.add_column("Descricao", style="dim")
        for key, val in QUALIDADES.items():
            tabela_fmt.add_row(f"  [{key}]", val["label"], val["desc"])
        console.print(tabela_fmt)
        console.print()
        qual = Prompt.ask("  [bold]Formato[/bold]", choices=list(QUALIDADES), default="2")
        qual_info = QUALIDADES[qual]

    console.print()
    console.print(f"  [dim]Pasta de destino: {pasta_padrao}[/dim]")
    caminho_str = Prompt.ask(
        "  [bold]Pasta de destino[/bold] (Enter para padrao)",
        default=str(pasta_padrao),
    )
    caminho = Path(caminho_str).expanduser()
    try:
        caminho.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        mostrar_erro("Nao deu pra criar a pasta", e)
        return

    console.print()
    console.print(Panel(
        f"[bold]{qual_info['label']}[/bold] - {qual_info['desc']}\n"
        f"Destino: [cyan]{caminho}[/cyan]",
        title="Resumo do download",
        border_style="green",
    ))

    console.print()
    if not Confirm.ask("  [bold]Confirmar download?[/bold]", default=not info.get("is_album")):
        console.print("[yellow]Cancelado.[/yellow]")
        return

    console.print()
    console.print(SEPARADOR)
    console.print()

    try:
        arquivo = executar_download(url, qual, caminho)
    except Exception as e:
        mostrar_erro("Erro no download", e)
        return

    mostrar_sucesso(arquivo)


def cmd_info(url: str):
    print_banner(console)
    verificar_dependencias()

    console.print()
    with console.status("[bold cyan]Analisando URL...[/bold cyan]", spinner="dots"):
        try:
            info = analyze_url(url)
        except Exception as e:
            mostrar_erro("Erro ao analisar URL", e)
            sys.exit(1)

    mostrar_info_video(info)
    console.print()


def cmd_download(url: str, formato: str, output: Optional[str], qualidade: str, confirmar: bool = False):
    print_banner(console)
    verificar_dependencias()

    if not eh_url(url):
        console.print("[red]URL invalida. Precisa comecar com http/https.[/red]")
        sys.exit(2)

    pasta = Path(output).expanduser() if output else get_default_download_dir()
    try:
        pasta.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        mostrar_erro("Nao deu pra criar a pasta", e)
        sys.exit(1)

    console.print(f"  URL:     [cyan]{url}[/cyan]")
    console.print(f"  Destino: [dim]{pasta}[/dim]")
    console.print()

    if is_bunkr_album_url(url):
        try:
            info = analyze_url(url)
        except Exception as e:
            mostrar_erro("Erro ao analisar álbum", e)
            sys.exit(1)
        console.print(f"  Álbum: [bold]{info['titulo']}[/bold]")
        console.print(f"  Arquivos: [cyan]{info['total_arquivos']}[/cyan]")
        console.print(f"  Espaço estimado: [cyan]{formatar_tamanho(info['total_tamanho'])}[/cyan]")
        console.print("  Formato: [bold]Original de cada arquivo[/bold]")
        console.print()
        if not confirmar:
            if not sys.stdin.isatty():
                console.print("[yellow]Álbum não iniciado. Rode novamente com --yes para confirmar o download completo.[/yellow]")
                sys.exit(2)
            if not Confirm.ask("  [bold]Baixar todos os arquivos deste álbum?[/bold]", default=False):
                console.print("[yellow]Cancelado.[/yellow]")
                return
    else:
        qual_info = QUALIDADES[qualidade]
        console.print(f"  Formato: [bold]{qual_info['label']}[/bold] - {qual_info['desc']}")
        console.print()

    try:
        arquivo = executar_download(url, qualidade, pasta)
    except Exception as e:
        mostrar_erro("Erro no download", e)
        sys.exit(1)

    mostrar_sucesso(arquivo)


def cmd_compress(caminho: str, preset: str, output: Optional[str],
                 codec: str, substituir: bool, min_kb: int,
                 dry_run: bool, modo: str, formato: str,
                 limpar: bool = False):
    """Comprime videos/audios (re-encodando) ou arquivos (zip/7z)."""
    print_banner(console)

    alvo = Path(caminho).expanduser()
    if not alvo.exists():
        console.print(f"[red]Nao encontrado:[/red] {alvo}")
        sys.exit(1)

    # Modo arquivo: tudo vira um .zip/.7z sem tocar no conteudo.
    if modo == "arquivo":
        destino = Path(output).expanduser() if output else None
        console.print(f"  Alvo:    [cyan]{alvo}[/cyan]")
        console.print(f"  Formato: [bold]{formato.upper()}[/bold]")
        console.print()
        try:
            with console.status("[bold cyan]Compactando...[/bold cyan]", spinner="dots"):
                res = archivar(alvo, destino, formato, dry_run)
        except Exception as e:
            mostrar_erro("Erro ao compactar", e)
            sys.exit(1)

        if dry_run:
            console.print(f"[yellow]Simulado:[/yellow] sairia em {res['saida']}")
            return

        console.print()
        console.print(Panel(
            f"[bold green]Compactado![/bold green]\n\n"
            f"Arquivos: [cyan]{res['total']}[/cyan]\n"
            f"Antes:    [cyan]{formatar_tamanho(res['antes'])}[/cyan]\n"
            f"Depois:   [cyan]{formatar_tamanho(res['depois'])}[/cyan]\n"
            f"Economia: [bold green]{res['poupanca']:.1f}%[/bold green]\n"
            f"Local:    [dim]{res['saida']}[/dim]",
            title="📦 Arquivo pronto",
            border_style="green",
        ))
        console.print()
        return

    # Modo midia: re-encode com ffmpeg.
    if not check_ffmpeg():
        console.print(Panel(
            "[bold red]ffmpeg nao encontrado![/bold red]\n\n"
            "Necessario para comprimir videos/audios.\n"
            "[yellow]Instale com:[/yellow]\n"
            "  [cyan]Ubuntu/Debian:[/cyan] sudo apt install ffmpeg\n"
            "  [cyan]Mac:[/cyan] brew install ffmpeg\n"
            "  [cyan]Windows:[/cyan] winget install ffmpeg",
            title="⚠️  Dependencia faltando",
            border_style="red",
        ))
        sys.exit(1)

    preset_info = PRESETS_VIDEO[preset]
    dest = Path(output).expanduser() if output else None

    console.print(f"  Alvo:     [cyan]{alvo}[/cyan]")
    console.print(f"  Preset:   [bold]{preset_info['label']}[/bold] - {preset_info['desc']}")
    console.print(f"  Codec:    [bold]{codec}[/bold]")
    console.print(f"  Destino:  [dim]{dest if dest else 'pasta original (sufixo _compressed)'}[/dim]")
    if substituir:
        console.print("  [bold yellow]Aviso:[/bold yellow] originais serao substituidos")
    if limpar:
        console.print("  [bold yellow]Aviso:[/bold yellow] originais serao apagados apos comprimir")
    if dry_run:
        console.print("  [bold yellow]Modo simulado[/bold yellow] (nao vai gravar nada)")
    console.print()

    resultados: list = []

    with barra_progresso() as progress:
        task = progress.add_task("Comprimindo", total=100, velocidade="", eta="")

        def on_progress(pct, status):
            progress.update(task, completed=pct, velocidade="", eta="", description=status)

        def on_status(status):
            progress.update(task, description=status)

        def on_item(i, total, nome):
            progress.update(task, description=f"[{i}/{total}] {nome}", completed=0)

        try:
            resultados = processar(
                alvo, preset, codec, dest, substituir, min_kb, dry_run, limpar,
                on_progress, on_status, on_item,
            )
        except Exception as e:
            mostrar_erro("Erro na compressao", e)
            sys.exit(1)

    if dry_run:
        console.print()
        console.print("[yellow]Simulado - nenhum arquivo alterado:[/yellow]")
        for r in resultados:
            console.print(f"  • {r['arquivo'].name} [dim]({classificar(r['arquivo'])})[/dim]")
        console.print()
        return

    if not resultados:
        console.print("[yellow]Nenhum arquivo encontrado.[/yellow]")
        return

    # Tabela detalhada por arquivo.
    table = Table(box=box.ROUNDED, border_style="cyan", show_lines=False)
    table.add_column("Arquivo", style="bold", overflow="fold")
    table.add_column("Tipo", style="dim")
    table.add_column("Antes", justify="right")
    table.add_column("Depois", justify="right")
    table.add_column("Economia", justify="right")

    for r in resultados:
        nome = r["arquivo"].name
        antes = formatar_tamanho(r["antes"])
        if r["depois"] is not None:
            depois = formatar_tamanho(r["depois"])
            eco = f"[bold green]{r['poupanca']:.1f}%[/bold green]"
        elif r["status"] == "ok":
            depois, eco = "-", "-"
        else:
            depois, eco = "-", f"[dim]{r['status']}[/dim]"
        table.add_row(nome, r["tipo"], antes, depois, eco)

    console.print()
    console.print(table)

    tot = resumo(resultados)
    console.print()
    console.print(Panel(
        f"Arquivos:  [cyan]{tot['total']}[/cyan] "
        f"([green]{tot['ok']} comprimidos[/green], "
        f"[yellow]{tot['sem_ganho']} sem ganho[/yellow], "
        f"[dim]{tot['pulados']} pulados[/dim], "
        f"[red]{tot['erros']} erros[/red])\n"
        f"Antes:     [cyan]{formatar_tamanho(tot['antes'])}[/cyan]\n"
        f"Depois:    [cyan]{formatar_tamanho(tot['depois'])}[/cyan]\n"
        f"Economia:  [bold green]{tot['poupanca']:.1f}%[/bold green]",
        title="✅ Resumo da compressao",
        border_style="green",
    ))
    console.print()


@click.group(invoke_without_command=True)
@click.version_option(version=__version__, prog_name="BaixaAqui")
@click.pass_context
def cli(ctx):
    """BaixaAqui CLI - Baixe videos e musicas de qualquer plataforma."""
    if ctx.invoked_subcommand is None:
        modo_interativo()


@cli.command()
def interactive():
    """Modo interativo completo"""
    modo_interativo()


@cli.command()
@click.argument("url")
def info(url):
    """Analisa uma URL e mostra informacoes do video"""
    cmd_info(url)


@cli.command()
@click.argument("url")
@click.option(
    "-f", "--format", "formato",
    type=click.Choice(["mp3", "mp4", "mp4hd"]),
    default="mp4",
    help="Formato de saida",
)
@click.option("-o", "--output", "output", type=click.Path(), default=None, help="Pasta de destino")
@click.option("-y", "--yes", "confirmar", is_flag=True, help="Confirma o download completo de um álbum")
def dl(url, formato, output, confirmar):
    """Baixa um video/musica pela URL"""
    mapa = {"mp3": "1", "mp4": "2", "mp4hd": "3"}
    qual = mapa.get(formato, "2")
    cmd_download(url, formato, output, qual, confirmar)


@cli.command()
def check():
    """Verifica se as dependencias estao instaladas"""
    print_banner(console)
    console.print()

    yt_dlp_ok = check_yt_dlp()
    ffmpeg_ok = check_ffmpeg()

    table = Table(title="Dependencias", box=box.ROUNDED, border_style="cyan")
    table.add_column("Item", style="bold")
    table.add_column("Status")

    status_yt = f"[green]✓ {get_yt_dlp_version()}[/green]" if yt_dlp_ok else "[red]✗ Nao encontrado[/red]"
    status_ff = f"[green]✓ {get_ffmpeg_path()}[/green]" if ffmpeg_ok else "[yellow]✗ Nao encontrado (opcional)[/yellow]"
    runtime = get_runtime_js()
    if runtime == "deno":
        status_js = "[green]✓ deno[/green]"
    elif runtime == "node":
        status_js = "[yellow]✓ node (yt-dlp sozinho so usa deno)[/yellow]"
    else:
        status_js = "[yellow]✗ nenhum (yt-dlp pede deno/node)[/yellow]"

    table.add_row("yt-dlp", status_yt)
    table.add_row("ffmpeg", status_ff)
    table.add_row("Runtime JS", status_js)
    table.add_row("Python", f"[bold]{sys.version.split()[0]}[/bold]")
    table.add_row("BaixaAqui", f"[bold]v{__version__}[/bold]")
    table.add_row("Sistema Operacional", f"[bold]{get_so().upper()}[/bold]")

    console.print(table)
    console.print()

    if not yt_dlp_ok:
        sys.exit(1)


@cli.command()
@click.argument("caminho", type=click.Path())
@click.option(
    "-p", "--preset", "preset",
    type=click.Choice(list(PRESETS_VIDEO)),
    default="balanceado",
    help="Nivel de compressao da midia",
)
@click.option("-o", "--output", "output", type=click.Path(), default=None, help="Pasta de destino")
@click.option(
    "-c", "--codec", "codec",
    type=click.Choice(["h264", "h265"]),
    default="h264",
    help="Codec de video (h265 comprime mais)",
)
@click.option("--substituir", is_flag=True, help="Substitui os arquivos originais")
@click.option("--min-kb", "min_kb", type=int, default=0, help="Ignora arquivos menores que N KB")
@click.option("--sim", "dry_run", is_flag=True, help="Mostra o que faria sem alterar nada")
@click.option("--limpar", is_flag=True, help="Apaga o original apos comprimir com sucesso")
@click.option(
    "-m", "--modo", "modo",
    type=click.Choice(["midia", "arquivo"]),
    default="midia",
    help="midia=reencoda video/audio | arquivo=gera .zip/.7z",
)
@click.option(
    "--formato", "formato",
    type=click.Choice(["zip", "7z"]),
    default="zip",
    help="Formato do archive (modo arquivo)",
)
def compress(caminho, preset, output, codec, substituir, min_kb, dry_run, modo, formato, limpar):
    """Comprime videos/audios baixados ou empacota tudo em zip/7z"""
    cmd_compress(caminho, preset, output, codec, substituir, min_kb, dry_run, modo, formato, limpar)


def main():
    try:
        cli()
    except KeyboardInterrupt:
        console.print("\n[yellow]Cancelado.[/yellow]")
        sys.exit(130)


if __name__ == "__main__":
    main()
