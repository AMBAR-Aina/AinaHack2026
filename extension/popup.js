const toggle = document.getElementById("enabled-toggle");
const engineSelect = document.getElementById("engine-select");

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
