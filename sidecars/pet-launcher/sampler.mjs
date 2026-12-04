/**
 * Lightweight standalone Antigravity LS RPC sampler for Agy-Pet.
 * Writes a compact (~3 KB) snapshot to ~/.gemini/antigravity/scratch/agy_pet_snapshot.json
 * with zero dependency on agy-telemetry.
 */

import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';

const AGY_DIR = join(homedir(), '.gemini', 'antigravity');
const ANNOTATIONS_DIR = join(AGY_DIR, 'annotations');
const SCRATCH_DIR = join(AGY_DIR, 'scratch');
export const PET_SNAPSHOT_FILE = join(SCRATCH_DIR, 'agy_pet_snapshot.json');
const PET_LIVE_STATE_FILE = join(SCRATCH_DIR, 'agy_pet_live_state.json');

const LS_ADDR = process.env.ANTIGRAVITY_LS_ADDRESS || '';
const CSRF_TOKEN = process.env.ANTIGRAVITY_CSRF_TOKEN || '';

const RECENT_WINDOW_MS = 10 * 60 * 1000;
const RUNNING_MAX_AGE_MS = 180 * 1000;

let modelMapCache = new Map();
let modelMapFetchedAt = 0;

export function hasLsEnv() {
  return Boolean(LS_ADDR && CSRF_TOKEN);
}

async function callLsRpc(method, payload = {}) {
  const res = await fetch(
    `http://${LS_ADDR}/exa.language_server_pb.LanguageServerService/${method}`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'x-codeium-csrf-token': CSRF_TOKEN,
      },
      body: JSON.stringify(payload),
    }
  );
  if (!res.ok) {
    throw new Error(`RPC ${method} failed (${res.status})`);
  }
  return res.json();
}

function parseDurationSec(dur) {
  if (!dur || typeof dur !== 'string') return 0;
  const s = dur.trim();
  if (s.endsWith('ms')) return parseFloat(s.slice(0, -2)) / 1000;
  if (s.endsWith('s')) return parseFloat(s.slice(0, -1));
  return parseFloat(s) || 0;
}

function extractWorkspaceLabel(workspaces) {
  if (!Array.isArray(workspaces) || workspaces.length === 0) return '';
  const uri = workspaces[0]?.workspaceFolderAbsoluteUri || '';
  if (!uri) return '';
  const decoded = decodeURIComponent(uri).replace(/\/+$/, '');
  const parts = decoded.split(/[\\/]/);
  return parts[parts.length - 1] || '';
}

function readAnnotationTitle(convId) {
  try {
    const p = join(ANNOTATIONS_DIR, `${convId}.pbtxt`);
    if (!existsSync(p)) return convId.slice(0, 8);
    const m = readFileSync(p, 'utf-8').match(/title:\s*"([^"]+)"/);
    return m ? m[1] : convId.slice(0, 8);
  } catch {
    return convId.slice(0, 8);
  }
}

function readLiveHook() {
  try {
    if (!existsSync(PET_LIVE_STATE_FILE)) return null;
    return JSON.parse(readFileSync(PET_LIVE_STATE_FILE, 'utf-8'));
  } catch {
    return null;
  }
}

async function getModelCatalog(nowMs) {
  if (modelMapCache.size > 0 && nowMs - modelMapFetchedAt < 30_000) {
    return modelMapCache;
  }
  const map = new Map();
  try {
    const data = await callLsRpc('GetCascadeModelConfigData', {});
    for (const item of data?.clientModelConfigs || []) {
      const key = item?.modelOrAlias?.model || item?.modelOrAlias?.alias || '';
      if (!key) continue;
      map.set(key, {
        modelId: item.modelId || key,
        label: item.label || item.modelId || key,
        remainingFraction: item.quotaInfo?.remainingFraction ?? null,
        resetTime: item.quotaInfo?.resetTime || null,
      });
    }
    if (map.size > 0) {
      modelMapCache = map;
      modelMapFetchedAt = nowMs;
    }
  } catch {
    // keep cached catalog
  }
  return modelMapCache;
}

async function fetchGeminiQuota(modelCatalog) {
  const quota = {
    fiveHourPct: null,
    fiveHourReset: null,
    weeklyPct: null,
    weeklyReset: null,
  };
  try {
    const res = await callLsRpc('RetrieveUserQuotaSummary', {});
    const groups = res?.response?.groups || res?.groups || [];
    const geminiGroup = groups.find((g) =>
      String(g?.displayName || '').toLowerCase().includes('gemini')
    );
    if (geminiGroup && Array.isArray(geminiGroup.buckets)) {
      const b5h = geminiGroup.buckets.find(
        (b) => b.window === '5h' || String(b.bucketId || '').endsWith('5h')
      );
      const bWk = geminiGroup.buckets.find(
        (b) => b.window === 'weekly' || String(b.bucketId || '').endsWith('weekly')
      );
      if (b5h && typeof b5h.remainingFraction === 'number') {
        quota.fiveHourPct = +(b5h.remainingFraction * 100).toFixed(2);
        quota.fiveHourReset = b5h.resetTime || null;
      }
      if (bWk && typeof bWk.remainingFraction === 'number') {
        quota.weeklyPct = +(bWk.remainingFraction * 100).toFixed(2);
        quota.weeklyReset = bWk.resetTime || null;
      }
    }
  } catch {
    // fallback to model catalog quotaInfo below
  }

  if (quota.fiveHourPct === null) {
    for (const entry of modelCatalog.values()) {
      if (/gemini/i.test(entry.label || entry.modelId) && typeof entry.remainingFraction === 'number') {
        quota.fiveHourPct = +(entry.remainingFraction * 100).toFixed(2);
        quota.fiveHourReset = entry.resetTime || null;
        break;
      }
    }
  }
  return quota;
}

async function fetchActiveMetrics(convId, modelCatalog) {
  const empty = {
    modelLabel: '--',
    exactModelId: '',
    responseModel: '',
    streamingTps: 0,
    effectiveTps: 0,
    ttftSec: 0,
    totalSec: 0,
    cacheHitRate: 0,
    contextUsed: 0,
    maxContext: 0,
    outputTokens: 0,
    totalTokens: 0,
    retries: 0,
    rateLimitRetries: 0,
    hasRouteMismatch: false,
    turnId: '',
  };
  if (!convId) return empty;

  try {
    const res = await callLsRpc('GetCascadeTrajectoryGeneratorMetadata', { cascadeId: convId });
    const list = Array.isArray(res?.generatorMetadata) ? res.generatorMetadata : [];
    if (list.length === 0) return empty;

    const latest = list[list.length - 1];
    const cm = latest?.chatModel || {};
    const usage = cm.usage || {};
    const billedEnum = usage.model || cm.model || '';
    const cat = modelCatalog.get(billedEnum) || modelCatalog.get(cm.model || '');

    const inputTokens = parseInt(usage.inputTokens || '0', 10) || 0;
    const outputTokens = parseInt(usage.outputTokens || '0', 10) || 0;
    const cacheReadTokens = parseInt(usage.cacheReadTokens || '0', 10) || 0;
    const ctxMeta = cm.chatStartMetadata?.contextWindowMetadata || {};
    const contextUsed = ctxMeta.estimatedTokensUsed || inputTokens + cacheReadTokens;
    const maxContext = ctxMeta.maxContextTokens || 0;
    const totalPrompt = inputTokens + cacheReadTokens;
    const cacheHitRate = totalPrompt > 0 ? +((cacheReadTokens / totalPrompt) * 100).toFixed(1) : 0;

    const ttftSec = parseDurationSec(cm.timeToFirstToken);
    const streamSec = parseDurationSec(cm.streamingDuration);
    const totalSec = +(ttftSec + streamSec).toFixed(2);
    const effectiveTps = totalSec > 0.05 ? +(outputTokens / totalSec).toFixed(1) : 0;
    const streamingTps = streamSec > 0.4 && outputTokens > 0 ? +(outputTokens / streamSec).toFixed(1) : effectiveTps;

    const retryInfos = Array.isArray(cm.retryInfos) ? cm.retryInfos : [];
    let rateLimitRetries = 0;
    let retries = 0;
    for (const r of retryInfos) {
      const err = String(r?.error || '');
      const reason = String(r?.retryReason || '');
      if (!err && !reason) continue;
      if (/canceled by user|context canceled/i.test(err) || reason.includes('NON_RECOVERABLE')) continue;
      retries++;
      if (/429|resource_exhausted|rate.?limit|quota|too many requests|overloaded/i.test(err)) {
        rateLimitRetries++;
      }
    }

    const stepIndices = Array.isArray(latest?.stepIndices) ? latest.stepIndices : [];
    return {
      modelLabel: cm.modelDisplayName || cat?.label || cm.responseModel || billedEnum || '--',
      exactModelId: cm.modelName || cat?.modelId || cm.responseModel || billedEnum || '',
      responseModel: cm.responseModel || '',
      streamingTps,
      effectiveTps,
      ttftSec: +ttftSec.toFixed(2),
      totalSec,
      cacheHitRate,
      contextUsed,
      maxContext,
      outputTokens,
      totalTokens: inputTokens + cacheReadTokens + outputTokens,
      retries,
      rateLimitRetries,
      hasRouteMismatch: Boolean(cm.model && usage.model && cm.model !== usage.model),
      turnId: `${convId}:step:${stepIndices[0] ?? list.length}`,
    };
  } catch {
    return empty;
  }
}

export async function sampleAndWritePetSnapshot() {
  if (!hasLsEnv()) return;
  const nowMs = Date.now();
  const modelCatalog = await getModelCatalog(nowMs);
  const [geminiQuota, trajRes] = await Promise.all([
    fetchGeminiQuota(modelCatalog),
    callLsRpc('GetAllCascadeTrajectories', {}).catch(() => ({ trajectorySummaries: {} })),
  ]);

  const summaries = trajRes?.trajectorySummaries || {};
  const hook = readLiveHook();
  const hookConvId = hook?.conversationId || '';
  const hookAgeMs = hook?.timestampMs ? nowMs - hook.timestampMs : 999_999;

  const tasks = [];
  let activeSessions = 0;
  let activeSubagents = 0;

  for (const [cid, info] of Object.entries(summaries)) {
    const mtimeMs = info?.lastModifiedTime ? new Date(info.lastModifiedTime).getTime() : 0;
    const ageMs = mtimeMs > 0 ? Math.max(0, nowMs - mtimeMs) : 999_999_999;
    let isRunning = info?.status === 'CASCADE_RUN_STATUS_RUNNING' && ageMs <= RUNNING_MAX_AGE_MS;

    if (cid === hookConvId && hookAgeMs < 20_000) {
      if (hook.eventType === 'Stop') isRunning = false;
      else if (hook.eventType === 'PreInvocation' || hook.eventType === 'PostToolUse') isRunning = true;
    }

    const parentId = info?.trajectoryMetadata?.parentConversationId || '';
    const subRole = info?.trajectoryMetadata?.subagentSpec?.role || '';
    const isSubagent = Boolean(parentId || subRole);

    if (isRunning) {
      if (isSubagent) activeSubagents++;
      else activeSessions++;
    }

    if (isRunning || ageMs <= RECENT_WINDOW_MS) {
      const title =
        (isSubagent && subRole) ||
        info?.annotations?.title ||
        info?.summary ||
        readAnnotationTitle(cid);
      tasks.push({
        conversationId: cid,
        title,
        workspaceLabel: extractWorkspaceLabel(info?.workspaces),
        engine: 'AGY',
        isSubagent,
        subagentRole: subRole,
        isRunning,
        status: isRunning ? 'RUNNING' : 'DONE',
        stepCount: info?.stepCount || 1,
        ageSec: Math.floor(ageMs / 1000),
        updatedAtMs: mtimeMs,
      });
    }
  }

  tasks.sort((a, b) => {
    if (a.isRunning !== b.isRunning) return a.isRunning ? -1 : 1;
    if (a.isSubagent !== b.isSubagent) return a.isSubagent ? 1 : -1;
    return a.ageSec - b.ageSec;
  });

  // Choose target active conversation
  let targetTask =
    (hookConvId && hookAgeMs < 300_000 && tasks.find((t) => t.conversationId === hookConvId)) ||
    tasks.find((t) => t.isRunning && !t.isSubagent) ||
    tasks.find((t) => !t.isSubagent) ||
    tasks[0] ||
    null;

  const activeConvId = targetTask?.conversationId || hookConvId || '';
  const activeMetrics = await fetchActiveMetrics(activeConvId, modelCatalog);

  const payload = {
    version: 1,
    timestampMs: nowMs,
    source: 'agy-pet-standalone',
    activeConversationId: activeConvId,
    activeTitle: targetTask?.title || (activeConvId ? readAnnotationTitle(activeConvId) : '等待会话'),
    workspaceLabel: targetTask?.workspaceLabel || '',
    isRunning: Boolean(targetTask?.isRunning),
    activeSessionsCount: activeSessions,
    activeSubagentsCount: activeSubagents,
    activeMetrics,
    quotas: {
      gemini: geminiQuota,
    },
    parallelTasks: tasks.slice(0, 6).map((t) => ({
      ...t,
      modelLabel: t.conversationId === activeConvId ? activeMetrics.modelLabel : 'Gemini',
      elapsedSec: t.conversationId === activeConvId ? activeMetrics.totalSec : 0,
    })),
  };

  mkdirSync(dirname(PET_SNAPSHOT_FILE), { recursive: true });
  const tmp = `${PET_SNAPSHOT_FILE}.tmp`;
  writeFileSync(tmp, JSON.stringify(payload), 'utf-8');
  renameSync(tmp, PET_SNAPSHOT_FILE);
}
