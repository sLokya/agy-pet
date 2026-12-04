import { mkdirSync, renameSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';

const STATE_FILE = join(homedir(), '.gemini', 'antigravity', 'scratch', 'agy_pet_live_state.json');
const eventType = process.argv[2] || 'UNKNOWN';

let raw = '';
process.stdin.setEncoding('utf-8');
process.stdin.on('data', (chunk) => {
  raw += chunk;
});
process.stdin.on('end', () => {
  try {
    const payload = raw.trim() ? JSON.parse(raw) : {};
    mkdirSync(dirname(STATE_FILE), { recursive: true });
    const state = {
      eventType,
      timestampMs: Date.now(),
      conversationId: payload.conversationId || '',
      modelName: payload.modelName || '',
      invocationNum: payload.invocationNum ?? null,
      stepIdx: payload.stepIdx ?? null,
      toolName: payload.toolCall?.name || null,
      terminationReason: payload.terminationReason || null,
      fullyIdle: payload.fullyIdle ?? null,
    };
    const tmp = `${STATE_FILE}.tmp`;
    writeFileSync(tmp, JSON.stringify(state), 'utf-8');
    renameSync(tmp, STATE_FILE);
  } catch {
    // Never interrupt agent execution on passive telemetry hook failure
  }
  process.stdout.write('{}\n');
});
