export function formatarDuracao(segundos) {
  if (!segundos) return 'N/A';
  const h = Math.floor(segundos / 3600);
  const m = Math.floor((segundos % 3600) / 60);
  const s = segundos % 60;
  if (h > 0) return `${h}:${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
  return `${m}:${s.toString().padStart(2, '0')}`;
}

export function formatarTamanho(bytes) {
  if (!bytes) return 'Tamanho desconhecido';
  const mb = bytes / (1024 * 1024);
  if (mb >= 1024) return `${(mb / 1024).toFixed(1)} GB`;
  if (mb >= 1) return `${mb.toFixed(1)} MB`;
  return `${(bytes / 1024).toFixed(0)} KB`;
}

export function ehUrl(texto) {
  const t = (texto || '').trim();
  return t.startsWith('http://') || t.startsWith('https://');
}

export function extrairErro(stderr) {
  if (!stderr) return 'Erro desconhecido';
  const linhas = stderr.split('\n').map(l => l.trim()).filter(l => l.length > 0);
  const erros = linhas.filter(l => l.startsWith('ERROR:'));
  if (erros.length > 0) {
    return erros[erros.length - 1].replace(/^ERROR:\s*/, '');
  }
  const ignorar = ['WARNING:', 'NOTE:', '[debug]'];
  const uteis = linhas.filter(l => !ignorar.some(i => l.startsWith(i)));
  return uteis.length > 0 ? uteis[uteis.length - 1] : linhas[linhas.length - 1];
}
