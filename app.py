import os
import yt_dlp
import uuid
from flask import Flask, render_template, request, jsonify, send_file
from threading import Thread

app = Flask(__name__)

PASTA_DOWNLOADS = os.path.join(os.getcwd(), "downloads")
os.makedirs(PASTA_DOWNLOADS, exist_ok=True)

tarefas = {}


def obter_caminho_disponivel(opcao, caminho_personalizado=None):
    if opcao == "1":
        return PASTA_DOWNLOADS
    elif opcao == "2":
        pasta_android = "/storage/emulated/0/Download"
        if os.path.exists(pasta_android):
            return pasta_android
        return PASTA_DOWNLOADS
    elif opcao == "3":
        caminhos_sd = [
            "/storage/sdcard1/Download",
            "/storage/extSdCard/Download",
            "/sdcard/Download",
        ]
        for caminho in caminhos_sd:
            if os.path.exists(caminho):
                return caminho
        return PASTA_DOWNLOADS
    elif opcao == "4" and caminho_personalizado:
        os.makedirs(caminho_personalizado, exist_ok=True)
        return caminho_personalizado
    return PASTA_DOWNLOADS


def executar_download(id_tarefa, url, qualidade, caminho_download):
    tarefa = tarefas[id_tarefa]
    try:
        opcoes_ydl = {
            "outtmpl": os.path.join(caminho_download, "%(title)s.%(ext)s"),
            "progress_hooks": [lambda d: gancho_progresso(id_tarefa, d)],
            "extractor_args": {"youtube": {"player_client": ["android", "web"]}},
            "http_headers": {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
            },
            "geo_bypass": True,
        }

        if qualidade == "1":
            opcoes_ydl["format"] = "bestaudio/best"
            opcoes_ydl["postprocessors"] = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ]
        else:
            opcoes_ydl["format"] = "bestvideo+bestaudio/best"
            opcoes_ydl["merge_output_format"] = "mp4"

        with yt_dlp.YoutubeDL(opcoes_ydl) as ydl:
            info = ydl.extract_info(url, download=True)
            nome_arquivo = ydl.prepare_filename(info)
            tarefa["nome_arquivo"] = nome_arquivo
            tarefa["titulo"] = info.get("title", "video")
            tarefa["status"] = "concluido"
            tarefa["progresso"] = 100

    except Exception as erro:
        tarefa["status"] = "erro"
        tarefa["erro"] = str(erro)


def gancho_progresso(id_tarefa, dados):
    tarefa = tarefas[id_tarefa]
    if dados["status"] == "downloading":
        total = dados.get("total_bytes") or dados.get("total_bytes_estimate", 0)
        baixado = dados.get("downloaded_bytes", 0)
        if total > 0:
            tarefa["progresso"] = round((baixado / total) * 100, 1)
        tarefa["velocidade"] = dados.get("speed")
        tarefa["tempo_restante"] = dados.get("eta")
        tarefa["status"] = "baixando"
    elif dados["status"] == "finished":
        tarefa["status"] = "processando"
        tarefa["progresso"] = 100


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/formatos", methods=["POST"])
def obter_formatos():
    dados = request.get_json()
    url = dados.get("url", "")
    if not url:
        return jsonify({"erro": "URL nao fornecida"}), 400
    try:
        opcoes_ydl = {
            "quiet": True,
            "extractor_args": {"youtube": {"player_client": ["android", "web"]}},
            "http_headers": {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
            },
        }
        with yt_dlp.YoutubeDL(opcoes_ydl) as ydl:
            info = ydl.extract_info(url, download=False)
        lista_formatos = []
        for formato in info.get("formats", []):
            lista_formatos.append(
                {
                    "id_formato": formato.get("format_id"),
                    "extensao": formato.get("ext"),
                    "resolucao": formato.get("resolution", "N/A"),
                    "nota_formato": formato.get("format_note", "N/A"),
                    "codec_video": formato.get("vcodec", "none"),
                    "codec_audio": formato.get("acodec", "none"),
                    "tamanho": formato.get("filesize"),
                }
            )
        return jsonify(
            {
                "titulo": info.get("title"),
                "miniatura": info.get("thumbnail"),
                "duracao": info.get("duration"),
                "formatos": lista_formatos,
            }
        )
    except Exception as erro:
        return jsonify({"erro": str(erro)}), 400


@app.route("/api/baixar", methods=["POST"])
def iniciar_download():
    dados = request.get_json()
    url = dados.get("url", "")
    qualidade = dados.get("qualidade", "2")
    opcao_salvar = dados.get("opcao_salvar", "1")
    caminho_personalizado = dados.get("caminho_personalizado", "")
    if not url:
        return jsonify({"erro": "URL nao fornecida"}), 400
    id_tarefa = str(uuid.uuid4())[:8]
    caminho_download = obter_caminho_disponivel(opcao_salvar, caminho_personalizado)
    tarefas[id_tarefa] = {
        "status": "iniciando",
        "progresso": 0,
        "nome_arquivo": None,
        "titulo": None,
        "erro": None,
        "velocidade": None,
        "tempo_restante": None,
        "caminho_download": caminho_download,
    }
    thread = Thread(
        target=executar_download,
        args=(id_tarefa, url, qualidade, caminho_download)
    )
    thread.daemon = True
    thread.start()
    return jsonify({"id_tarefa": id_tarefa})


@app.route("/api/status/<id_tarefa>")
def obter_status(id_tarefa):
    tarefa = tarefas.get(id_tarefa)
    if not tarefa:
        return jsonify({"erro": "Tarefa nao encontrada"}), 404
    return jsonify(tarefa)


@app.route("/api/baixar-arquivo/<id_tarefa>")
def baixar_arquivo(id_tarefa):
    tarefa = tarefas.get(id_tarefa)
    if not tarefa or not tarefa.get("nome_arquivo"):
        return jsonify({"erro": "Arquivo nao encontrado"}), 404
    caminho_arquivo = tarefa["nome_arquivo"]
    if os.path.exists(caminho_arquivo):
        return send_file(caminho_arquivo, as_attachment=True)
    return jsonify({"erro": "Arquivo nao encontrado no servidor"}), 404


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
