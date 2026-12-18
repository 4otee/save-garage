let enginePort = null;

function ensureEngineRunning() {
  if (!enginePort) {
    enginePort = chrome.runtime.connectNative("com.savegarage.engine");
    enginePort.onDisconnect.addListener(() => {
      enginePort = null;
    });
  }
}

async function syncXboxSessionFromBrowser() {
  try {
    const cookies = await chrome.cookies.getAll({ domain: "xbox.com" });
    let xstsToken = null;
    let uhs = null;
    let xuid = "";
    let gamertag = "";

    for (const c of cookies) {
      let val = decodeURIComponent(c.value || "");
      if (val.includes("XBL3.0") || val.includes("Token") || val.includes("uhs")) {
        try {
          const parsed = JSON.parse(val);
          const tok = parsed.Token || parsed.token || parsed.xstsToken;
          const claims = (parsed.DisplayClaims && parsed.DisplayClaims.xui && parsed.DisplayClaims.xui[0]) || parsed;
          if (tok && (claims.uhs || parsed.uhs)) {
            xstsToken = tok;
            uhs = claims.uhs || parsed.uhs;
            xuid = claims.xid || parsed.xuid || "";
            gamertag = claims.gtg || parsed.gamertag || "";
            break;
          }
        } catch (_) {}
      }
    }

    if (xstsToken && uhs) {
      await fetch("http://127.0.0.1:7283/api/xbox-cloud/chromesession", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ xuid, gamertag, uhs, xsts_token: xstsToken })
      });
    }
  } catch (err) {
    console.log("Xbox browser session sync check:", err);
  }
}

chrome.action.onClicked.addListener(() => {
  ensureEngineRunning();
  setTimeout(async () => {
    await syncXboxSessionFromBrowser();
    chrome.tabs.create({ url: "http://127.0.0.1:7283" });
  }, 700);
});

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (changeInfo.status === "complete" && tab.url && tab.url.includes("xbox.com")) {
    syncXboxSessionFromBrowser();
  }
});
