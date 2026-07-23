import sys
import time
from typing import Optional


def formatar_duracao(segundos: int) -> str:
    horas = segundos // 3600
    minutos = (segundos % 3600) // 60
    segs = segundos % 60
    if horas > 0:
        return f"{horas}:{minutos:02d}:{segs:02d}"
    return f"{minutos}:{segs:02d}"


def formatar_tamanho(bytes_val: Optional[int]) -> str:
    if not bytes_val:
        return "Tamanho desconhecido"
    mb = bytes_val / (1024 * 1024)
    if mb >= 1024:
        gb = mb / 1024
        return f"{gb:.1f} GB"
    return f"{mb:.1f} MB"


def formatar_velocidade(vel_str: str) -> str:
    if not vel_str:
        return ""
    return vel_str


def criar_barra(progresso: float, largura: int = 30) -> str:
    preenchido = int(largura * progresso / 100)
    vazio = largura - preenchido
    barra = "█" * preenchido + "░" * vazio
    return f"[{barra}] {progresso:.1f}%"


def eh_url(texto: str) -> bool:
    texto = texto.strip()
    return texto.startswith("http://") or texto.startswith("https://")


def limpar_tela():
    if sys.platform == "win32":
        import os
        os.system("cls")
    else:
        import os
        os.system("clear")


def spinner_animation(stop_event, texto: str = "Carregando"):
    chars = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
    i = 0
    while not stop_event.is_set():
        sys.stdout.write(f"\r  {chars[i % len(chars)]} {texto}...")
        sys.stdout.flush()
        i += 1
        time.sleep(0.1)
    sys.stdout.write(f"\r  ✓ {texto} pronto!     \n")
    sys.stdout.flush()
