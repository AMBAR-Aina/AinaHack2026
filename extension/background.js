const API_URL = "https://ainahack2026.vercel.app/v1/fact-checks";
const MAX_CACHE_ENTRIES = 250;

const resultCache = new Map();
const inFlightRequests = new Map();

function normalizeCacheKey(text, engine) {
  return `${engine}:${text.trim().replace(/\s+/g, " ").toLowerCase()}`;
}

function storeInCache(key, value) {
  if (resultCache.size >= MAX_CACHE_ENTRIES) {
    const oldestKey = resultCache.keys().next().value;
    resultCache.delete(oldestKey);
  }
  resultCache.set(key, value);
}

async function runFactCheck(text, engine) {
  const normalizedEngine = engine === "bsc" ? "bsc" : "openai";
  const cacheKey = normalizeCacheKey(text, normalizedEngine);
  const cached = resultCache.get(cacheKey);
  if (cached) {
    return cached;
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
