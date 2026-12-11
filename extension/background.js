const API_URL = "https://fals.cat/v1/fact-checks";
const HEALTH_URL = "https://fals.cat/v1/health";
const STORAGE_CACHE_KEY = "falsVerdictCacheV2";
const LEGACY_STORAGE_CACHE_KEY = "falcVerdictCacheV1";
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
              Array.isArray(entry.data.claims)
            ) {
              resultCache.set(key, entry);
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
    chrome.storage.local.remove([STORAGE_CACHE_KEY, LEGACY_STORAGE_CACHE_KEY], () => {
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
    const claims = Array.isArray(payload.claims) ? payload.claims : [];
    const data = { claims };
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
