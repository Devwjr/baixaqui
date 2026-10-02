from typing import Optional


def formatar_duracao(segundos: int) -> str:
    """125 -> '2:05' | 3725 -> '1:02:05'"""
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
        return f"{mb / 1024:.1f} GB"
    if mb >= 1:
        return f"{mb:.1f} MB"
    return f"{bytes_val / 1024:.0f} KB"


def eh_url(texto: str) -> bool:
    texto = texto.strip()
    return texto.startswith(("http://", "https://"))
