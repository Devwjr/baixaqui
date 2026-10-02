# BaixaAqui CLI

```
  ___              _           _     _   
 | _ \___ __ _| |_ __ _| |__ | |__ (_)___
 |   / -_) _` |  _/ _` | '_ \| '_ \| / -_)
 |_|_\___\__,_|\__\__,_|_.__/|_.__/_|\___|
```

CLI para baixar videos e musicas de qualquer plataforma online.
Windows, Linux e Mac.

---

## Instalacao

### Via pip (recomendado)

```bash
pip install baixaqui
```

### Via pipx (isolado)

```bash
pipx install baixaqui
```

### Desenvolvimento (source)

```bash
git clone https://github.com/Devwjr/baixaqui.git
cd baixaqui/baixaqui-cli
pip install -e .
```

## Requisitos

| Dependencia | Obrigatorio? | Instalacao |
|-------------|:------------:|------------|
| Python 3.9+ | Sim | [python.org](https://python.org) |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Sim | `pip install yt-dlp` |
| [ffmpeg](https://ffmpeg.org) | Recomendado | `apt install ffmpeg` / `brew install ffmpeg` / `winget install ffmpeg` |

Verifique se tudo esta instalado:

```bash
baixaqui check
```

---

## Uso

### Modo interativo

Basta rodar sem argumentos:

```bash
baixaqui
```

O assistente vai guiar voce passo a passo:

1. Cole a URL do video
2. Escolha o formato (MP3 / MP4 / MP4 HD)
3. Escolha a pasta de destino
4. Confirme e aguarde

### Download direto

```bash
# MP4 padrao
baixaqui dl https://www.youtube.com/watch?v=...

# MP3 (audio)
baixaqui dl https://www.youtube.com/watch?v=... -f mp3

# MP4 HD (melhor qualidade)
baixaqui dl https://www.youtube.com/watch?v=... -f mp4hd

# Pasta de destino especifica
baixaqui dl https://www.youtube.com/watch?v=... -o ~/Musicas
```

### Analisar URL

Mostra titulo, autor e duracao sem baixar:

```bash
baixaqui info https://www.youtube.com/watch?v=...
```

### Verificar dependencias

```bash
baixaqui check
```

### Como modulo Python

```bash
python -m baixaqui
python -m baixaqui info <url>
python -m baixaqui dl <url> -f mp3
```

---

## Comandos

| Comando | Descricao |
|---------|-----------|
| `baixaqui` | Abre o modo interativo completo |
| `baixaqui dl <url>` | Baixa um video/audio pela URL |
| `baixaqui info <url>` | Analisa a URL e mostra informacoes |
| `baixaqui check` | Verifica dependencias instaladas |
| `baixaqui --version` | Mostra a versao |
| `baixaqui --help` | Mostra ajuda |

### Opcoes do comando `dl`

| Opcao | Valores | Padrao | Descricao |
|-------|---------|--------|-----------|
| `-f`, `--format` | `mp3`, `mp4`, `mp4hd` | `mp4` | Formato de saida |
| `-o`, `--output` | caminho | Pasta de downloads do SO | Pasta de destino |

---

## Plataformas suportadas

O BaixaAqui CLI utiliza [yt-dlp](https://github.com/yt-dlp/yt-dlp) e funciona com praticamente qualquer site de video/audio:

- YouTube
- TikTok
- Instagram
- Twitter / X
- Facebook
- Reddit
- Vimeo
- Twitch
- E muitos outros

---

## Formatos de saida

| Formato | Descricao | Extensao |
|---------|-----------|----------|
| MP3 | Audio extraido (192kbps) | `.mp3` |
| MP4 | Video com audio (melhor qualidade disponivel) | `.mp4` |
| MP4 HD | Video com audio na melhor qualidade | `.mp4` |

---

## Estrutura do projeto

```
baixaqui-cli/
├── baixaqui/
│   ├── __init__.py        # Versao e metadata
│   ├── __main__.py        # Entry point (python -m baixaqui)
│   ├── ascii_art.py       # Logo ASCII e banners
│   ├── cli.py             # Comandos e interface CLI
│   ├── core.py            # Logica de download (yt-dlp)
│   ├── platforms.py       # Deteccao de SO e paths
│   └── utils.py           # Formatacao e helpers
├── tests/                 # Testes (pytest / unittest)
├── pyproject.toml
├── requirements.txt
├── setup.py
├── LICENSE
└── README.md
```

---

## Como funciona

```
 ┌──────────┐     ┌──────────┐     ┌──────────┐
 │   URL    │────▶│  yt-dlp  │────▶│ Arquivo  │
 └──────────┘     │  (core)  │     └──────────┘
                  └──────────┘
                       │
                  ┌────▼────┐
                  │ Progresso│
                  │ (barra)  │
                  └─────────┘
```

1. **Analise** - `yt-dlp --dump-json` extrai metadata do video
2. **Selecao** - Usuario escolhe formato e pasta de destino
3. **Download** - `yt-dlp` baixa o arquivo com progresso em tempo real
4. **Conversao** - `ffmpeg` converte para MP3 quando necessario

---

## Exemplos

```bash
# Baixar musica de um video do YouTube
baixaqui dl "https://www.youtube.com/watch?v=abc123" -f mp3

# Baixar video em HD
baixaqui dl "https://www.youtube.com/watch?v=abc123" -f mp4hd -o ~/Videos

# Ver informacoes antes de baixar
baixaqui info "https://www.tiktok.com/@user/video/123456"

# Verificar se tudo esta pronto
baixaqui check
```

---

## Solucao de problemas

### "yt-dlp nao encontrado"

```bash
pip install yt-dlp
```

### "ffmpeg nao encontrado"

Necessario para conversao de audio (MP3) e merge de videos:

```bash
# Ubuntu/Debian
sudo apt install ffmpeg

# macOS
brew install ffmpeg

# Windows
winget install ffmpeg
```

### Download muito lento

Tente usar uma VPN ou altere o player:

```bash
baixaqui dl <url> --format mp4
```

### "Requested format is not available"

O yt-dlp esta desatualizado ou o video nao tem o formato pedido:

```bash
pip install -U yt-dlp
baixaqui dl <url> -f mp4hd   # fallback: melhor formato disponivel
```

---

## Desenvolvimento

```bash
pip install -e ".[dev]"

# testes
pytest

# lint
ruff check baixaqui tests
```

---

## Licenca

MIT
