from rich.text import Text

from . import __version__

LOGO = r"""
  ___              _           _     _
 | _ \___ __ _| |_ __ _| |__ | |__ (_)___
 |   / -_) _` |  _/ _` | '_ \| '_ \| / -_)
 |_|_\___\__,_|\__\__,_|_.__/|_.__/_|\___|
"""

TAGLINE = "Baixe videos e musicas de qualquer plataforma"

SEPARADOR = "[dim]" + "─" * 50 + "[/dim]"


def banner() -> Text:
    t = Text()
    t.append(LOGO.strip(), style="bold cyan")
    return t


def print_banner(console=None):
    if console is None:
        from rich.console import Console
        console = Console()
    console.print()
    console.print(banner(), justify="center")
    console.print(f"  [dim]{TAGLINE}[/dim]", justify="center")
    console.print(f"  [dim]v{__version__} | Windows / Linux / Mac[/dim]", justify="center")
    console.print()
