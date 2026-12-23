import { spawn, execFileSync } from 'child_process';
import { createWriteStream, existsSync, mkdirSync, statSync, readdirSync, renameSync, unlinkSync } from 'fs';
import { dirname, join, resolve, extname, basename, relative } from 'path';
import { deflateRaw } from 'zlib';
import { getFFmpegPath, checkFFmpeg } from './platforms.js';
import { formatarTamanho } from './utils.js';

// Presets de video: CRF (menor = melhor qualidade/maior arquivo),
// escala = maior lado maximo (null = mantem resolucao), preset x264.
export const PRESETS_VIDEO = {
  leve: {
    label: 'Leve',
    desc: 'Quase sem perda, reducao pequena',
    crf: 23,
    escala: null,
    preset: 'medium',
    audio: '160k',
  },
  balanceado: {
    label: 'Balanceado',
    desc: 'Boa reducao com qualidade visual otima',
    crf: 27,
    escala: 1280,
    preset: 'medium',
    audio: '128k',
  },
  forte: {
    label: 'Forte',
    desc: 'Reducao maxima, perda visivel na qualidade',
    crf: 31,
    escala: 854,
    preset: 'slow',
    audio: '96k',
  },
};

export const PRESETS_AUDIO = {
  leve: '160k',
  balanceado: '128k',
  forte: '96k',
};

const EXT_VIDEO = new Set([
  '.mp4', '.mkv', '.webm', '.mov', '.avi', '.m4v',
  '.flv', '.ts', '.mts', '.wmv', '.3gp', '.mpg', '.mpeg',
]);
const EXT_AUDIO = new Set([
  '.mp3', '.m4a', '.aac', '.opus', '.ogg', '.wav',
  '.flac', '.wma', '.aiff', '.alac',
]);

const AUDIO_CODEC = {
  '.mp3': ['libmp3lame', '.mp3'],
  '.m4a': ['aac', '.m4a'],
  '.aac': ['aac', '.aac'],
  '.opus': ['libopus', '.opus'],
  '.ogg': ['libvorbis', '.ogg'],
};

export function classificar(caminho) {
  const ext = extname(caminho).toLowerCase();
  if (EXT_VIDEO.has(ext)) return 'video';
  if (EXT_AUDIO.has(ext)) return 'audio';
  return 'outro';
}

function ffprobe(caminho) {
  let ffprobeBin;
  try {
    ffprobeBin = execFileSync('which', ['ffprobe'], { encoding: 'utf8' }).trim();
  } catch (_) {
    ffprobeBin = 'ffprobe';
  }

  let stdout;
  try {
    stdout = execFileSync(ffprobeBin, [
      '-v', 'error',
      '-show_entries', 'stream=index,codec_type,codec_name,width,height',
      '-show_entries', 'format=duration',
      '-of', 'json',
      caminho,
    ], { encoding: 'utf8', timeout: 30000 });
  } catch (_) {
    return {};
  }

  let data;
  try {
    data = JSON.parse(stdout);
  } catch (_) {
    return {};
  }

  const info = {
    duracao: null,
    largura: null,
    altura: null,
    tem_video: false,
    tem_audio: false,
  };

  const dur = parseFloat(data.format?.duration || 0);
  if (dur > 0) info.duracao = dur;

  for (const stream of data.streams || []) {
    if (stream.codec_type === 'video') {
      info.tem_video = true;
      if (info.largura === null && stream.width) {
        info.largura = stream.width;
        info.altura = stream.height || 0;
      }
    } else if (stream.codec_type === 'audio') {
      info.tem_audio = true;
    }
  }

  return info;
}

function escalaPara(largura, altura, cap) {
  if (largura >= altura) {
    if (largura <= cap) return null;
    return `scale=${cap}:-2`;
  }
  if (altura <= cap) return null;
  return `scale=-2:${cap}`;
}

export function montarCmdVideo(entrada, saida, preset, codec = 'h264', meta = {}) {
  let crf = preset.crf;
  let vcodec;

  if (codec === 'h265') {
    crf = Math.max(18, crf - 4);
    vcodec = 'libx265';
  } else {
    vcodec = 'libx264';
  }

  const cmd = [
    getFFmpegPath(), '-y', '-hide_banner', '-loglevel', 'error',
    '-i', entrada, '-c:v', vcodec, '-crf', String(crf),
    '-preset', preset.preset,
  ];

  const cap = preset.escala;
  if (cap && meta.largura && meta.altura) {
    const filtro = escalaPara(meta.largura, meta.altura, cap);
    if (filtro) cmd.push('-vf', filtro);
  }

  if (meta.tem_audio !== false) {
    cmd.push('-c:a', 'aac', '-b:a', preset.audio);
  } else {
    cmd.push('-an');
  }

  const ext = extname(saida).toLowerCase();
  if (['.mp4', '.mov', '.m4v'].includes(ext)) {
    cmd.push('-movflags', '+faststart');
  }

  cmd.push('-progress', 'pipe:1', '-nostats', saida);
  return cmd;
}

export function montarCmdAudio(entrada, saida, bitrate) {
  const ext = extname(entrada).toLowerCase();
  const [vcodec] = AUDIO_CODEC[ext] || ['libmp3lame', '.mp3'];

  return [
    getFFmpegPath(), '-y', '-hide_banner', '-loglevel', 'error',
    '-i', entrada,
    '-c:a', vcodec, '-b:a', bitrate,
    '-progress', 'pipe:1', '-nostats',
    saida,
  ];
}

function rodarFFmpeg(cmd, duracao, onProgress, onStatus) {
  return new Promise((resolvePromise, reject) => {
    const proc = spawn(cmd[0], cmd.slice(1), { stdio: ['pipe', 'pipe', 'pipe'] });

    let bufferErro = [];
    const chavesProgresso = new Set([
      'out_time', 'frame', 'fps', 'bitrate', 'total_size', 'stream',
      'speed', 'progress', 'drop_frames', 'dup_frames', 'out_time_us', 'out_time_ms',
    ]);

    let resto = '';
    proc.stdout.on('data', (data) => {
      resto += data.toString();
      const linhas = resto.split('\n');
      resto = linhas.pop();

      for (const linhaRaw of linhas) {
        const linha = linhaRaw.replace(/\r/g, '');
        if (!linha) continue;

        if ([...chavesProgresso].some((c) => linha.startsWith(c))) {
          if (onProgress && duracao) {
            const partes = linha.split('=');
            if (partes.length === 2 && ['out_time_us', 'out_time_ms', 'out_time'].includes(partes[0])) {
              try {
                let segs;
                if (partes[0] === 'out_time') {
                  const [h, m, s] = partes[1].split(':');
                  segs = parseInt(h, 10) * 3600 + parseInt(m, 10) * 60 + parseFloat(s);
                } else {
                  segs = parseFloat(partes[1]) / 1_000_000;
                }
                const pct = Math.min(100, Math.max(0, (segs / duracao) * 100));
                onProgress(pct, 'Codificando');
              } catch (_) {}
            }
          }
          continue;
        }

        bufferErro.push(linha);
        if (bufferErro.length > 40) bufferErro.shift();
      }
    });

    let stderrBuf = '';
    proc.stderr.on('data', (d) => { stderrBuf += d.toString(); });

    proc.on('close', (code) => {
      if (code !== 0) {
        const erro = bufferErro.slice(-6).join('\n') || stderrBuf.trim() || 'ffmpeg falhou';
        reject(new Error(erro));
        return;
      }
      resolvePromise();
    });

    proc.on('error', (err) => reject(new Error(`Falha ao iniciar ffmpeg: ${err.message}`)));
  });
}

export async function comprimirArquivo(entrada, opcoes = {}) {
  const {
    preset = 'balanceado',
    codec = 'h264',
    outputDir = null,
    substituir = false,
    minKb = 0,
    dryRun = false,
    limpar = false,
    onProgress = null,
    onStatus = null,
  } = opcoes;

  const tipo = classificar(entrada);
  const antes = statSync(entrada).size;

  const resultado = {
    arquivo: entrada,
    tipo,
    antes,
    depois: null,
    poupanca: 0,
    status: '',
    saida: null,
  };

  if (tipo === 'outro') {
    resultado.status = 'ignorado (nao e midia)';
    return resultado;
  }

  if (minKb && antes < minKb * 1024) {
    resultado.status = 'ignorado (muito pequeno)';
    return resultado;
  }

  if (!checkFFmpeg()) {
    throw new Error('ffmpeg nao encontrado. Instale para comprimir midia.');
  }

  const meta = tipo === 'video' ? ffprobe(entrada) : {};

  const dirSaida = outputDir ? resolve(outputDir) : dirname(resolve(entrada));
  const mesmoLocal = dirSaida === dirname(resolve(entrada));

  let nomeFinal;
  if (substituir) {
    nomeFinal = basename(entrada);
  } else if (mesmoLocal) {
    nomeFinal = `${basename(entrada, extname(entrada))}_compressed${extname(entrada)}`;
  } else {
    nomeFinal = basename(entrada);
  }

  let saidaFinal = join(dirSaida, nomeFinal);

  if (tipo === 'audio') {
    const [, extSaida] = AUDIO_CODEC[extname(entrada).toLowerCase()] || ['libmp3lame', '.mp3'];
    saidaFinal = substituir
      ? entrada.slice(0, -extname(entrada).length) + extSaida
      : saidaFinal.slice(0, -extname(saidaFinal).length) + extSaida;
  }

  if (dryRun) {
    resultado.status = limpar ? 'simulado (original seria apagado)' : 'simulado';
    resultado.saida = saidaFinal;
    return resultado;
  }

  mkdirSync(dirSaida, { recursive: true });

  const tmp = join(dirSaida, `.${basename(entrada, extname(entrada))}.tmp${extname(saidaFinal)}`);

  const cmd = tipo === 'video'
    ? montarCmdVideo(entrada, tmp, PRESETS_VIDEO[preset], codec, meta)
    : montarCmdAudio(entrada, tmp, PRESETS_AUDIO[preset]);
  const dur = tipo === 'video' ? meta.duracao : null;

  if (onStatus) onStatus(`Comprimindo ${basename(entrada)}`);

  try {
    await rodarFFmpeg(cmd, dur, onProgress, onStatus);
  } catch (err) {
    if (existsSync(tmp)) { try { unlinkSync(tmp); } catch (_) {} }
    throw err;
  }

  if (!existsSync(tmp) || statSync(tmp).size === 0) {
    if (existsSync(tmp)) { try { unlinkSync(tmp); } catch (_) {} }
    throw new Error(`ffmpeg nao gerou saida para ${basename(entrada)}`);
  }

  const depois = statSync(tmp).size;
  resultado.depois = depois;
  resultado.poupanca = antes > 0 ? (1 - depois / antes) * 100 : 0;

  if (depois >= antes) {
    try { unlinkSync(tmp); } catch (_) {}
    resultado.depois = null;
    resultado.poupanca = 0;
    resultado.status = 'sem ganho (mantido original)';
    return resultado;
  }

  renameSync(tmp, saidaFinal);
  resultado.status = 'ok';
  resultado.saida = saidaFinal;

  // Apaga o original SOGRA depois de um resultado com ganho real.
  if (limpar && existsSync(entrada) && resolve(saidaFinal) !== resolve(entrada)) {
    try {
      unlinkSync(entrada);
      resultado.limpo = true;
    } catch (_) {
      resultado.limpo = false;
    }
  }

  return resultado;
}

export function coletarArquivos(caminho) {
  const alvo = resolve(caminho);
  if (!existsSync(alvo)) return [];

  const stat = statSync(alvo);
  if (stat.isFile()) return [alvo];

  const resultado = [];
  const walker = (dir) => {
    for (const nome of readdirSync(dir)) {
      if (nome.startsWith('.')) continue;
      const completo = join(dir, nome);
      const s = statSync(completo);
      if (s.isDirectory()) walker(completo);
      else if (s.isFile() && !basename(nome, extname(nome)).endsWith('_compressed')) {
        resultado.push(completo);
      }
    }
  };
  walker(alvo);
  return resultado.sort();
}

export async function processar(caminho, opcoes = {}) {
  const { onItem = null } = opcoes;
  const arquivos = coletarArquivos(caminho);
  const resultados = [];

  for (let i = 0; i < arquivos.length; i++) {
    const arq = arquivos[i];
    if (onItem) onItem(i + 1, arquivos.length, basename(arq));

    try {
      const res = await comprimirArquivo(arq, opcoes);
      resultados.push(res);
    } catch (err) {
      resultados.push({
        arquivo: arq,
        tipo: classificar(arq),
        antes: existsSync(arq) ? statSync(arq).size : 0,
        depois: null,
        poupanca: 0,
        status: `erro: ${err.message}`,
        saida: null,
      });
    }
  }

  return resultados;
}

export function resumo(resultados) {
  const antes = resultados.reduce((s, r) => s + r.antes, 0);
  const depois = resultados.filter((r) => r.depois !== null).reduce((s, r) => s + r.depois, 0);
  const ok = resultados.filter((r) => r.status === 'ok').length;
  const pulados = resultados.filter((r) => r.status.startsWith('ignorado')).length;
  const semGanho = resultados.filter((r) => r.status.startsWith('sem ganho')).length;
  const erros = resultados.filter((r) => r.status.startsWith('erro')).length;

  const processados = resultados.filter((r) => r.depois !== null);
  const antesProc = processados.reduce((s, r) => s + r.antes, 0);
  const depoisProc = processados.reduce((s, r) => s + r.depois, 0);

  return {
    antes,
    depois,
    poupanca: antes > 0 ? (1 - depois / antes) * 100 : 0,
    poupancaProcessados: antesProc > 0 ? (1 - depoisProc / antesProc) * 100 : 0,
    ok,
    pulados,
    semGanho,
    erros,
    total: resultados.length,
  };
}

// --- Archive (zip) ---

function crc32(buf) {
  let crc = 0xffffffff;
  for (let i = 0; i < buf.length; i++) {
    crc ^= buf[i];
    for (let j = 0; j < 8; j++) {
      crc = (crc >>> 1) ^ (0xedb88320 & -(crc & 1));
    }
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function dosDateTime(date) {
  const ano = Math.max(1980, date.getFullYear());
  const data = ((ano - 1980) << 9) | ((date.getMonth() + 1) << 5) | date.getDate();
  const hora = (date.getHours() << 11) | (date.getMinutes() << 5) | (date.getSeconds() >> 1);
  return { data, hora };
}

async function zipDeflate(buf) {
  return new Promise((res, rej) => {
    deflateRaw(buf, { level: 6 }, (err, result) => {
      if (err) rej(err);
      else res(result);
    });
  });
}

export async function archivar(caminho, opcoes = {}) {
  const { output = null, formato = 'zip', dryRun = false, onStatus = null } = opcoes;

  const alvo = resolve(caminho);
  const arquivos = coletarArquivos(alvo);
  if (!arquivos.length) throw new Error('Nenhum arquivo para compactar');

  const totalAntes = arquivos.reduce((s, f) => s + statSync(f).size, 0);

  let destino;
  if (output) {
    destino = resolve(output);
  } else {
    const base = statSync(alvo).isDirectory() ? alvo : dirname(alvo);
    const nome = statSync(alvo).isDirectory() ? basename(alvo) : basename(alvo, extname(alvo));
    destino = join(base, `${nome}.${formato === '7z' ? '7z' : 'zip'}`);
  }

  if (dryRun) {
    return { saida: destino, antes: totalAntes, depois: null, poupanca: 0, status: 'simulado', total: arquivos.length };
  }

  if (formato === '7z') {
    throw new Error('Modo 7z ainda nao suportado na versao Node. Use --formato zip.');
  }

  if (onStatus) onStatus(`Compactando ${arquivos.length} arquivo(s)...`);

  const raiz = statSync(alvo).isDirectory() ? alvo : dirname(arquivos[0]);
  await escreverZip(arquivos, raiz, destino);

  const depois = statSync(destino).size;
  return {
    saida: destino,
    antes: totalAntes,
    depois,
    poupanca: totalAntes > 0 ? (1 - depois / totalAntes) * 100 : 0,
    status: 'ok',
    total: arquivos.length,
  };
}

async function escreverZip(arquivos, raiz, destino) {
  const { readFileSync, writeFileSync, openSync, writeSync, closeSync } = await import('fs');

  const locais = [];
  const centrais = [];
  let offset = 0;

  const fd = openSync(destino, 'w');

  for (const arquivo of arquivos) {
    const conteudo = readFileSync(arquivo);
    const nomeRel = relative(raiz, arquivo).split('\\').join('/');
    const nomeBuf = Buffer.from(nomeRel, 'utf8');
    const comprimido = await zipDeflate(conteudo);
    const crc = crc32(conteudo);
    const { data, hora } = dosDateTime(new Date(statSync(arquivo).mtime));

    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4);
    local.writeUInt16LE(0, 6);
    local.writeUInt16LE(8, 8);
    local.writeUInt16LE(hora, 10);
    local.writeUInt16LE(data, 12);
    local.writeUInt32LE(crc, 14);
    local.writeUInt32LE(comprimido.length, 18);
    local.writeUInt32LE(conteudo.length, 22);
    local.writeUInt16LE(nomeBuf.length, 26);
    local.writeUInt16LE(0, 28);

    writeSync(fd, local);
    writeSync(fd, nomeBuf);
    writeSync(fd, comprimido);

    const central = Buffer.alloc(46);
    central.writeUInt32LE(0x02014b50, 0);
    central.writeUInt16LE(20, 4);
    central.writeUInt16LE(20, 6);
    central.writeUInt16LE(0, 8);
    central.writeUInt16LE(8, 10);
    central.writeUInt16LE(hora, 12);
    central.writeUInt16LE(data, 14);
    central.writeUInt32LE(crc, 16);
    central.writeUInt32LE(comprimido.length, 20);
    central.writeUInt32LE(conteudo.length, 24);
    central.writeUInt16LE(nomeBuf.length, 28);
    central.writeUInt16LE(0, 30);
    central.writeUInt16LE(0, 32);
    central.writeUInt16LE(0, 34);
    central.writeUInt16LE(0, 36);
    central.writeUInt32LE(0, 38);
    central.writeUInt32LE(offset, 42);

    centrais.push(Buffer.concat([central, nomeBuf]));
    offset += local.length + nomeBuf.length + comprimido.length;
  }

  const centralStart = offset;
  for (const c of centrais) {
    writeSync(fd, c);
    offset += c.length;
  }

  const fim = Buffer.alloc(22);
  fim.writeUInt32LE(0x06054b50, 0);
  fim.writeUInt16LE(0, 4);
  fim.writeUInt16LE(0, 6);
  fim.writeUInt16LE(centrais.length, 8);
  fim.writeUInt16LE(centrais.length, 10);
  fim.writeUInt32LE(offset - centralStart, 12);
  fim.writeUInt32LE(centralStart, 16);
  fim.writeUInt16LE(0, 20);
  writeSync(fd, fim);

  closeSync(fd);
}
