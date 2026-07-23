import sys
import threading
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn, DownloadColumn, TransferSpeedColumn, TimeRemainingColumn
from rich.prompt import Prompt, Confirm
from rich.text import Text
from rich import box

from .ascii_art import print_banner, BANNER_FULL, SEPARADOR
from .platforms import get_default_download_dir, check_yt_dlp, check_ffmpeg, get_so
from .core import analyze_url, download, QUALIDADES
from .utils import formatar_duracao, formatar_tamanho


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


def mostrar_info_video(info: dict):
    table = Table(show_header=False, box=box.ROUNDED, border_style="cyan", padding=(0, 1))
    table.add_column("Campo", style="bold")
    table.add_column("Valor")

    duracao = formatar_duracao(int(info["duracao"])) if info["duracao"] else "N/A"
    table.add_row("Titulo", info["titulo"])
    table.add_row("Autor", info.get("uploader", "Desconhecido"))
    table.add_row("Duracao", duracao)
    table.add_row("Plataforma", info.get("uploader", "Desconhecida"))

    console.print()
    console.print(table)


def modo_interativo():
    print_banner()
    verificar_dependencias()

    pasta_padrao = get_default_download_dir()

    console.print(f"  [dim]Pasta de downloads: {pasta_padrao}[/dim]")
    console.print(SEPARADOR)
    console.print()

    url = Prompt.ask("  [bold cyan]Cole a URL do video[/bold cyan]")
    if not url.strip():
        console.print("[red]URL invalida.[/red]")
        return

    console.print()
    with console.status("[bold cyan]Analisando URL...[/bold cyan]", spinner="dots"):
        try:
            info = analyze_url(url.strip())
        except Exception as e:
            console.print(f"\n[red]Erro ao analisar URL:[/red] {e}")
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

    while True:
        qual = Prompt.ask("  [bold]Formato[/bold]", choices=["1", "2", "3"], default="2")
        if qual in QUALIDADES:
            break
        console.print("[red]Opcao invalida. Digite 1, 2 ou 3.[/red]")

    console.print()
    console.print(f"  [dim]Pasta de destino: {pasta_padrao}[/dim]")
    caminho_str = Prompt.ask(
        "  [bold]Pasta de destino[/bold] (Enter para padrao)",
        default=str(pasta_padrao)
    )
    caminho = Path(caminho_str).expanduser()
    caminho.mkdir(parents=True, exist_ok=True)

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

    progresso_atual = [0.0]

    with Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}[/bold blue]"),
        BarColumn(bar_width=40, complete_style="bold green", finished_style="bold green"),
        TextColumn("[bold]{task.percentage:>5.1f}%[/bold]"),
        TextColumn("[cyan]{task.fields[velocidade]}[/cyan]"),
        TextColumn("[dim]{task.fields[eta]}[/dim]"),
        console=console,
    ) as progress:
        task = progress.add_task(
            "Baixando",
            total=100,
            velocidade="",
            eta="",
        )

        def on_progress(prog, _, vel):
            progresso_atual[0] = prog
            eta_str = ""
            progress.update(task, completed=prog, velocidade=vel, eta=eta_str)

        def on_status(status):
            progress.update(task, description=status)

        try:
            arquivo = download(
                url=url.strip(),
                qualidade=qual,
                output_dir=caminho,
                on_progress=on_progress,
                on_status=on_status,
            )
        except Exception as e:
            console.print(f"\n[red]Erro no download:[/red] {e}")
            return

    console.print()
    console.print(Panel(
        f"[bold green]Download concluido![/bold green]\n\n"
        f"Arquivo: [cyan]{arquivo.name}[/cyan]\n"
        f"Local:   [dim]{arquivo.parent}[/dim]",
        title="✅ Sucesso",
        border_style="green",
    ))
    console.print()


def cmd_info(url: str):
    print_banner()
    verificar_dependencias()

    console.print()
    with console.status("[bold cyan]Analisando URL...[/bold cyan]", spinner="dots"):
        try:
            info = analyze_url(url)
        except Exception as e:
            console.print(f"\n[red]Erro ao analisar URL:[/red] {e}")
            return

    mostrar_info_video(info)


def cmd_download(url: str, formato: str, output: Optional[str], qualidade: str):
    print_banner()
    verificar_dependencias()

    pasta = Path(output) if output else get_default_download_dir()
    pasta.mkdir(parents=True, exist_ok=True)

    console.print(f"  URL:    [cyan]{url}[/cyan]")
    console.print(f"  Formato: [bold]{QUALIDADES[qualidade]['label']}[/bold]")
    console.print(f"  Destino: [dim]{pasta}[/dim]")
    console.print()

    task_id = [None]
    progress_obj = [None]

    with Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}[/bold blue]"),
        BarColumn(bar_width=40, complete_style="bold green", finished_style="bold green"),
        TextColumn("[bold]{task.percentage:>5.1f}%[/bold]"),
        TextColumn("[cyan]{task.fields[velocidade]}[/cyan]"),
        TextColumn("[dim]{task.fields[eta]}[/dim]"),
        console=console,
    ) as progress:
        task = progress.add_task(
            "Baixando",
            total=100,
            velocidade="",
            eta="",
        )

        def on_progress(prog, _, vel):
            progress.update(task, completed=prog, velocidade=vel, eta="")

        def on_status(status):
            progress.update(task, description=status)

        try:
            arquivo = download(
                url=url,
                qualidade=qualidade,
                output_dir=pasta,
                on_progress=on_progress,
                on_status=on_status,
            )
        except Exception as e:
            console.print(f"\n[red]Erro no download:[/red] {e}")
            return

    console.print()
    console.print(Panel(
        f"[bold green]Download concluido![/bold green]\n\n"
        f"Arquivo: [cyan]{arquivo.name}[/cyan]\n"
        f"Local:   [dim]{arquivo.parent}[/dim]",
        title="✅ Sucesso",
        border_style="green",
    ))


@click.group()
@click.version_option(version="1.0.0", prog_name="BaixaAqui")
def cli():
    """BaixaAqui CLI - Baixe videos e musicas de qualquer plataforma."""
    pass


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
@click.option("-f", "--format", "formato", type=click.Choice(["mp3", "mp4", "mp4hd"]), default="mp4", help="Formato de saida")
@click.option("-o", "--output", "output", type=click.Path(), default=None, help="Pasta de destino")
def dl(url, formato, output):
    """Baixa um video/ musica pela URL"""
    mapa = {"mp3": "1", "mp4": "2", "mp4hd": "3"}
    qual = mapa.get(formato, "2")
    cmd_download(url, formato, output, qual)


@cli.command()
def check():
    """Verifica se as dependencias estao instaladas"""
    print_banner()
    console.print()

    yt_dlp_ok = check_yt_dlp()
    ffmpeg_ok = check_ffmpeg()
    so = get_so()

    table = Table(title="Dependencias", box=box.ROUNDED, border_style="cyan")
    table.add_column("Item", style="bold")
    table.add_column("Status")

    status_yt = "[green]✓ Instalado[/green]" if yt_dlp_ok else "[red]✗ Nao encontrado[/red]"
    status_ff = "[green]✓ Instalado[/green]" if ffmpeg_ok else "[yellow]✗ Nao encontrado (opcional)[/yellow]"

    table.add_row("yt-dlp", status_yt)
    table.add_row("ffmpeg", status_ff)
    table.add_row("Sistema Operacional", f"[bold]{so.upper()}[/bold]")

    console.print(table)
    console.print()


def main():
    args = sys.argv[1:]
    if not args:
        cli(["interactive"])
    else:
        cli()


if __name__ == "__main__":
    main()
