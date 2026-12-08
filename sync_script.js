// Remote OTA Sync Script for NetMirror APK
// Hosted at: https://raw.githubusercontent.com/PawanxumanG/netmirror-cookie-sync/main/sync_script.js
// Executed inside the app's hidden WebView using window.NMBridge

(async function () {
    const DOMAIN = "net89.cc";
    let activeDomain = DOMAIN;
    const UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 /OS.Gatu v3.0";
    const APP_PKG = "app.netmirror.netmirrornew";
    const MAX_AGE_HOURS = 12;

    function setProgress(title, sub, pct) {
        if (window.NMBridge.updateSyncProgress) {
            window.NMBridge.updateSyncProgress(title, sub, pct, activeDomain);
        }
    }

    try {
        // 1. Check existing Firebase token age
        const fbRaw = window.NMBridge.httpGet(
            "https://netmirror-cookie-default-rtdb.firebaseio.com/netmirror_cookie.json",
            JSON.stringify({ "Accept": "application/json" })
        );
        const fbRes = JSON.parse(fbRaw);
        if (fbRes.status === 200 && fbRes.body) {
            const data = JSON.parse(fbRes.body);
            if (data.domain) activeDomain = data.domain;
            const updatedAt = data.updated_at || 0;
            const ageHours = (Date.now() / 1000 - updatedAt) / 3600;
            if (data.cookie && data.cookie.includes("t_hash_t=") && ageHours < MAX_AGE_HOURS) {
                const checkRaw = window.NMBridge.httpGet(
                    `https://${activeDomain}/mobile/home?app=1`,
                    JSON.stringify({
                        "User-Agent": UA,
                        "X-Requested-With": APP_PKG,
                        "Cookie": data.cookie
                    })
                );
                const checkRes = JSON.parse(checkRaw);
                if (checkRes.status === 200 && checkRes.body && checkRes.body.length > 5000 && !checkRes.body.includes("data-addhash")) {
                    window.NMBridge.log("Firebase token is fresh (" + ageHours.toFixed(1) + "h) & valid. Skipping sync.");
                    if (window.NMBridge.hideSyncOverlay) window.NMBridge.hideSyncOverlay();
                    return;
                }
                window.NMBridge.log("Firebase token rejected by server (status " + checkRes.status + "). Forcing refresh...");
            }
        }

        window.NMBridge.log("Token expired or >= " + MAX_AGE_HOURS + "h old. Starting background refresh...");
        if (window.NMBridge.showSyncOverlay) {
            window.NMBridge.showSyncOverlay(40);
        }
        setProgress("Checking Access...", "Connecting to NetMirror servers \u2022 ~38s", 12);

        // 2. Fetch mobile home page to get data-addhash (handle 301/302 domain rotation)
        activeDomain = DOMAIN;
        let homeRaw = window.NMBridge.httpGet(
            `https://${activeDomain}/mobile/home?app=1`,
            JSON.stringify({
                "User-Agent": UA,
                "X-Requested-With": APP_PKG,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
            })
        );
        let homeRes = JSON.parse(homeRaw);
        if ((homeRes.status === 301 || homeRes.status === 302) && homeRes.body) {
            const redirMatch = homeRes.body.match(/https?:\/\/([a-zA-Z0-9.-]+)/);
            if (redirMatch && redirMatch[1] && redirMatch[1] !== activeDomain) {
                activeDomain = redirMatch[1];
                window.NMBridge.log("Redirected to new domain: " + activeDomain);
                homeRaw = window.NMBridge.httpGet(
                    `https://${activeDomain}/mobile/home?app=1`,
                    JSON.stringify({
                        "User-Agent": UA,
                        "X-Requested-With": APP_PKG,
                        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
                    })
                );
                homeRes = JSON.parse(homeRaw);
            }
        }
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
        setProgress("Connecting to Servers...", "Preparing ad-free HD session \u2022 ~35s", 24);

        const vsiteMatch = homeRes.body.match(/var\s+Vsite2\s*=\s*["']([^"']+)["']/);
        const vsite = vsiteMatch ? vsiteMatch[1].trim() : "userver";

        const quryMatch = homeRes.body.match(/var\s+Qury\s*=\s*["']([^"']+)["']/);
        const qury = quryMatch ? quryMatch[1].trim() : "ffr455";

        // 3. Register ad click with userver (with WebView fallback if 403 Cloudflare)
        const userverUrl = `https://${vsite}.${activeDomain}/?${qury}=${encodeURIComponent(addhash)}&a=y&t=${Date.now() / 1000}`;
        const pingRaw = window.NMBridge.httpGet(userverUrl, JSON.stringify({
            "User-Agent": UA,
            "Referer": `https://${activeDomain}/`
        }));
        const pingRes = JSON.parse(pingRaw);
        if (pingRes.status === 403 && window.NMBridge.openInWebView) {
            window.NMBridge.log("Userver returned 403. Opening in real WebView...");
            setProgress("Browser Check Needed", "Finishing quick security check...", 30);
            window.NMBridge.openInWebView(userverUrl);
            window.NMBridge.sleep(4000);
        }

        // 4. Poll verify2.php until "All Done"
        let verifiedCookie = null;
        for (let i = 0; i < 25; i++) {
            const pct = Math.min(90, 32 + Math.round((i / 14) * 58));
            const eta = Math.max(2, Math.round((13 - i) * 2.5));
            setProgress("Unlocking HD Servers...", "Bypassing ads & syncing stream \u2022 ~" + eta + "s", pct);
            window.NMBridge.sleep(2500);
            const vRaw = window.NMBridge.httpPost(
                `https://${activeDomain}/mobile/verify2.php`,
                `verify=${encodeURIComponent(addhash)}`,
                JSON.stringify({
                    "User-Agent": UA,
                    "X-Requested-With": "XMLHttpRequest",
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Referer": `https://${activeDomain}/mobile/home?app=1`
                })
            );
            const vRes = JSON.parse(vRaw);
            window.NMBridge.log("Poll #" + (i + 1) + ": " + (vRes.body || "").trim());
            if (vRes.body && vRes.body.includes("All Done") && vRes.cookie) {
                verifiedCookie = vRes.cookie;
                break;
            }
        }

        if (!verifiedCookie || verifiedCookie.includes("t_hash_t=%3A%3A") || verifiedCookie.includes("t_hash_t=::")) {
            window.NMBridge.log("Failed to obtain valid cookie (empty or rate-limited).");
            if (window.NMBridge.hideSyncOverlay) window.NMBridge.hideSyncOverlay();
            return;
        }

        // Validate candidate cookie before saving to Firebase
        setProgress("Almost Ready...", "Finalizing HD playback...", 95);
        const valRaw = window.NMBridge.httpGet(
            `https://${activeDomain}/mobile/home?app=1`,
            JSON.stringify({ "User-Agent": UA, "X-Requested-With": APP_PKG, "Cookie": verifiedCookie })
        );
        const valRes = JSON.parse(valRaw);
        if (!valRes.body || valRes.body.length <= 5000 || valRes.body.includes("data-addhash")) {
            window.NMBridge.log("Candidate cookie failed live validation. Not pushing to Firebase.");
            if (window.NMBridge.hideSyncOverlay) window.NMBridge.hideSyncOverlay();
            return;
        }

        // 5. Save to local CookieManager + push to Firebase + reload main WebView
        window.NMBridge.saveAndPush(verifiedCookie, activeDomain);
        setProgress("Stream Ready!", "Ad-Free \u2022 Enjoy NetMirror", 100);
        window.NMBridge.sleep(600);
        if (window.NMBridge.reloadMainWebView) {
            window.NMBridge.reloadMainWebView();
        }
        window.NMBridge.log("Successfully refreshed and pushed new token to Firebase!");
    } catch (e) {
        if (window.NMBridge.hideSyncOverlay) window.NMBridge.hideSyncOverlay();
        window.NMBridge.log("Sync error: " + e.toString());
    }
})();
