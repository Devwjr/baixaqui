export const VERSION = '2.0.0';

export const LOGO = `
  ___              _           _     _
 | _ \\___ __ _| |_ __ _| |__ | |__ (_)___
 |   / -_) _\` |  _/ _\` | '_ \\| '_ \\| / -_)
 |_|_\\___\\__,_|\\__\\__,_|_.__|_.__/_|\\___|
`;

export const TAGLINE = 'Baixe v\u00eddeos e m\u00fasicas de qualquer plataforma';
export const SEPARADOR = '─'.repeat(50);

export function printBanner(console) {
  console.log();
  console.log('\x1b[36m\x1b[1m' + LOGO.trim() + '\x1b[0m');
  console.log(`\x1b[2m  ${TAGLINE}\x1b[0m`);
  console.log(`\x1b[2m  v${VERSION} | Windows / Linux / Mac\x1b[0m`);
  console.log();
}
