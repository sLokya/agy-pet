/**
 * Standalone Antigravity sidecar for Agy-Pet:
 * 1. Samples native Antigravity LS telemetry (zero dependency on agy-telemetry).
 * 2. Auto-launches the PySide6 desktop pet using relative paths (.venv preferred, system pythonw fallback).
 * 3. Passes its own PID via --watch-pid so Agy-Pet cleanly exits when Antigravity stops this sidecar,
 *    while respecting manual user quit from the tray menu until the next Antigravity restart.
 */

import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { hasLsEnv, sampleAndWritePetSnapshot } from './sampler.mjs';

const THIS_DIR = dirname(fileURLToPath(import.meta.url));
const PLUGIN_ROOT = dirname(dirname(THIS_DIR));
const PET_ENTRY = join(PLUGIN_ROOT, 'main.py');

function resolvePythonw() {
  const candidates = [
    join(PLUGIN_ROOT, '.venv', 'Scripts', 'pythonw.exe'),
    join(PLUGIN_ROOT, '.venv', 'Scripts', 'python.exe'),
    'pythonw',
    'python',
  ];
  for (const bin of candidates) {
    if (!bin.includes('\\') && !bin.includes('/')) return bin;
    if (existsSync(bin)) return bin;
  }
  return 'pythonw';
}

let sampleBusy = false;
let lastSampleErr = '';

function launchPet() {
  if (!existsSync(PET_ENTRY)) {
    console.error(`[agy-pet] entry not found: ${PET_ENTRY}`);
    return;
  }
  const bin = resolvePythonw();
  console.log(`[agy-pet] launching desktop companion: ${bin} ${PET_ENTRY} --watch-pid ${process.pid}`);
  const child = spawn(bin, [PET_ENTRY, '--watch-pid', String(process.pid)], {
    cwd: PLUGIN_ROOT,
    windowsHide: true,
    stdio: 'ignore',
    detached: true,
  });
  child.on('error', (err) => {
    console.error(`[agy-pet] failed to spawn ${bin}: ${err.message}`);
  });
  child.unref();
}

async function runSampleTick() {
  if (sampleBusy || !hasLsEnv()) return;
  sampleBusy = true;
  try {
    await sampleAndWritePetSnapshot();
    if (lastSampleErr) {
      console.log('[agy-pet] LS telemetry sampling recovered');
      lastSampleErr = '';
    }
  } catch (err) {
    const msg = err?.message || String(err);
    if (msg !== lastSampleErr) {
      console.error(`[agy-pet] sample error: ${msg}`);
      lastSampleErr = msg;
    }
  } finally {
    sampleBusy = false;
  }
}

function shutdown(signal) {
  console.log(`[agy-pet] sidecar stopping (${signal}); desktop pet will follow via --watch-pid ${process.pid}`);
  process.exit(0);
}

process.on('SIGTERM', () => shutdown('SIGTERM'));
process.on('SIGINT', () => shutdown('SIGINT'));

console.log(`[agy-pet] sidecar ready (pid=${process.pid}, lsEnv=${hasLsEnv()})`);
runSampleTick();
launchPet();
// Keep event loop alive until Antigravity terminates the sidecar
setInterval(runSampleTick, 3500);
