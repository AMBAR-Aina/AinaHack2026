const API_URL = "https://ainahack2026.vercel.app/v1/fact-checks";
const STORAGE_CACHE_KEY = "falcVerdictCacheV1";
const MAX_CACHE_ENTRIES = 300;
const CACHE_TTL_MS = 24 * 60 * 60 * 1000;

const resultCache = new Map();
const inFlightRequests = new Map();
let cacheLoadedPromise = null;
let persistTimer = null;

function normalizeCacheKey(text, engine) {
  return `${engine}:${text.trim().replace(/\s+/g, " ").toLowerCase()}`;
}

function loadPersistentCache() {
  if (!cacheLoadedPromise) {
    cacheLoadedPromise = new Promise((resolve) => {
      chrome.storage.local.get({ [STORAGE_CACHE_KEY]: {} }, (stored) => {
        const raw = stored[STORAGE_CACHE_KEY];
        const now = Date.now();
        if (raw && typeof raw === "object") {
          for (const [key, entry] of Object.entries(raw)) {
            if (
              entry &&
              typeof entry.savedAt === "number" &&
              now - entry.savedAt < CACHE_TTL_MS &&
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
  if (persistTimer !== null) {
    return;
  }
  persistTimer = setTimeout(() => {
    persistTimer = null;
    const serialized = {};
    for (const [key, entry] of resultCache.entries()) {
      serialized[key] = entry;
    }
    chrome.storage.local.set({ [STORAGE_CACHE_KEY]: serialized });
  }, 400);
}

function storeInCache(key, data) {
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

  const requestPromise = (async () => {
    const response = await fetch(API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        engine: normalizedEngine,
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
    storeInCache(cacheKey, data);
    return data;
  })();

  inFlightRequests.set(cacheKey, requestPromise);
  try {
    return await requestPromise;
  } finally {
    inFlightRequests.delete(cacheKey);
  }
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message && message.type === "FALC_FACT_CHECK" && typeof message.text === "string") {
    runFactCheck(message.text, message.engine)
      .then((data) => sendResponse({ ok: true, data }))
      .catch((error) => sendResponse({ ok: false, error: String(error) }));
    return true;
  }
  return false;
});
