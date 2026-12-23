"""Album support for Bunkr's public /a/ pages."""

import html
import json
import mimetypes
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse
from urllib.request import Request, urlopen

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0 Safari/537.36"
)
DOMINIOS = {"bunkr.cr", "bunkr.site"}
BUNKRSEARCH_HOST = "bunkrsearch.com"
TAMANHO_RE = re.compile(r"([\d.,]+)\s*(B|KB|MB|GB|TB)\b", re.IGNORECASE)

# Throttle global: o CDN do Bunkr bloqueia por IP quando many requisicoes chegam
# em rajada (403 "forbidden" apos ~60 pedidos com 4 workers). Espacamos os
# pedidos para manter uma taxa constante e evitar o rate-limit.
_INTERVALO_MINIMO = float(__import__("os").environ.get("BAIXAQUI_THROTTLE", "1.5"))
_ultimo_pedido = [0.0]
_trava_throttle = threading.Lock()


def _esperar_throttle() -> None:
    """Garante um intervalo minimo entre requisicoes ao servidor."""
    if _INTERVALO_MINIMO <= 0:
        return
    with _trava_throttle:
        espera = _ultimo_pedido[0] + _INTERVALO_MINIMO - time.monotonic()
        if espera > 0:
            time.sleep(espera)
        _ultimo_pedido[0] = time.monotonic()


def _eh_rate_limit(exc: Exception) -> bool:
    """403/503/429 do CDN indicam bloqueio temporario, nao erro definitivo."""
    texto = str(exc)
    return any(codigo in texto for codigo in ("403", "503", "429", "Forbidden", "Service Unavailable", "Too Many"))


@dataclass
class ArquivoAlbum:
    nome: str
    pagina: str
    tamanho: int | None


def is_bunkr_album_url(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    return host in DOMINIOS and re.fullmatch(r"/a/[^/]+/?", parsed.path) is not None


def is_bunkrsearch_album_url(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    return host == BUNKRSEARCH_HOST and re.fullmatch(r"/albums/[^/]+/?", parsed.path) is not None


def _pedir(url: str, referer: str | None = None) -> tuple[bytes, str]:
    _esperar_throttle()
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/json,*/*"}
    if referer:
        headers["Referer"] = referer
    request = Request(url, headers=headers)
    try:
        with urlopen(request, timeout=30) as response:
            final = response.geturl()
            host = (urlparse(final).hostname or "").lower()
            if host not in DOMINIOS and not host.endswith(".cdn.cr") and host not in {"glb-apisign.cdn.cr", "dl.bunkr.cr"} and host != BUNKRSEARCH_HOST:
                raise RuntimeError(f"Redirecionamento inesperado do Bunkr: {host}")
            return response.read(), final
    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError(f"Falha ao acessar {url}: {exc}") from exc


class _ParserAlbum(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.titulo = ""
        self.descricao = ""
        self.paginas = {1}
        self.arquivos: list[dict] = []
        self._arquivo: dict | None = None
        self._div_depth = 0
        self._card_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "meta":
            if a.get("property") == "og:title":
                self.titulo = a.get("content") or self.titulo
            elif a.get("property") == "og:description":
                self.descricao = a.get("content") or self.descricao
        if tag == "a":
            match = re.search(r"[?&]page=(\d+)", a.get("href") or "")
            if match:
                self.paginas.add(int(match.group(1)))
        if tag == "div":
            self._div_depth += 1
            if self._arquivo is None and "theItem" in (a.get("class") or "").split():
                self._arquivo = {"nome": a.get("title") or "", "pagina": "", "texto": ""}
                self._card_depth = self._div_depth
        if self._arquivo is not None and tag == "a":
            href = a.get("href") or ""
            if href.startswith("/f/"):
                self._arquivo["pagina"] = href

    def handle_data(self, data: str) -> None:
        if self._arquivo is not None:
            self._arquivo["texto"] += " " + data

    def handle_endtag(self, tag: str) -> None:
        if tag != "div" or self._div_depth <= 0:
            return
        if self._arquivo is not None and self._div_depth == self._card_depth:
            self.arquivos.append(self._arquivo)
            self._arquivo = None
        self._div_depth -= 1


def _tamanho_card(texto: str) -> int | None:
    matches = TAMANHO_RE.findall(html.unescape(texto))
    if not matches:
        return None
    numero, unidade = matches[0]
    valor = float(numero.replace(",", ""))
    fator = {"B": 0, "KB": 1, "MB": 2, "GB": 3, "TB": 4}[unidade.upper()]
    # Os tamanhos exibidos pelo Bunkr usam unidades binárias (ex.: 115.79 MB
    # corresponde a aproximadamente 121 MB em bytes).
    return int(valor * 1024**fator)


def analisar_album(url: str) -> dict:
    if not is_bunkr_album_url(url):
        raise RuntimeError("URL de álbum Bunkr inválida")
    conteudo, url_final = _pedir(url)
    parser = _ParserAlbum()
    parser.feed(conteudo.decode("utf-8", "replace"))
    todos = list(parser.arquivos)
    for pagina in range(2, max(parser.paginas) + 1):
        conteudo_pagina, _ = _pedir(urljoin(url_final, f"?page={pagina}"), referer=url_final)
        secundario = _ParserAlbum()
        secundario.feed(conteudo_pagina.decode("utf-8", "replace"))
        todos.extend(secundario.arquivos)

    arquivos: list[ArquivoAlbum] = []
    vistos: set[str] = set()
    for item in todos:
        caminho = item["pagina"]
        if not caminho or caminho in vistos:
            continue
        vistos.add(caminho)
        nome = item["nome"].strip() or caminho.rsplit("/", 1)[-1]
        arquivos.append(ArquivoAlbum(nome, urljoin(url_final, caminho), _tamanho_card(item["texto"])))

    if not arquivos:
        raise RuntimeError("Nenhum arquivo encontrado no álbum Bunkr")
    quantidade = None
    match = re.search(r"(\d+)\s+files?", parser.descricao, re.IGNORECASE)
    if match:
        quantidade = int(match.group(1))
    return {
        "titulo": parser.titulo or "Álbum Bunkr",
        "url_original": url_final,
        "plataforma": "Bunkr",
        "is_album": True,
        "arquivos": arquivos,
        "total_arquivos": len(arquivos),
        "total_declarado": quantidade,
        "total_tamanho": sum(a.tamanho or 0 for a in arquivos),
        "arquivos_com_tamanho": sum(a.tamanho is not None for a in arquivos),
        "duracao": 0,
        "uploader": "Bunkr",
        "formatos": [],
    }


def analisar_album_bunkrsearch(url: str) -> dict:
    if not is_bunkrsearch_album_url(url):
        raise RuntimeError("URL de álbum Bunkr Search inválida")
    conteudo, url_final = _pedir(url)
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", conteudo.decode("utf-8", "replace"), re.DOTALL)
    files: list[dict] = []
    for s in scripts:
        if "downloadUrl" in s and "externalId" in s:
            try:
                data = json.loads(s)
                files = data.get("data", [])
                break
            except json.JSONDecodeError:
                m = re.search(r'"data"\s*:\s*(\[.*?\])\s*\}', s, re.DOTALL)
                if m:
                    files = json.loads(m.group(1))
                    break
    if not files:
        raise RuntimeError("Nenhum arquivo encontrado no álbum Bunkr Search")
    arquivos: list[ArquivoAlbum] = []
    vistos: set[str] = set()
    for f in files:
        ext_id = f.get("externalId")
        if not ext_id or ext_id in vistos:
            continue
        vistos.add(ext_id)
        nome = f.get("name") or ext_id
        tamanho = f.get("byteSize")
        try:
            tamanho = int(tamanho) if tamanho is not None else None
        except (TypeError, ValueError):
            tamanho = None
        arquivos.append(ArquivoAlbum(nome, f"https://bunkr.cr/f/{ext_id}", tamanho))
    if not arquivos:
        raise RuntimeError("Nenhum arquivo valido encontrado no álbum Bunkr Search")
    titulo_match = re.search(r"<title>([^<]+)</title>", conteudo.decode("utf-8", "replace"))
    titulo = titulo_match.group(1).strip() if titulo_match else "Álbum Bunkr Search"
    if " | " in titulo:
        titulo = titulo.split(" | ")[0].strip()
    return {
        "titulo": titulo,
        "url_original": url_final,
        "plataforma": "Bunkr Search",
        "is_album": True,
        "arquivos": arquivos,
        "total_arquivos": len(arquivos),
        "total_declarado": None,
        "total_tamanho": sum(a.tamanho or 0 for a in arquivos),
        "arquivos_com_tamanho": sum(a.tamanho is not None for a in arquivos),
        "duracao": 0,
        "uploader": "Bunkr Search",
        "formatos": [],
    }


def _variavel_js(pagina: str, nome: str) -> str:
    match = re.search(rf"var\s+{re.escape(nome)}\s*=\s*(\"(?:\\.|[^\"\\])*\")\s*;", pagina)
    if not match:
        raise RuntimeError(f"A página do arquivo não contém {nome}")
    return json.loads(match.group(1))


def _url_assinada(pagina_url: str) -> tuple[str, str]:
    conteudo, _ = _pedir(pagina_url)
    pagina = conteudo.decode("utf-8", "replace")
    try:
        origem = _variavel_js(pagina, "jsCDN")
    except RuntimeError:
        # Newer Bunkr pages expose a download page/API instead of jsCDN.
        link = re.search(r'href=["\'](https://dl\.bunkr\.cr/file/\d+)["\']', pagina)
        if not link:
            raise RuntimeError("A página do arquivo não contém jsCDN nem link de download")
        download_page = link.group(1)
        html_download, _ = _pedir(download_page, referer=pagina_url)
        html_text = html_download.decode("utf-8", "replace")
        file_id = re.search(r'id=["\']download-btn["\'][^>]*data-id=["\'](\d+)', html_text)
        if not file_id:
            raise RuntimeError("A página de download do Bunkr não contém o identificador do arquivo")
        api_url = urljoin(download_page, "/api/_001_v2")
        parsed_download = urlparse(download_page)
        request = Request(
            api_url,
            data=json.dumps({"id": file_id.group(1)}).encode("utf-8"),
            headers={
                "User-Agent": USER_AGENT,
                "Referer": download_page,
                "Origin": f"{parsed_download.scheme}://{parsed_download.netloc}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urlopen(request, timeout=30) as response:
                meta = json.loads(response.read())
        except Exception as exc:
            raise RuntimeError(f"Falha ao obter os dados de download do Bunkr: {exc}") from exc
        try:
            original = str(meta.get("original") or "")
            raw = urlparse(str(meta["mediafiles"]) + str(meta["path"]))
            query = dict(parse_qsl(raw.query))
            if original:
                query["n"] = original
            resposta, _ = _pedir(
                "https://glb-apisign.cdn.cr/sign?" + urlencode({"path": raw.path}),
                referer=download_page,
            )
            assinatura = json.loads(resposta)
            query.update({"token": assinatura["token"], "ex": str(assinatura["ex"])})
            url = urlunparse(raw._replace(query=urlencode(query)))
            tipo = mimetypes.guess_type(original or raw.path)[0] or "application/octet-stream"
            return url, tipo
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError("O Bunkr não retornou a assinatura do arquivo") from exc
    try:
        tipo = _variavel_js(pagina, "jsType")
    except RuntimeError:
        tipo = mimetypes.guess_type(urlparse(origem).path)[0] or "application/octet-stream"
    assinador = _variavel_js(pagina, "signUrl")
    caminho = urlparse(origem).path
    resposta, _ = _pedir(assinador + "?" + urlencode({"path": caminho}), referer=pagina_url)
    try:
        dados = json.loads(resposta)
        token, expiracao = dados["token"], dados["ex"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise RuntimeError("O Bunkr não retornou a assinatura do arquivo") from exc
    parsed = urlparse(origem)
    query = dict(parse_qsl(parsed.query))
    query.update({"token": token, "ex": str(expiracao)})
    return urlunparse(parsed._replace(query=urlencode(query))), tipo


def _nome_seguro(nome: str) -> str:
    nome = Path(nome).name
    nome = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", nome).strip(" .")
    return nome or "arquivo-bunkr"


def _alvo_unico(pasta: Path, arquivo: ArquivoAlbum, reservados: set[Path]) -> Path:
    alvo = pasta / _nome_seguro(arquivo.nome)
    slug = urlparse(arquivo.pagina).path.rsplit("/", 1)[-1]
    for tentativa in range(1000):
        sufixo = "" if tentativa == 0 else f"_{slug}" if tentativa == 1 else f"_{slug}_{tentativa}"
        candidato = alvo if not sufixo else alvo.with_name(f"{alvo.stem}{sufixo}{alvo.suffix}")
        if candidato in reservados:
            continue
        if not candidato.exists():
            reservados.add(candidato)
            return candidato
        if arquivo.tamanho is None or _tamanho_compativel(candidato.stat().st_size, arquivo.tamanho):
            reservados.add(candidato)
            return candidato
    raise RuntimeError(f"Não foi possível criar um nome único para {arquivo.nome}")


def _tamanho_compativel(atual: int, esperado: int) -> bool:
    return abs(atual - esperado) <= max(1024 * 1024, int(esperado * 0.01))


def baixar_album(
    info: dict,
    output_dir: Path,
    on_progress=None,
    on_status=None,
) -> Path:
    album_dir = output_dir / _nome_seguro(info["titulo"])
    album_dir.mkdir(parents=True, exist_ok=True)
    total = len(info["arquivos"])
    reservados: set[Path] = set()
    alvos = [_alvo_unico(album_dir, arquivo, reservados) for arquivo in info["arquivos"]]
    trava = threading.Lock()
    progresso_arquivos = [0.0] * total

    def atualizar_progresso(indice: int, percentual: float, velocidade: str, eta: str) -> None:
        if not on_progress:
            return
        with trava:
            progresso_arquivos[indice] = max(progresso_arquivos[indice], percentual)
            geral = sum(progresso_arquivos) / total if total else 100.0
        on_progress(geral, velocidade, eta)

    def baixar_um(indice: int, arquivo: ArquivoAlbum, alvo: Path) -> None:
        numero = indice + 1
        if alvo.exists() and (arquivo.tamanho is None or _tamanho_compativel(alvo.stat().st_size, arquivo.tamanho)):
            if on_status:
                on_status(f"Já existe ({numero}/{total}): {alvo.name}")
            return
        temporario = alvo.with_name(alvo.name + ".part")
        ultimo_erro: Exception | None = None
        for tentativa in range(6):
          try:
            url, _tipo = _url_assinada(arquivo.pagina)
            request = Request(url, headers={"User-Agent": USER_AGENT, "Referer": arquivo.pagina})
            with urlopen(request, timeout=None) as resposta:
                tamanho = int(resposta.headers.get("Content-Length") or arquivo.tamanho or 0)
                baixado = 0
                inicio = time.monotonic()
                if on_status:
                    on_status(f"Baixando {numero}/{total}: {alvo.name}")
                atualizar_progresso(indice, 0.0, "", "")
                with temporario.open("wb") as saida:
                    while True:
                        bloco = resposta.read(1024 * 1024)
                        if not bloco:
                            break
                        saida.write(bloco)
                        baixado += len(bloco)
                        if on_progress and tamanho:
                            decorrido = max(time.monotonic() - inicio, 0.001)
                            velocidade = baixado / decorrido
                            eta_s = max(0, int((tamanho - baixado) / velocidade)) if velocidade else 0
                            eta = f"{eta_s // 60}:{eta_s % 60:02d}"
                            atualizar_progresso(
                                indice,
                                min(100.0, 100.0 * baixado / tamanho),
                                f"{velocidade / 1024**2:.1f}MiB/s",
                                eta,
                            )
            temporario.replace(alvo)
            return
          except Exception as exc:
            temporario.unlink(missing_ok=True)
            ultimo_erro = exc
            if tentativa < 5:
                # Rate-limit do CDN pede espera bem maior que um erro comum.
                base = 20 if _eh_rate_limit(exc) else 2
                time.sleep(min(base * (2 ** tentativa), 120))
        raise RuntimeError(f"Falha ao baixar {arquivo.nome}: {ultimo_erro}") from ultimo_erro

    falhas: list[str] = []
    # 2 workers em vez de 4: com 4 o CDN do Bunkr entra em rate-limit
    # (403/503) e derruba o lote inteiro. 2 mantem boa velocidade sem bloquear.
    with ThreadPoolExecutor(max_workers=2) as pool:
        futuros = {
            pool.submit(baixar_um, i, arquivo, alvos[i]): (i, arquivo)
            for i, arquivo in enumerate(info["arquivos"])
        }
        for futuro in as_completed(futuros):
            indice, arquivo = futuros[futuro]
            try:
                futuro.result()
            except Exception as exc:
                falhas.append(str(exc))
            else:
                atualizar_progresso(indice, 100.0, "", "")
    if falhas:
        amostra = "; ".join(falhas[:3])
        raise RuntimeError(f"{len(falhas)} arquivo(s) falharam. Você pode repetir o comando para retomar. {amostra}")
    return album_dir
