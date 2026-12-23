import { execFileSync, spawn } from 'child_process';
import { readFileSync, readdirSync, statSync, existsSync } from 'fs';
import { join, extname } from 'path';
import { formatarDuracao, formatarTamanho, extrairErro } from './utils.js';
import { getYtDlpPath } from './platforms.js';

export const QUALIDADES = {
  '1': {
    label: 'MP3',
    desc: 'Apenas áudio (192kbps)',
    ext: 'mp3',
    args: ['-x', '--audio-format', 'mp3', '--audio-quality', '192K'],
  },
  '2': {
    label: 'MP4',
    desc: 'Vídeo com áudio',
    ext: 'mp4',
    args: ['-f', 'bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b', '--merge-output-format', 'mp4'],
  },
  '3': {
    label: 'MP4 HD',
    desc: 'Melhor qualidade disponível',
    ext: 'mp4',
    args: ['-f', 'bv*+ba/b', '--merge-output-format', 'mp4'],
  },
};

const BASE_ARGS = [
  '--user-agent',
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
  '--referer', 'https://www.youtube.com',
  '--geo-bypass',
  '--no-playlist',
];

export function analyzeUrl(url) {
  const ytdlp = getYtDlpPath();
  const args = [ytdlp, '--dump-json', '--no-download', '--no-playlist', ...BASE_ARGS, url];

  let stdout;
  try {
    stdout = execFileSync(ytdlp, args.slice(1), { encoding: 'utf8', timeout: 60000, maxBuffer: 10 * 1024 * 1024 });
  } catch (err) {
    const stderr = err.stderr ? err.stderr.toString() : '';
    throw new Error(extrairErro(stderr) || 'Falha ao analisar a URL');
  }

  let info;
  try {
    info = JSON.parse(stdout);
  } catch (_) {
    throw new Error('Resposta inválida do yt-dlp');
  }

  const formatos = (info.formats || []).map(f => ({
    id: f.format_id || '',
    ext: f.ext || '',
    resolucao: f.resolution || 'N/A',
    nota: f.format_note || 'N/A',
    tamanho: f.filesize || null,
  }));

  return {
    titulo: info.title || 'Vídeo',
    miniatura: info.thumbnail || '',
    duracao: info.duration || 0,
    uploader: info.uploader || 'Desconhecido',
    plataforma: info.extractor_key || info.extractor || 'Desconhecida',
    urlOriginal: info.webpage_url || url,
    formatos,
  };
}

export function download(url, qualidade, outputDir, onProgress, onStatus) {
  const ytdlp = getYtDlpPath();
  const qualInfo = QUALIDADES[qualidade] || QUALIDADES['2'];
  const outputTemplate = join(outputDir, '%(title)s.%(ext)s');

  const args = [ytdlp, ...qualInfo.args, ...BASE_ARGS, '--newline', '-o', outputTemplate, url];

  if (onStatus) onStatus('Preparando download...');

  return new Promise((resolve, reject) => {
    const proc = spawn(args[0], args.slice(1), {
      stdio: ['pipe', 'pipe', 'pipe'],
    });

    let saidaBruta = [];
    let nomeArquivo = '';
    let resolved = false;

    proc.stdout.on('data', (data) => {
      const linha = data.toString().trim();
      if (!linha) return;
      saidaBruta.push(linha);

      if (linha.includes('[download]') && linha.includes('%')) {
        const match = linha.match(/(\d+\.?\d*)%/);
        if (match && onProgress) {
          const progresso = parseFloat(match[1]);
          const speedMatch = linha.match(/at\s+([\d.]+\S+\/s)/);
          const velocidade = speedMatch ? speedMatch[1] : '';
          const etaMatch = linha.match(/ETA\s+(\d+:\d+(?::\d+)?)/);
          const eta = etaMatch ? etaMatch[1] : '';
          onProgress(progresso, velocidade, eta);
        }
      }

      if (linha.includes('[download] Destination:')) {
        nomeArquivo = linha.split('Destination:')[1].trim();
      }

      if (linha.includes('[Merger]')) {
        if (onStatus) onStatus('Mesclando formatos');
        const mergeMatch = linha.match(/Merging formats into "(.+?)"/);
        if (mergeMatch) nomeArquivo = mergeMatch[1];
      }

      if (linha.includes('[ExtractAudio]')) {
        if (onStatus) onStatus('Convertendo áudio');
        const destMatch = linha.match(/Destination:\s*(.+)$/);
        if (destMatch) nomeArquivo = destMatch[1].trim();
      }

      if (linha.includes('has already been downloaded')) {
        const alreadyMatch = linha.match(/\[download\]\s+(.+?)\s+has already/);
        if (alreadyMatch) nomeArquivo = alreadyMatch[1];
      }
    });

    proc.stderr.on('data', (data) => {
      saidaBruta.push(data.toString().trim());
    });

    proc.on('close', (code) => {
      if (resolved) return;
      resolved = true;

      if (code !== 0) {
        reject(new Error(extrairErro(saidaBruta.join('\n')) || 'Falha no download'));
        return;
      }

      if (!nomeArquivo) {
        try {
          const arquivos = readdirSync(outputDir)
            .map(f => join(outputDir, f))
            .filter(f => statSync(f).isFile())
            .sort((a, b) => statSync(b).mtimeMs - statSync(a).mtimeMs);
          for (const arq of arquivos) {
            const ext = extname(arq).toLowerCase();
            if (['.mp3', '.mp4', '.webm', '.m4a', '.opus', '.mkv'].includes(ext)) {
              nomeArquivo = arq;
              break;
            }
          }
        } catch (_) {}
      }

      if (!nomeArquivo) {
        reject(new Error('Não foi possível encontrar o arquivo baixado'));
        return;
      }

      const caminho = existsSync(nomeArquivo) ? nomeArquivo : null;
      if (!caminho) {
        reject(new Error(`Arquivo final não existe: ${nomeArquivo}`));
        return;
      }

      resolve(caminho);
    });

    proc.on('error', (err) => {
      if (resolved) return;
      resolved = true;
      reject(new Error(`Falha ao iniciar o download: ${err.message}`));
    });
  });
}
