/**
 * Standalone Antigravity sidecar for Agy-Pet:
 * 1. Samples native Antigravity LS telemetry (zero dependency on agy-telemetry).
 * 2. Launches the PySide6 desktop pet using relative paths (.venv preferred, system pythonw fallback).
 * 3. Respects manual user quit without respawn loops, and cleanly exits when Antigravity closes.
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

let petChild = null;
let sampleBusy = false;

function launchPet() {
  if (!existsSync(PET_ENTRY)) return;
  const bin = resolvePythonw();
  petChild = spawn(bin, [PET_ENTRY, '--watch-pid', String(process.pid)], {
    cwd: PLUGIN_ROOT,
    windowsHide: true,
    stdio: 'ignore',
    detached: false,
  });
  petChild.on('exit', () => {
    // Respect manual user exit from tray menu until next Antigravity restart
    petChild = null;
  });
  petChild.on('error', () => {
    petChild = null;
  });
}

async function runSampleTick() {
  if (sampleBusy || !hasLsEnv()) return;
  sampleBusy = true;
  try {
    await sampleAndWritePetSnapshot();
  } catch {
    // Ignore transient RPC glitches during startup/shutdown
  } finally {
    sampleBusy = false;
  }
}

function shutdown() {
  if (petChild && !petChild.killed) {
    try {
      petChild.kill();
    } catch {
      // ignore
    }
  }
  process.exit(0);
}

process.on('SIGTERM', shutdown);
process.on('SIGINT', shutdown);
process.stdin.on('end', shutdown);
process.stdin.resume();

runSampleTick();
launchPet();
setInterval(runSampleTick, 3500);
