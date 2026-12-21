const toggle = document.getElementById("enabled");

function render(s) {
  document.getElementById("s-total").textContent = String(s?.total ?? 0);
  document.getElementById("s-up").textContent = String(s?.uplifting ?? 0);
  document.getElementById("s-neu").textContent = String(s?.neutral ?? 0);
  document.getElementById("s-dis").textContent = String(s?.distressing ?? 0);
  document.getElementById("s-load").textContent = String(s?.loadedHigh ?? 0);
  document.getElementById("s-cb").textContent = String(s?.clickbaitHigh ?? 0);
}

chrome.storage.local.get({ enabled: true }, (cfg) => {
  toggle.checked = !!cfg.enabled;
});

chrome.tabs.query({ active: true, currentWindow: true }, ([tab]) => {
  if (!tab?.id) return;
  chrome.tabs.sendMessage(tab.id, { type: "pn:stats" }, (res) => {
    if (!chrome.runtime.lastError && res) render(res);
  });
});

toggle.addEventListener("change", () => {
  const enabled = toggle.checked;
  chrome.storage.local.set({ enabled });
  chrome.tabs.query({ active: true, currentWindow: true }, ([tab]) => {
    if (!tab?.id) return;
    chrome.tabs.sendMessage(tab.id, { type: "pn:toggle", enabled });
  });
});
