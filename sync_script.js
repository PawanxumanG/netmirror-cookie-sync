// Remote OTA Sync Script for NetMirror APK
// Hosted at: https://raw.githubusercontent.com/PawanxumanG/netmirror-cookie-sync/main/sync_script.js
// Executed inside the app's hidden WebView using window.NMBridge

(async function () {
    const DOMAIN = "net52.cc";
    const UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 /OS.Gatu v3.0";
    const APP_PKG = "app.netmirror.netmirrornew";
    const MAX_AGE_HOURS = 12;

    try {
        // 1. Check existing Firebase token age & live validity
        const fbRaw = window.NMBridge.httpGet(
            "https://shinzoverseapk-default-rtdb.firebaseio.com/netmirror_cookie.json",
            JSON.stringify({ "Accept": "application/json" })
        );
        const fbRes = JSON.parse(fbRaw);
        if (fbRes.status === 200 && fbRes.body) {
            const data = JSON.parse(fbRes.body);
            const updatedAt = data.updated_at || 0;
            const ageHours = (Date.now() / 1000 - updatedAt) / 3600;
            if (data.cookie && data.cookie.includes("t_hash_t=") && ageHours < MAX_AGE_HOURS) {
                const checkRaw = window.NMBridge.httpGet(
                    `https://${DOMAIN}/mobile/home?app=1`,
                    JSON.stringify({
                        "User-Agent": UA,
                        "X-Requested-With": APP_PKG,
                        "Cookie": data.cookie
                    })
                );
                const checkRes = JSON.parse(checkRaw);
                if (checkRes.body && checkRes.body.length > 5000 && !checkRes.body.includes("data-addhash")) {
                    window.NMBridge.log("Firebase token is fresh (" + ageHours.toFixed(1) + "h) & valid. Skipping sync.");
                    return;
                }
                window.NMBridge.log("Firebase token rejected by server. Forcing refresh...");
            }
        }

        window.NMBridge.log("Token expired or >= " + MAX_AGE_HOURS + "h old. Starting background refresh...");
        if (window.NMBridge.showSyncOverlay) {
            window.NMBridge.showSyncOverlay(36);
        }

        // 2. Fetch mobile home page to get data-addhash
        const homeRaw = window.NMBridge.httpGet(
            `https://${DOMAIN}/mobile/home?app=1`,
            JSON.stringify({
                "User-Agent": UA,
                "X-Requested-With": APP_PKG,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
            })
        );
        const homeRes = JSON.parse(homeRaw);
        if (homeRes.status !== 200 || !homeRes.body) {
            window.NMBridge.log("Failed to load home page: " + homeRes.status);
            if (window.NMBridge.hideSyncOverlay) window.NMBridge.hideSyncOverlay();
            return;
        }

        const hashMatch = homeRes.body.match(/data-addhash=["']([^"']+)["']/);
        if (!hashMatch) {
            window.NMBridge.log("No data-addhash found.");
            if (window.NMBridge.hideSyncOverlay) window.NMBridge.hideSyncOverlay();
            return;
        }
        const addhash = hashMatch[1];
        window.NMBridge.log("Got addhash: " + addhash);

        const vsiteMatch = homeRes.body.match(/var\s+Vsite2\s*=\s*["']([^"']+)["']/);
        const vsite = vsiteMatch ? vsiteMatch[1].trim() : "userver";

        const quryMatch = homeRes.body.match(/var\s+Qury\s*=\s*["']([^"']+)["']/);
        const qury = quryMatch ? quryMatch[1].trim() : "ffr455";

        // 3. Register ad click with userver
        const userverUrl = `https://${vsite}.${DOMAIN}/?${qury}=${encodeURIComponent(addhash)}&a=y&t=${Date.now() / 1000}`;
        window.NMBridge.httpGet(userverUrl, JSON.stringify({
            "User-Agent": UA,
            "Referer": `https://${DOMAIN}/`
        }));

        // 4. Poll verify2.php until "All Done"
        let verifiedCookie = null;
        for (let i = 0; i < 25; i++) {
            window.NMBridge.sleep(2500);
            const vRaw = window.NMBridge.httpPost(
                `https://${DOMAIN}/mobile/verify2.php`,
                `verify=${encodeURIComponent(addhash)}`,
                JSON.stringify({
                    "User-Agent": UA,
                    "X-Requested-With": "XMLHttpRequest",
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Referer": `https://${DOMAIN}/mobile/home?app=1`
                })
            );
            const vRes = JSON.parse(vRaw);
            window.NMBridge.log("Poll #" + (i + 1) + ": " + (vRes.body || "").trim());
            if (vRes.body && vRes.body.includes("All Done") && vRes.cookie) {
                verifiedCookie = vRes.cookie;
                break;
            }
        }

        if (!verifiedCookie) {
            window.NMBridge.log("Failed to obtain verified cookie.");
            if (window.NMBridge.hideSyncOverlay) window.NMBridge.hideSyncOverlay();
            return;
        }

        // 5. Save to local CookieManager + push to Firebase + reload main WebView
        window.NMBridge.saveAndPush(verifiedCookie, DOMAIN);
        if (window.NMBridge.reloadMainWebView) {
            window.NMBridge.reloadMainWebView();
        }
        window.NMBridge.log("Successfully refreshed and pushed new token to Firebase!");
    } catch (e) {
        if (window.NMBridge.hideSyncOverlay) window.NMBridge.hideSyncOverlay();
        window.NMBridge.log("Sync error: " + e.toString());
    }
})();
