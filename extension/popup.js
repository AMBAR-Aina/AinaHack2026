const FEEDBACK_TIMEOUT_MS = 2500;

const toggle = document.getElementById("fals-enabled-toggle");
const engineSelect = document.getElementById("fals-engine-select");
const clearCacheButton = document.getElementById("fals-clear-cache-btn");
const cacheFeedback = document.getElementById("fals-cache-feedback");
let feedbackTimerId = null;

function showFeedback(message, isError) {
  if (feedbackTimerId !== null) {
    clearTimeout(feedbackTimerId);
  }
  cacheFeedback.textContent = message;
  cacheFeedback.classList.toggle("fals-feedback-error", isError);
  feedbackTimerId = setTimeout(() => {
    feedbackTimerId = null;
    cacheFeedback.textContent = "";
    cacheFeedback.classList.remove("fals-feedback-error");
  }, FEEDBACK_TIMEOUT_MS);
}

chrome.storage.local.get({ enabled: true, engine: "openai" }, (stored) => {
  toggle.checked = Boolean(stored.enabled);
  engineSelect.value = stored.engine === "bsc" ? "bsc" : "openai";
});

toggle.addEventListener("change", () => {
  chrome.storage.local.set({ enabled: toggle.checked });
});

engineSelect.addEventListener("change", () => {
  chrome.storage.local.set({ engine: engineSelect.value });
});

clearCacheButton.addEventListener("click", () => {
  clearCacheButton.disabled = true;
  chrome.runtime.sendMessage({ type: "FALS_CLEAR_CACHE" }, (response) => {
    clearCacheButton.disabled = false;
    if (chrome.runtime.lastError || !response || !response.ok) {
      showFeedback("No s'ha pogut buidar la memòria cau.", true);
    } else {
      showFeedback("Memòria cau buidada. Els tuits es tornaran a verificar.", false);
    }
  });
});
