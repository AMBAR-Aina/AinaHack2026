const API_URL = "https://fals.cat/v1/fact-checks";
const HEALTH_URL = "https://fals.cat/v1/health";
const STORAGE_CACHE_KEY = "falsVerdictCacheV3";
const LEGACY_STORAGE_CACHE_KEYS = ["falsVerdictCacheV2", "falcVerdictCacheV1"];
const CACHE_CLEARED_AT_KEY = "falsCacheClearedAt";
const MAX_CACHE_ENTRIES = 400;
const CACHE_TTL_MS = 24 * 60 * 60 * 1000;
const WARMUP_DEBOUNCE_MS = 60 * 1000;
const PERSIST_DEBOUNCE_MS = 400;

const resultCache = new Map();
const inFlightRequests = new Map();
let cacheLoadedPromise = null;
let persistTimerId = null;
let lastWarmupAtMs = 0;
let cacheEpoch = 0;

function normalizeCacheKey(text, engine) {
  return `${engine}:${text.trim().replace(/\s+/g, " ").toLowerCase()}`;
}

function clampDangerScore(rawScore) {
  let score = 0;
  if (typeof rawScore === "number" && Number.isFinite(rawScore)) {
    score = Math.round(Math.min(100, Math.max(0, rawScore)));
  }
  return score;
}

function normalizeFactCheckData(payload) {
  const source = payload && typeof payload === "object" ? payload : {};
  const claims = Array.isArray(source.claims) ? source.claims : [];
  const topic =
    typeof source.topic === "string" && source.topic.trim().length > 0
      ? source.topic.trim().toLowerCase()
      : "none";
  const dangerLevel =
    typeof source.danger_level === "string" && source.danger_level.trim().length > 0
      ? source.danger_level.trim().toLowerCase()
      : "none";
  const dangerScore = clampDangerScore(source.danger_score);
  return {
    claims,
    topic,
    danger_level: dangerLevel,
    danger_score: dangerScore,
  };
}

function loadPersistentCache() {
  if (!cacheLoadedPromise) {
    cacheLoadedPromise = new Promise((resolve) => {
      chrome.storage.local.get({ [STORAGE_CACHE_KEY]: {} }, (stored) => {
        const raw = stored[STORAGE_CACHE_KEY];
        const nowMs = Date.now();
        if (raw && typeof raw === "object") {
          for (const [key, entry] of Object.entries(raw)) {
            if (
              entry &&
              typeof entry.savedAt === "number" &&
              nowMs - entry.savedAt < CACHE_TTL_MS &&
              entry.data &&
              Array.isArray(entry.data.claims) &&
              typeof entry.data.topic === "string" &&
              typeof entry.data.danger_level === "string" &&
              typeof entry.data.danger_score === "number" &&
              Number.isFinite(entry.data.danger_score)
            ) {
              resultCache.set(key, {
                savedAt: entry.savedAt,
                data: normalizeFactCheckData(entry.data),
              });
            }
          }
        }
        resolve();
      });
    });
  }
  return cacheLoadedPromise;
}

function schedulePersistCache() {
  if (persistTimerId === null) {
    persistTimerId = setTimeout(() => {
      persistTimerId = null;
      const serialized = {};
      for (const [key, entry] of resultCache.entries()) {
        serialized[key] = entry;
      }
      chrome.storage.local.set({ [STORAGE_CACHE_KEY]: serialized });
    }, PERSIST_DEBOUNCE_MS);
  }
}

function storeInCache(key, data, requestEpoch) {
  if (requestEpoch === cacheEpoch) {
    if (resultCache.has(key)) {
      resultCache.delete(key);
    }
    while (resultCache.size >= MAX_CACHE_ENTRIES) {
      const oldestKey = resultCache.keys().next().value;
      resultCache.delete(oldestKey);
    }
    resultCache.set(key, { savedAt: Date.now(), data });
    schedulePersistCache();
  }
}

function resetMemoryCache() {
  cacheEpoch += 1;
  if (persistTimerId !== null) {
    clearTimeout(persistTimerId);
    persistTimerId = null;
  }
  resultCache.clear();
  inFlightRequests.clear();
  cacheLoadedPromise = Promise.resolve();
}

async function clearAllCaches() {
  resetMemoryCache();
  await new Promise((resolve) => {
    chrome.storage.local.remove([STORAGE_CACHE_KEY, ...LEGACY_STORAGE_CACHE_KEYS], () => {
      chrome.storage.local.set({ [CACHE_CLEARED_AT_KEY]: Date.now() }, () => {
        resolve();
      });
    });
  });
}

async function runWarmup() {
  const nowMs = Date.now();
  let warmed = false;
  if (nowMs - lastWarmupAtMs >= WARMUP_DEBOUNCE_MS) {
    lastWarmupAtMs = nowMs;
    const response = await fetch(HEALTH_URL, { method: "GET" });
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    warmed = true;
  }
  return { warmed };
}

async function runFactCheck(text, engine) {
  await loadPersistentCache();
  const normalizedEngine = engine === "bsc" ? "bsc" : "openai";
  const cacheKey = normalizeCacheKey(text, normalizedEngine);
  const cached = resultCache.get(cacheKey);
  if (cached && Date.now() - cached.savedAt < CACHE_TTL_MS) {
    return cached.data;
  }

  const existing = inFlightRequests.get(cacheKey);
  if (existing) {
    return existing;
  }

  const requestEpoch = cacheEpoch;
  const requestPromise = (async () => {
    const response = await fetch(API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        engine: normalizedEngine,
        response_language: "ca",
        fast_gate: true,
        fast: true,
        use_rss_context: true,
      }),
    });
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    const payload = await response.json();
    const data = normalizeFactCheckData(payload);
    storeInCache(cacheKey, data, requestEpoch);
    return data;
  })();

  inFlightRequests.set(cacheKey, requestPromise);
  try {
    return await requestPromise;
  } finally {
    if (inFlightRequests.get(cacheKey) === requestPromise) {
      inFlightRequests.delete(cacheKey);
    }
  }
}

chrome.storage.onChanged.addListener((changes, areaName) => {
  if (areaName === "local" && changes[STORAGE_CACHE_KEY]) {
    const nextValue = changes[STORAGE_CACHE_KEY].newValue;
    if (!nextValue || (typeof nextValue === "object" && Object.keys(nextValue).length === 0)) {
      resetMemoryCache();
    }
  }
});

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  let isAsync = false;
  if (message && message.type === "FALS_FACT_CHECK" && typeof message.text === "string") {
    runFactCheck(message.text, message.engine)
      .then((data) => sendResponse({ ok: true, data }))
      .catch((error) => sendResponse({ ok: false, error: String(error) }));
    isAsync = true;
  } else if (message && message.type === "FALS_WARMUP") {
    runWarmup()
      .then((data) => sendResponse({ ok: true, data }))
      .catch((error) => sendResponse({ ok: false, error: String(error) }));
    isAsync = true;
  } else if (message && message.type === "FALS_CLEAR_CACHE") {
    clearAllCaches()
      .then(() => sendResponse({ ok: true }))
      .catch((error) => sendResponse({ ok: false, error: String(error) }));
    isAsync = true;
  }
  return isAsync;
});
