from rich.text import Text

VERSION = "1.0.0"

LOGO = r"""
  ___              _           _     _   
 | _ \___ __ _| |_ __ _| |__ | |__ (_)___
 |   / -_) _` |  _/ _` | '_ \| '_ \| / -_)
 |_|_\___\__,_|\__\__,_|_.__/|_.__/_|\___|
"""

TAGLINE = "Baixe videos e musicas de qualquer plataforma"

BANNER_SMALL = f"""[bold cyan]{LOGO.strip()}[/bold cyan]
[dim]{TAGLINE}[/dim]"""

BANNER_FULL = f"""[bold cyan]{LOGO.strip()}[/bold cyan]
[dim]{TAGLINE}[/dim]
[dim]v{VERSION} | Windows / Linux / Mac[/dim]"""

SEPARADOR = "[dim]" + "─" * 50 + "[/dim]"

def banner():
    t = Text()
    t.append(LOGO.strip(), style="bold cyan")
    return t

def print_banner():
    from rich.console import Console
    console = Console()
    console.print()
    console.print(banner(), justify="center")
    console.print(f"  [dim]{TAGLINE}[/dim]", justify="center")
    console.print(f"  [dim]v{VERSION} | Windows / Linux / Mac[/dim]", justify="center")
    console.print()
