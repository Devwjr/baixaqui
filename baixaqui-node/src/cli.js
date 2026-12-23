import { printBanner } from './ascii.js';
import { formatarDuracao, formatarTamanho } from './utils.js';
import { checkYtDlp, checkFFmpeg, getYtDlpVersion, getFFmpegPath, getRuntimeJS, getSO, getDefaultDownloadDir } from './platforms.js';
import { analyzeUrl, download, QUALIDADES } from './core.js';
import { PRESETS_VIDEO, processar, archivar, resumo, classificar } from './compressor.js';
import { existsSync, mkdirSync, statSync } from 'fs';
import { join, resolve, isAbsolute, basename } from 'path';

const readline = await import('readline');

const VERSAO = '2.0.0';

function cor(texto, codigo) {
  return `\x1b[${codigo}m${texto}\x1b[0m`;
}
const vermelho = (t) => cor(t, '31');
const verde = (t) => cor(t, '32');
const amarelo = (t) => cor(t, '33');
const azul = (t) => cor(t, '36');
const negrito = (t) => cor(t, '1');
const fraco = (t) => cor(t, '2');

function verificarDependencias() {
  const ytDlpOk = checkYtDlp();
  if (!ytDlpOk) {
    console.log();
    console.log(vermelho('⚠️  yt-dlp não encontrado!'));
    console.log();
    console.log(amarelo('Instale com:'));
    console.log(`  ${azul('pip install yt-dlp')}`);
    console.log(`  ou baixe em: ${azul('https://github.com/yt-dlp/yt-dlp')}`);
    console.log();
    process.exit(1);
  }

  const ffmpegOk = checkFFmpeg();
  if (!ffmpegOk) {
    console.log();
    console.log(amarelo('⚠️  ffmpeg não encontrado (opcional, mas recomendado)'));
    console.log('Necessário para conversão de áudio (MP3) e merge de formatos.');
    console.log(amarelo('Instale com:'));
    console.log(`  ${azul('Ubuntu/Debian: sudo apt install ffmpeg')}`);
    console.log(`  ${azul('Mac: brew install ffmpeg')}`);
    console.log(`  ${azul('Windows: winget install ffmpeg')}`);
    console.log();
  }
}

function mostrarErro(prefixo, erro) {
  const texto = String(erro).trim();
  const linhas = texto.split('\n').filter(l => l.trim());
  if (linhas.length > 6) {
    texto = linhas.slice(-6).join('\n');
  }
  console.log(`\n${vermelho(`${prefixo}:`)} ${texto}`);
}

function mostrarInfoVideo(info) {
  console.log();
  console.log(negrito('Título:'), info.titulo);
  console.log(negrito('Autor:'), info.uploader);
  console.log(negrito('Duração:'), formatarDuracao(info.duracao));
  console.log(negrito('Plataforma:'), info.plataforma);
  console.log(negrito('Formatos:'), `${info.formatos.length} disponíveis`);
  console.log();
}

function perguntarURL() {
  const rl = readline.createInterface({ input: process.stdin, output: process.stdout });

  return new Promise((resolve) => {
    function perguntar() {
      rl.question(`${azul('  Cole a URL do vídeo: ')}`, (url) => {
        url = (url || '').trim();
        if (!url) {
          console.log(vermelho('  URL vazia. Tente novamente.'));
          perguntar();
          return;
        }
        if (!/^https?:\/\//i.test(url)) {
          console.log(vermelho('  Isso não parece uma URL (precisa começar com http/https).'));
          perguntar();
          return;
        }
        rl.close();
        resolve(url);
      });
    }
    perguntar();
  });
}

function perguntarEscolha(opcoes, padrao) {
  const rl = readline.createInterface({ input: process.stdin, output: process.stdout });

  return new Promise((resolve) => {
    console.log();
    console.log(negrito('  Escolha o formato de saída:'));
    console.log();
    for (const [key, val] of Object.entries(opcoes)) {
      console.log(`  [${azul(key)}] ${negrito(val.label)} - ${fraco(val.desc)}`);
    }
    console.log();
    rl.question(`${azul('  Formato:')} `, (escolha) => {
      rl.close();
      const val = escolha.trim() || padrao;
      resolve(val);
    });
  });
}

function perguntarConfirmacao(mensagem, padrao = true) {
  const rl = readline.createInterface({ input: process.stdin, output: process.stdout });

  const sufixo = padrao ? '[S/n]' : '[s/N]';
  return new Promise((resolve) => {
    rl.question(`${azul(`  ${mensagem} ${sufixo}: `)}`, (resp) => {
      rl.close();
      const r = (resp || '').trim().toLowerCase();
      if (r === '') resolve(padrao);
      if (r === 's' || r === 'sim' || r === 'y' || r === 'yes') resolve(true);
      if (r === 'n' || r === 'não' || r === 'nao' || r === 'no') resolve(false);
      resolve(padrao);
    });
  });
}

function perguntarPasta(padrao) {
  const rl = readline.createInterface({ input: process.stdin, output: process.stdout });

  return new Promise((resolve) => {
    console.log(fraco(`  Pasta de downloads: ${padrao}`));
    rl.question(`${azul('  Pasta de destino:')} (Enter para padrão) `, (caminho) => {
      rl.close();
      resolve((caminho || '').trim() || padrao);
    });
  });
}

function barraProgresso() {
  return {
    atualizar: (progresso, velocidade, eta) => {
      const preenchido = Math.floor(progresso / 2);
      const vazio = 50 - preenchido;
      const barraStr = '█'.repeat(preenchido) + '░'.repeat(vazio);
      const velStr = velocidade ? `${fraco(velocidade)}` : '';
      const etaStr = eta ? `${fraco(eta)}` : '';
      process.stdout.write(`\r  ${azul('Baixando')} [${barraStr}] ${progresso.toFixed(1)}% ${velStr} ${etaStr}`);
      if (progresso >= 100) {
        process.stdout.write('\n');
      }
    },
    status: (texto) => {
      process.stdout.write(`\r  ${azul(texto)}${' '.repeat(40)}\n`);
    },
    fechar: () => {
      process.stdout.write('\n');
    },
  };
}

async function modoInterativo() {
  printBanner(console);
  verificarDependencias();

  const pastaPadrao = getDefaultDownloadDir();
  console.log(fraco(`  Pasta de downloads: ${pastaPadrao}`));
  console.log(fraco('─'.repeat(50)));
  console.log();

  const url = await perguntarURL();

  console.log();
  console.log(azul('  Analisando URL...'));
  let info;
  try {
    info = await analyzeUrl(url);
  } catch (err) {
    mostrarErro('Erro ao analisar URL', err);
    return;
  }

  mostrarInfoVideo(info);
  console.log(fraco('─'.repeat(50)));
  console.log();

  const qual = await perguntarEscolha(QUALIDADES, '2');
  const qualInfo = QUALIDADES[qual];

  console.log();
  const caminhoStr = await perguntarPasta(pastaPadrao);
  const caminho = isAbsolute(caminhoStr) ? caminhoStr : resolve(process.cwd(), caminhoStr);
  try {
    mkdirSync(caminho, { recursive: true });
  } catch (err) {
    mostrarErro('Não foi possível criar a pasta', err);
    return;
  }

  console.log();
  console.log(verde('  Resumo do download'));
  console.log(`  ${negrito(qualInfo.label)} - ${qualInfo.desc}`);
  console.log(`  ${negrito('Destino:')} ${caminho}`);
  console.log();

  const confirmar = await perguntarConfirmacao('Confirmar download?', !info.isAlbum);
  if (!confirmar) {
    console.log(amarelo('  Cancelado.'));
    return;
  }

  console.log();
  console.log(fraco('─'.repeat(50)));
  console.log();

  const barra = barraProgresso();
  try {
    const arquivo = await download(
      url,
      qual,
      caminho,
      (prog, vel, eta) => barra.atualizar(prog, vel, eta),
      (status) => barra.status(status),
    );

    barra.fechar();
    console.log();
    console.log(verde('  ✅ Download concluído!'));
    console.log(`  ${negrito('Arquivo:')} ${arquivo.split('/').pop() || arquivo.split('\\').pop()}`);
    try {
      const tamanho = statSync(arquivo).size;
      console.log(`  ${negrito('Tamanho:')} ${formatarTamanho(tamanho)}`);
    } catch (_) {}
    console.log(`  ${negrito('Local:')} ${fraco(arquivo)}`);
    console.log();
  } catch (err) {
    barra.fechar();
    mostrarErro('Erro no download', err);
  }
}

async function cmdInfo(url) {
  printBanner(console);
  verificarDependencias();

  console.log();
  console.log(azul('  Analisando URL...'));
  let info;
  try {
    info = await analyzeUrl(url);
  } catch (err) {
    mostrarErro('Erro ao analisar URL', err);
    process.exit(1);
  }

  mostrarInfoVideo(info);
  console.log();
}

async function cmdDownload(url, formato, output, qualidade, confirmar) {
  printBanner(console);
  verificarDependencias();

  if (!/^https?:\/\//i.test(url)) {
    console.log(vermelho('URL inválida. Precisa começar com http/https.'));
    process.exit(2);
  }

  const pasta = output ? (isAbsolute(output) ? output : resolve(process.cwd(), output)) : getDefaultDownloadDir();
  try {
    mkdirSync(pasta, { recursive: true });
  } catch (err) {
    mostrarErro('Não foi possível criar a pasta', err);
    process.exit(1);
  }

  console.log(`  ${negrito('URL:')}     ${azul(url)}`);
  console.log(`  ${negrito('Destino:')} ${fraco(pasta)}`);
  console.log();

  const qualInfo = QUALIDADES[qualidade] || QUALIDADES['2'];
  console.log(`  ${negrito('Formato:')} ${qualInfo.label} - ${qualInfo.desc}`);
  console.log();

  const barra = barraProgresso();
  try {
    const arquivo = await download(
      url,
      qualidade,
      pasta,
      (prog, vel, eta) => barra.atualizar(prog, vel, eta),
      (status) => barra.status(status),
    );

    barra.fechar();
    console.log();
    console.log(verde('  ✅ Download concluído!'));
    console.log(`  ${negrito('Arquivo:')} ${arquivo.split('/').pop() || arquivo.split('\\').pop()}`);
    try {
      const tamanho = statSync(arquivo).size;
      console.log(`  ${negrito('Tamanho:')} ${formatarTamanho(tamanho)}`);
    } catch (_) {}
    console.log(`  ${negrito('Local:')} ${fraco(arquivo)}`);
    console.log();
  } catch (err) {
    barra.fechar();
    mostrarErro('Erro no download', err);
    process.exit(1);
  }
}

async function cmdCheck() {
  printBanner(console);
  console.log();

  const ytDlpOk = checkYtDlp();
  const ffmpegOk = checkFFmpeg();

  console.log(negrito('  Dependências'));
  console.log(`  ${negrito('yt-dlp:')}    ${ytDlpOk ? verde(`✓ ${getYtDlpVersion()}`) : vermelho('✗ Não encontrado')}`);
  console.log(`  ${negrito('ffmpeg:')}    ${ffmpegOk ? verde(`✓ ${getFFmpegPath()}`) : amarelo('✗ Não encontrado (opcional)')}`);
  console.log(`  ${negrito('Runtime JS:')} ${getRuntimeJS() === 'deno' ? verde('✓ deno') : getRuntimeJS() === 'node' ? amarelo('✓ node') : amarelo('✗ nenhum')}`);
  console.log(`  ${negrito('Node.js:')}    ${negrito(process.version)}`);
  console.log(`  ${negrito('BaixaAqui:')} ${negrito(`v${VERSAO}`)}`);
  console.log(`  ${negrito('SO:')}          ${negrito(getSO().toUpperCase())}`);
  console.log();
  console.log();

  if (!ytDlpOk) {
    process.exit(1);
  }
}

function barraCompress() {
  return {
    atualizar: (progresso, status) => {
      const preenchido = Math.floor(progresso / 2);
      const vazio = 50 - preenchido;
      const barraStr = '█'.repeat(preenchido) + '░'.repeat(vazio);
      process.stdout.write(`\r  ${azul(status || 'Comprimindo')} [${barraStr}] ${progresso.toFixed(1)}%${' '.repeat(20)}`);
    },
    item: (i, total, nome) => {
      process.stdout.write(`\r  ${azul(`[${i}/${total}] ${nome}`)}${' '.repeat(30)}\n`);
    },
    status: (texto) => {
      process.stdout.write(`\r  ${azul(texto)}${' '.repeat(40)}\n`);
    },
    fechar: () => {
      process.stdout.write('\n');
    },
  };
}

async function cmdCompress(caminho, opcoes) {
  printBanner(console);

  const alvo = isAbsolute(caminho) ? caminho : resolve(process.cwd(), caminho);
  if (!existsSync(alvo)) {
    console.log(vermelho(`Não encontrado: ${alvo}`));
    process.exit(1);
  }

  const { preset, output, codec, substituir, minKb, dryRun, modo, formato, limpar } = opcoes;

  // Modo arquivo: gera .zip sem tocar no conteudo.
  if (modo === 'arquivo') {
    console.log(`  ${negrito('Alvo:')}    ${azul(alvo)}`);
    console.log(`  ${negrito('Formato:')} ${negrito(formato.toUpperCase())}`);
    console.log();
    try {
      const res = await archivar(alvo, { output, formato, dryRun });
      if (dryRun) {
        console.log(amarelo(`  Simulado: sairia em ${res.saida}`));
        console.log();
        return;
      }
      console.log();
      console.log(verde('  📦 Compactado!'));
      console.log(`  ${negrito('Arquivos:')} ${res.total}`);
      console.log(`  ${negrito('Antes:')}    ${formatarTamanho(res.antes)}`);
      console.log(`  ${negrito('Depois:')}   ${formatarTamanho(res.depois)}`);
      console.log(`  ${negrito('Economia:')} ${verde(`${res.poupanca.toFixed(1)}%`)}`);
      console.log(`  ${negrito('Local:')}    ${fraco(res.saida)}`);
      console.log();
    } catch (err) {
      mostrarErro('Erro ao compactar', err);
      process.exit(1);
    }
    return;
  }

  // Modo midia: re-encode com ffmpeg.
  if (!checkFFmpeg()) {
    console.log(vermelho('⚠️  ffmpeg não encontrado!'));
    console.log(amarelo('Necessário para comprimir vídeos/audios.'));
    console.log(amarelo('Instale com:'));
    console.log(`  ${azul('Ubuntu/Debian: sudo apt install ffmpeg')}`);
    console.log(`  ${azul('Mac: brew install ffmpeg')}`);
    console.log(`  ${azul('Windows: winget install ffmpeg')}`);
    console.log();
    process.exit(1);
  }

  const presetInfo = PRESETS_VIDEO[preset] || PRESETS_VIDEO.balanceado;
  console.log(`  ${negrito('Alvo:')}     ${azul(alvo)}`);
  console.log(`  ${negrito('Preset:')}   ${negrito(presetInfo.label)} - ${presetInfo.desc}`);
  console.log(`  ${negrito('Codec:')}    ${negrito(codec)}`);
  console.log(`  ${negrito('Destino:')}  ${fraco(output || 'pasta original (sufixo _compressed)')}`);
  if (substituir) console.log(`  ${amarelo('Aviso:')} originais serão substituídos`);
  if (limpar) console.log(`  ${amarelo('Aviso:')} originais serão apagados após comprimir`);
  if (dryRun) console.log(`  ${amarelo('Modo simulado')} (não vai gravar nada)`);
  console.log();

  const barra = barraCompress();
  let resultados;
  try {
    resultados = await processar(alvo, {
      preset, codec, outputDir: output, substituir, minKb, dryRun,
      onProgress: (pct, status) => barra.atualizar(pct, status),
      onStatus: (s) => barra.status(s),
      onItem: (i, total, nome) => barra.item(i, total, nome),
    });
  } catch (err) {
    barra.fechar();
    mostrarErro('Erro na compressão', err);
    process.exit(1);
  }
  barra.fechar();

  if (dryRun) {
    console.log();
    console.log(amarelo('  Simulado - nenhum arquivo alterado:'));
    for (const r of resultados) {
      console.log(`  • ${basename(r.arquivo)} ${fraco(`(${r.tipo})`)}`);
    }
    console.log();
    return;
  }

  if (!resultados.length) {
    console.log(amarelo('  Nenhum arquivo encontrado.'));
    return;
  }

  console.log();
  console.log(negrito('  Arquivo                          Antes      Depois     Economia'));
  console.log(fraco('  ' + '─'.repeat(68)));
  for (const r of resultados) {
    const nome = basename(r.arquivo).slice(0, 32).padEnd(32);
    const antes = formatarTamanho(r.antes).padStart(9);
    let depois, eco;
    if (r.depois !== null) {
      depois = formatarTamanho(r.depois).padStart(10);
      eco = verde(`${r.poupanca.toFixed(1)}%`);
    } else {
      depois = '-'.padStart(10);
      eco = fraco(r.status);
    }
    console.log(`  ${nome} ${antes} ${depois}  ${eco}`);
  }

  const tot = resumo(resultados);
  console.log();
  console.log(verde('  ✅ Resumo da compressão'));
  console.log(`  ${negrito('Arquivos:')}  ${tot.total} (${verde(`${tot.ok} comprimidos`)}, ${amarelo(`${tot.semGanho} sem ganho`)}, ${fraco(`${tot.pulados} pulados`)}, ${tot.erros ? vermelho(`${tot.erros} erros`) : '0 erros'})`);
  console.log(`  ${negrito('Antes:')}     ${formatarTamanho(tot.antes)}`);
  console.log(`  ${negrito('Depois:')}    ${formatarTamanho(tot.depois)}`);
  console.log(`  ${negrito('Economia:')}  ${verde(`${tot.poupanca.toFixed(1)}%`)}`);
  console.log();
}

function mostrarAjuda() {
  console.log();
  console.log(negrito('BaixaAqui CLI - Baixe vídeos e músicas de qualquer plataforma'));
  console.log();
  console.log('Uso:');
  console.log(`  ${azul('baixaqui')}                          Abre o modo interativo`);
  console.log(`  ${azul('baixaqui dl <url> [opções]')}          Baixa um vídeo/áudio pela URL`);
  console.log(`  ${azul('baixaqui info <url>')}                 Analisa a URL e mostra informações`);
  console.log(`  ${azul('baixaqui compress <caminho> [opções]')}  Comprime vídeos/áudios ou gera zip`);
  console.log(`  ${azul('baixaqui check')}                      Verifica dependências instaladas`);
  console.log(`  ${azul('baixaqui --version')}                  Mostra a versão`);
  console.log(`  ${azul('baixaqui --help')}                     Mostra esta ajuda`);
  console.log();
  console.log('Opções do comando dl:');
  console.log(`  ${azul('-f, --format <mp3|mp4|mp4hd>')}  Formato de saída (padrão: mp4)`);
  console.log(`  ${azul('-o, --output <caminho>')}        Pasta de destino`);
  console.log(`  ${azul('-y, --yes')}                       Confirma download de álbum sem perguntar`);
  console.log();
  console.log('Opções do comando compress:');
  console.log(`  ${azul('-p, --preset <leve|balanceado|forte>')}  Nível de compressão (padrão: balanceado)`);
  console.log(`  ${azul('-o, --output <caminho>')}                Pasta de destino`);
  console.log(`  ${azul('-c, --codec <h264|h265>')}              Codec de vídeo (h265 comprime mais)`);
  console.log(`  ${azul('-m, --modo <midia|arquivo>')}            midia=reencoda | arquivo=gera zip`);
  console.log(`  ${azul('--formato <zip|7z>')}                   Formato do archive (padrão: zip)`);
  console.log(`  ${azul('--substituir')}                         Substitui os arquivos originais`);
  console.log(`  ${azul('--min-kb <N>')}                         Ignora arquivos menores que N KB`);
  console.log(`  ${azul('--sim')}                                Mostra o que faria sem alterar nada`);
  console.log(`  ${azul('--limpar')}                             Apaga o original após comprimir com sucesso`);
  console.log();
}

export async function cli() {
  const args = process.argv.slice(2);

  if (args.includes('--help') || args.includes('-h')) {
    mostrarAjuda();
    return;
  }

  if (args.includes('--version') || args.includes('-v')) {
    console.log(`BaixaAqui v${VERSAO}`);
    return;
  }

  const comando = args[0];

  if (!comando) {
    await modoInterativo();
    return;
  }

  switch (comando) {
    case 'dl': {
      const url = args[1];
      if (!url) {
        console.log(vermelho('URL não informada. Use: baixaqui dl <url>'));
        process.exit(2);
      }
      const formatoIdx = args.indexOf('-f');
      const formato = formatoIdx !== -1 ? args[formatoIdx + 1] : 'mp4';
      const outputIdx = args.indexOf('-o');
      const output = outputIdx !== -1 ? args[outputIdx + 1] : null;
      const confirmar = args.includes('-y') || args.includes('--yes');

      let qualidade = '2';
      if (formato === 'mp3') qualidade = '1';
      if (formato === 'mp4hd') qualidade = '3';

      await cmdDownload(url, formato, output, qualidade, confirmar);
      break;
    }
    case 'info': {
      const url = args[1];
      if (!url) {
        console.log(vermelho('URL não informada. Use: baixaqui info <url>'));
        process.exit(2);
      }
      await cmdInfo(url);
      break;
    }
    case 'check':
      await cmdCheck();
      break;
    case 'compress': {
      const alvo = args[1];
      if (!alvo) {
        console.log(vermelho('Caminho não informado. Use: baixaqui compress <caminho>'));
        process.exit(2);
      }
      const getOpt = (nome, padrao = null) => {
        const idx = args.indexOf(nome);
        return idx !== -1 && args[idx + 1] ? args[idx + 1] : padrao;
      };
      await cmdCompress(alvo, {
        preset: getOpt('-p', getOpt('--preset', 'balanceado')),
        output: getOpt('-o', getOpt('--output', null)),
        codec: getOpt('-c', getOpt('--codec', 'h264')),
        substituir: args.includes('--substituir'),
        limpar: args.includes('--limpar'),
        minKb: parseInt(getOpt('--min-kb', '0'), 10) || 0,
        dryRun: args.includes('--sim'),
        modo: getOpt('-m', getOpt('--modo', 'midia')),
        formato: getOpt('--formato', 'zip'),
      });
      break;
    }
    case 'interactive':
      await modoInterativo();
      break;
    default:
      console.log(vermelho(`Comando desconhecido: ${comando}`));
      mostrarAjuda();
      process.exit(1);
  }
}
