import { execSync } from 'child_process';
import { homedir } from 'os';
import { join } from 'path';

export function getSO() {
  const p = process.platform;
  if (p === 'win32') return 'windows';
  if (p === 'darwin') return 'mac';
  return 'linux';
}

export function getDefaultDownloadDir() {
  const so = getSO();
  const home = homedir();

  if (so === 'windows' || so === 'mac') {
    const downloads = join(home, 'Downloads');
    return downloads;
  }

  const xdg = process.env.XDG_DOWNLOAD_DIR;
  if (xdg) return xdg;
  const downloads = join(home, 'Downloads');
  return downloads;
}

export function checkYtDlp() {
  try {
    execSync('yt-dlp --version', { stdio: 'pipe' });
    return true;
  } catch (_) {
    return false;
  }
}

export function getYtDlpPath() {
  return 'yt-dlp';
}

export function checkFFmpeg() {
  try {
    execSync('ffmpeg -version', { stdio: 'pipe' });
    return true;
  } catch (_) {
    return false;
  }
}

export function getFFmpegPath() {
  try {
    return execSync('which ffmpeg', { stdio: 'pipe' }).toString().trim() || 'não encontrado';
  } catch (_) {
    return 'não encontrado';
  }
}

export function getYtDlpVersion() {
  if (!checkYtDlp()) return 'não encontrado';
  try {
    return execSync('yt-dlp --version', { stdio: 'pipe' }).toString().trim() || 'desconhecida';
  } catch (_) {
    return 'desconhecida';
  }
}

export function getRuntimeJS() {
  const runtimes = ['deno', 'node'];
  for (const r of runtimes) {
    try {
      execSync(`${r} --version`, { stdio: 'pipe' });
      return r;
    } catch (_) {}
  }
  return 'nenhum';
}
