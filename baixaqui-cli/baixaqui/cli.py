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
    qual_info = QUALIDADES[qual]
    console.print(Panel(
        f"[bold]{qual_info['label']}[/bold] - {qual_info['desc']}\n"
        f"Destino: [cyan]{caminho}[/cyan]",
        title="Resumo do download",
        border_style="green",
    ))

    console.print()
    if not Confirm.ask("  [bold]Confirmar download?[/bold]", default=True):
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


def cmd_download(url: str, formato: str, output: Optional[str], qualidade: str):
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

    qual_info = QUALIDADES[qualidade]
    console.print(f"  URL:     [cyan]{url}[/cyan]")
    console.print(f"  Formato: [bold]{qual_info['label']}[/bold] - {qual_info['desc']}")
    console.print(f"  Destino: [dim]{pasta}[/dim]")
    console.print()

    try:
        arquivo = executar_download(url, qualidade, pasta)
    except Exception as e:
        mostrar_erro("Erro no download", e)
        sys.exit(1)

    mostrar_sucesso(arquivo)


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
def dl(url, formato, output):
    """Baixa um video/musica pela URL"""
    mapa = {"mp3": "1", "mp4": "2", "mp4hd": "3"}
    qual = mapa.get(formato, "2")
    cmd_download(url, formato, output, qual)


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


def main():
    try:
        cli()
    except KeyboardInterrupt:
        console.print("\n[yellow]Cancelado.[/yellow]")
        sys.exit(130)


if __name__ == "__main__":
    main()
