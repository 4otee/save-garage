let enginePort = null;

function ensureEngineRunning() {
  if (!enginePort) {
    enginePort = chrome.runtime.connectNative("com.savegarage.engine");
    enginePort.onDisconnect.addListener(() => {
      console.log("Save Garage engine disconnected:", chrome.runtime.lastError?.message);
      enginePort = null;
    });
  }
}

chrome.action.onClicked.addListener(() => {
  ensureEngineRunning();
  setTimeout(() => {
    chrome.tabs.create({ url: "http://127.0.0.1:7283" });
  }, 600);
});
