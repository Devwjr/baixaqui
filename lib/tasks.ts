import { execFile, spawn } from "child_process";
import path from "path";
import fs from "fs";

export interface Task {
  status: string;
  progresso: number;
  nome_arquivo: string | null;
  titulo: string | null;
  erro: string | null;
  velocidade: number | null;
  tempo_restante: number | null;
  caminho_download: string;
}

const PASTA_DOWNLOADS = path.join(process.cwd(), "downloads");
fs.mkdirSync(PASTA_DOWNLOADS, { recursive: true });

declare global {
  var tarefas: Record<string, Task> | undefined;
}

const tarefas: Record<string, Task> = globalThis.tarefas ?? (globalThis.tarefas = {});

function obterCaminhoDisponivel(
  opcao: string,
  caminhoPersonalizado?: string
): string {
  if (opcao === "1") return PASTA_DOWNLOADS;
  if (opcao === "2") {
    const pastaAndroid = "/storage/emulated/0/Download";
    if (fs.existsSync(pastaAndroid)) return pastaAndroid;
    return PASTA_DOWNLOADS;
  }
  if (opcao === "3") {
    const caminhosSd = [
      "/storage/sdcard1/Download",
      "/storage/extSdCard/Download",
      "/sdcard/Download",
    ];
    for (const caminho of caminhosSd) {
      if (fs.existsSync(caminho)) return caminho;
    }
    return PASTA_DOWNLOADS;
  }
  if (opcao === "4" && caminhoPersonalizado) {
    fs.mkdirSync(caminhoPersonalizado, { recursive: true });
    return caminhoPersonalizado;
  }
  return PASTA_DOWNLOADS;
}

function ganchoProgresso(idTarefa: string, dados: string) {
  const tarefa = tarefas[idTarefa];
  if (!tarefa) return;

  try {
    const info = JSON.parse(dados);
    if (info.status === "downloading") {
      const total = info.total_bytes || info.total_bytes_estimate || 0;
      const baixado = info.downloaded_bytes || 0;
      if (total > 0) {
        tarefa.progresso = Math.round((baixado / total) * 1000) / 10;
      }
      tarefa.velocidade = info.speed || null;
      tarefa.tempo_restante = info.eta || null;
      tarefa.status = "baixando";
    } else if (info.status === "finished") {
      tarefa.status = "processando";
      tarefa.progresso = 100;
    }
  } catch {}
}

function executarDownload(
  idTarefa: string,
  url: string,
  qualidade: string,
  caminhoDownload: string
) {
  const tarefa = tarefas[idTarefa];
  if (!tarefa) return;

  const args: string[] = [];

  if (qualidade === "1") {
    args.push(
      "-x",
      "--audio-format", "mp3",
      "--audio-quality", "192K"
    );
  } else if (qualidade === "3") {
    args.push(
      "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best",
      "--merge-output-format", "mp4"
    );
  } else {
    args.push(
      "-f", "best[ext=mp4]/bestvideo+bestaudio/best",
      "--merge-output-format", "mp4"
    );
  }

  args.push(
    "--extractor-args", "youtube:player_client=android,web",
    "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "--referer", "https://www.youtube.com",
    "--geo-bypass",
    "--newline",
    "--no-playlist",
    "-o", path.join(caminhoDownload, "%(title)s.%(ext)s"),
    url
  );

  const proc = spawn("yt-dlp", args);

  let nomeArquivoFinal = "";

  proc.stdout?.on("data", (data: Buffer) => {
    const lines = data.toString().split("\n");
    for (const line of lines) {
      if (line.includes("[download]") && line.includes("%")) {
        ganchoProgresso(idTarefa, JSON.stringify({ status: "downloading" }));
        const match = line.match(/(\d+\.?\d*)%/);
        if (match) {
          tarefa.progresso = parseFloat(match[1]);
          tarefa.status = "baixando";
        }
        const speedMatch = line.match(/at\s+([\d.]+\w+\/s)/);
        if (speedMatch) {
          const speedStr = speedMatch[1];
          if (speedStr.includes("MiB")) {
            tarefa.velocidade = parseFloat(speedStr) * 1048576;
          } else if (speedStr.includes("KiB")) {
            tarefa.velocidade = parseFloat(speedStr) * 1024;
          } else if (speedStr.includes("GiB")) {
            tarefa.velocidade = parseFloat(speedStr) * 1073741824;
          }
        }
        const etaMatch = line.match(/ETA\s+(\d+:\d+)/);
        if (etaMatch) {
          const parts = etaMatch[1].split(":").map(Number);
          tarefa.tempo_restante = parts.length === 2
            ? parts[0] * 60 + parts[1]
            : parts[0] * 3600 + parts[1] * 60 + parts[2];
        }
      }
      if (line.includes("[download] Destination:")) {
        nomeArquivoFinal = line.split("Destination:")[1].trim();
      }
      if (line.includes("[ExtractAudio]") || line.includes("has already been downloaded")) {
        const match = line.match(/\[download\]\s+(.+?)\s+has already/);
        if (match) nomeArquivoFinal = match[1];
      }
      if (line.includes("[Merger]")) {
        const match = line.match(/Merging formats into "(.+?)"/);
        if (match) nomeArquivoFinal = match[1];
      }
    }
  });

  proc.stderr?.on("data", (data: Buffer) => {
    const text = data.toString();
    if (text.includes("[download]") && text.includes("%")) {
      const match = text.match(/(\d+\.?\d*)%/);
      if (match) {
        tarefa.progresso = parseFloat(match[1]);
        tarefa.status = "baixando";
      }
    }
  });

  proc.on("close", (code) => {
    if (code === 0) {
      if (!nomeArquivoFinal) {
        const arquivos = fs.readdirSync(caminhoDownload);
        const maisRecente = arquivos
          .filter((f) => /\.(mp3|mp4|webm|m4a|opus)$/i.test(f))
          .map((f) => ({
            nome: f,
            tempo: fs.statSync(path.join(caminhoDownload, f)).mtimeMs,
          }))
          .sort((a, b) => b.tempo - a.tempo)[0];
        if (maisRecente) {
          nomeArquivoFinal = path.join(caminhoDownload, maisRecente.nome);
        }
      }
      tarefa.nome_arquivo = nomeArquivoFinal;
      tarefa.titulo = path.basename(nomeArquivoFinal, path.extname(nomeArquivoFinal));
      tarefa.status = "concluido";
      tarefa.progresso = 100;
    } else {
      tarefa.status = "erro";
      tarefa.erro = `yt-dlp encerrou com codigo ${code}`;
    }
  });

  proc.on("error", (err) => {
    tarefa.status = "erro";
    tarefa.erro = err.message;
  });
}

export function obterFormatos(url: string): Promise<{
  titulo: string;
  miniatura: string;
  duracao: number;
  formatos: Record<string, unknown>[];
}> {
  return new Promise((resolve, reject) => {
    const args = [
      "--dump-json",
      "--no-download",
      "--no-playlist",
      "--extractor-args", "youtube:player_client=android,web",
      "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
      "--referer", "https://www.youtube.com",
      "--geo-bypass",
      url,
    ];

    execFile("yt-dlp", args, { maxBuffer: 10 * 1024 * 1024 }, (error, stdout) => {
      if (error) {
        reject(new Error(error.message));
        return;
      }
      try {
        const info = JSON.parse(stdout);
        const formatos = (info.formats || []).map((f: Record<string, unknown>) => ({
          id_formato: f.format_id,
          extensao: f.ext,
          resolucao: f.resolution || "N/A",
          nota_formato: f.format_note || "N/A",
          codec_video: f.vcodec || "none",
          codec_audio: f.acodec || "none",
          tamanho: f.filesize || null,
        }));
        resolve({
          titulo: info.title || "Video",
          miniatura: info.thumbnail || "",
          duracao: info.duration || 0,
          formatos,
        });
      } catch (e) {
        reject(new Error("Erro ao processar informacoes do video"));
      }
    });
  });
}

export function criarTarefa(
  url: string,
  qualidade: string,
  opcaoSalvar: string,
  caminhoPersonalizado?: string
): string {
  const id = Math.random().toString(36).substring(2, 10);
  const caminho = obterCaminhoDisponivel(opcaoSalvar, caminhoPersonalizado);

  tarefas[id] = {
    status: "iniciando",
    progresso: 0,
    nome_arquivo: null,
    titulo: null,
    erro: null,
    velocidade: null,
    tempo_restante: null,
    caminho_download: caminho,
  };

  executarDownload(id, url, qualidade, caminho);
  return id;
}

export function obterTarefa(id: string): Task | null {
  return tarefas[id] || null;
}
