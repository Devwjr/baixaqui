#!/usr/bin/env node
import { cli } from './cli.js';

try {
  cli();
} catch (err) {
  if (err.code === 'ERR_INVALID_ARG_TYPE') {
    process.exit(1);
  }
  if (err.message && err.message.includes('KeyboardInterrupt')) {
    console.log('\n[yellow]Cancelado.[/yellow]');
    process.exit(130);
  }
  console.error(err);
  process.exit(1);
}
