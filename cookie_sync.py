#!/usr/bin/env python3
"""
NetMirror Cloud Cookie Sync (GitHub Actions Edition - Mobile Only)
Runs on Ubuntu cloud runners via xvfb + Playwright to keep Firebase Realtime Database
loaded with active, verified bypass cookies for the NetMirror Android Mobile APK.
Includes automatic Playwright fallback when urllib hits HTTP 403 (Cloudflare).
"""

import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

# Unbuffered output for real-time GitHub Actions logging
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)

IST = timezone(timedelta(hours=5, minutes=30))
FIREBASE_URL = "https://shinzoverseapk-default-rtdb.firebaseio.com/netmirror_cookie.json"
UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 /OS.Gatu v3.0"
APP_PKG = "app.netmirror.netmirrornew"


def get_ist_now():
    return datetime.now(IST).strftime("%Y-%m-%d %I:%M:%S %p IST")


def get_ssl_context():
    return ssl._create_unverified_context()


def apply_playwright_stealth(page):
    """Apply stealth patches across both playwright-stealth v1 and v2 APIs."""
    try:
        from playwright_stealth import Stealth
        Stealth().apply_stealth_sync(page)
        return
    except Exception:
        pass
    try:
        from playwright_stealth import stealth_sync
        stealth_sync(page)
    except Exception:
        pass


def fetch_html_with_playwright(url, cookie_str=None):
    """Load a page using Playwright + Chromium inside xvfb when urllib gets 403."""
    print(f"[*] Fetching {url} via Playwright browser fallback...")
    try:
        from playwright.sync_api import sync_playwright

        is_linux = sys.platform.startswith("linux")
        has_display = bool(os.environ.get("DISPLAY"))
        use_headless = not (is_linux and has_display)

        with sync_playwright() as p:
            launch_args = [
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
            ]
            browser = p.chromium.launch(headless=use_headless, args=launch_args)
            try:
                context = browser.new_context(
                    user_agent=UA,
                    extra_http_headers={"X-Requested-With": APP_PKG},
                    viewport={"width": 1280, "height": 720},
                )
                if cookie_str and "t_hash_t=" in cookie_str:
                    val = cookie_str.split("t_hash_t=")[1].split(";")[0].strip()
                    context.add_cookies([{
                        "name": "t_hash_t",
                        "value": val,
                        "domain": "net52.cc",
                        "path": "/",
                    }])

                page = context.new_page()
                apply_playwright_stealth(page)
                page.goto(url, wait_until="domcontentloaded", timeout=25000)

                for sec in range(15):
                    time.sleep(1)
                    try:
                        title = (page.title() or "").strip()
                        if sec >= 2 and "Just a moment" not in title and "Attention Required" not in title:
                            break
                    except Exception:
                        pass

                return page.content()
            finally:
                browser.close()
    except Exception as e:
        print(f"[-] Playwright HTML fetch error: {e}")
        return None


def test_cookie_validity(cookie_str):
    """Verify that the cookie actually bypasses the ad/abuse wall on net52.cc."""
    url = "https://net52.cc/mobile/home?app=1"
    ctx = get_ssl_context()
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "X-Requested-With": APP_PKG,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Cookie": cookie_str,
        },
    )
    html = None
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        if e.code == 403:
            print("[!] Cookie validation hit HTTP 403. Retrying via Playwright...")
            html = fetch_html_with_playwright(url, cookie_str=cookie_str)
        else:
            print(f"[!] Cookie validation error: {e}")
            return False
    except Exception as e:
        print(f"[!] Cookie validation error: {e}")
        return False

    if html and "data-addhash" not in html and len(html) > 5000:
        print(f"[✓] Cookie validation passed! Verified clean response ({len(html)} bytes).")
        return True

    size = len(html) if html else 0
    print(f"[✗] Cookie validation failed: ad wall still present or response too short ({size} bytes).")
    return False


def register_click_via_browser(userver_url):
    """Register the ad click using Playwright + Chromium inside xvfb on Linux CI."""
    print("[*] Attempting Playwright browser ad-click registration to pass Cloudflare...")
    try:
        from playwright.sync_api import sync_playwright

        is_linux = sys.platform.startswith("linux")
        has_display = bool(os.environ.get("DISPLAY"))
        use_headless = not (is_linux and has_display)

        print(f"[*] Launching Chromium (headless={use_headless}, display={has_display})...")
        with sync_playwright() as p:
            launch_args = [
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
            ]
            browser = p.chromium.launch(headless=use_headless, args=launch_args)
            try:
                context = browser.new_context(
                    user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                    viewport={"width": 1280, "height": 720},
                )
                page = context.new_page()
                apply_playwright_stealth(page)

                print(f"[*] Navigating to {userver_url}...")
                try:
                    page.goto(userver_url, wait_until="domcontentloaded", timeout=20000)
                except Exception as nav_err:
                    print(f"[-] Navigation note: {nav_err}")

                for sec in range(20):
                    time.sleep(1)
                    try:
                        title = (page.title() or "").strip()
                        if sec >= 3 and "Just a moment" not in title and "Attention Required" not in title:
                            print(f"[✓] Browser click step cleared in {sec + 1}s (Title: '{title}')")
                            time.sleep(3)
                            break
                    except Exception:
                        pass
            finally:
                browser.close()

        print("[+] Playwright click registration step completed.")
        return True
    except Exception as e:
        print(f"[-] Playwright browser error: {e}")
        return False


def sync_cookie_attempt():
    ctx = get_ssl_context()
    home_url = "https://net52.cc/mobile/home?app=1"
    print("[1/4] Fetching NetMirror mobile home page to initiate verification session...")

    req = urllib.request.Request(
        home_url,
        headers={
            "User-Agent": UA,
            "X-Requested-With": APP_PKG,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )

    html = None
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        if e.code == 403:
            print("[-] Home page returned HTTP 403. Switching to Playwright browser fetch...")
            html = fetch_html_with_playwright(home_url)
        else:
            print(f"[-] Failed to load home page: {e}")
            return None
    except Exception as e:
        print(f"[-] Failed to load home page: {e}")
        return None

    if not html:
        print("[-] Empty response from home page.")
        return None

    m = re.search(r'data-addhash=[\"\']([^\"\']+)[\"\']', html)
    if not m:
        print("[!] No data-addhash found in page. Site structure may have changed or blocked the IP.")
        return None

    addhash = m.group(1)
    print(f"[+] Got ad verification hash: {addhash}")

    # Dynamically extract Vsite2 and Qury from page script
    vsite_m = re.search(r'var\s+Vsite2\s*=\s*[\"\']([^\"\']+)[\"\']', html)
    vsite = vsite_m.group(1).strip() if vsite_m else "userver"

    qury_m = re.search(r'var\s+Qury\s*=\s*[\"\']([^\"\']+)[\"\']', html)
    if qury_m:
        qury = qury_m.group(1).strip()
    else:
        open_match = re.search(r'[\'"][?]([a-zA-Z0-9_-]+)=', html)
        qury = open_match.group(1).strip() if open_match else "ffr455"

    print(f"[+] Extracted endpoint config: Vsite='{vsite}', Qury='{qury}'")

    # Step 2: Register click with userver
    print("[2/4] Registering ad click with userver...")
    userver_url = f"https://{vsite}.net52.cc/?{qury}={urllib.parse.quote(addhash)}&a=y&t={time.time()}"

    req2 = urllib.request.Request(
        userver_url,
        headers={
            "User-Agent": UA,
            "Referer": "https://net52.cc/",
        },
    )
    try:
        with urllib.request.urlopen(req2, timeout=10, context=ctx) as resp2:
            print(f"[+] Fast Userver response status: {resp2.status}")
    except Exception as e:
        print(f"[-] Direct Userver ping returned ({e}). Switching to browser-based bypass...")
        register_click_via_browser(userver_url)

    # Step 3: Poll verify2.php until "All Done" (server timer ~35s)
    print("[3/4] Polling verify2.php until verified...")
    start_time = time.time()
    verified_cookie = None

    for i in range(25):
        time.sleep(2)
        post_data = urllib.parse.urlencode({"verify": addhash}).encode("utf-8")
        req3 = urllib.request.Request(
            "https://net52.cc/mobile/verify2.php",
            data=post_data,
            headers={
                "User-Agent": UA,
                "X-Requested-With": "XMLHttpRequest",
                "Content-Type": "application/x-www-form-urlencoded",
                "Referer": "https://net52.cc/mobile/home?app=1",
            },
        )
        try:
            with urllib.request.urlopen(req3, timeout=15, context=ctx) as resp3:
                body = resp3.read().decode("utf-8", errors="ignore")
                elapsed = time.time() - start_time
                print(f"    Poll #{i + 1} ({elapsed:.1f}s): {body}")
                if "All Done" in body:
                    cookies = (
                        resp3.headers.get_all("Set-Cookie")
                        if hasattr(resp3.headers, "get_all")
                        else [resp3.headers.get("Set-Cookie")]
                    )
                    for c in cookies:
                        if c and "t_hash_t" in c:
                            verified_cookie = c.split(";")[0].strip()
                            break
                    if not verified_cookie and resp3.headers.get("Set-Cookie"):
                        verified_cookie = resp3.headers.get("Set-Cookie").split(";")[0].strip()
                    break
        except Exception as e:
            print(f"    Poll #{i + 1} error: {e}")

    if not verified_cookie:
        print("[-] Failed to obtain verified cookie from verify2.php")
        return None

    print(f"[+] Obtained verified cookie candidate: {verified_cookie}")

    if not test_cookie_validity(verified_cookie):
        print("[-] Candidate cookie failed validity check.")
        return None

    # Step 4: Push to Firebase (Mobile endpoint only)
    now_unix = int(time.time())
    readable_ist = get_ist_now()

    print(f"[4/4] Pushing active mobile cookie to Firebase: {FIREBASE_URL}...")
    payload = {
        "cookie": verified_cookie,
        "domain": "net52.cc",
        "updated_at": now_unix,
        "updated_at_readable": readable_ist,
    }

    fb_req = urllib.request.Request(
        FIREBASE_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    fb_req.get_method = lambda: "PUT"

    try:
        with urllib.request.urlopen(fb_req, timeout=15, context=ctx) as fb_resp:
            print(f"[+] Firebase Mobile Cookie updated successfully (HTTP {fb_resp.status}) at {readable_ist}!")
    except Exception as e:
        print(f"[-] Firebase Mobile update error: {e}")
        return None

    return verified_cookie


def fetch_existing_firebase_data():
    ctx = get_ssl_context()
    req = urllib.request.Request(FIREBASE_URL, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
        return json.loads(resp.read().decode("utf-8")) or {}


def check_existing_firebase_cookie(max_age_hours=2.0):
    """Skip re-sync only if Firebase already has a valid token updated less than 2 hours ago."""
    try:
        data = fetch_existing_firebase_data()
        cookie = data.get("cookie", "")
        updated_at = float(data.get("updated_at") or 0)
        age_hours = (time.time() - updated_at) / 3600.0

        if cookie and "t_hash_t=" in cookie and test_cookie_validity(cookie):
            if age_hours < max_age_hours:
                print(f"[✓] Active Firebase token confirmed: {cookie[:35]}... (age: {age_hours:.1f}h).")
                print(f"[✓] Token is fresh (less than {max_age_hours}h) and operational. Skipping sync.")
                return True
    except Exception as e:
        print(f"[-] Could not pre-check Firebase cookie: {e}")
    return False


def main():
    force_sync = "--force" in sys.argv
    print(f"=== NetMirror Cloud Mobile Cookie Sync Starting @ {get_ist_now()} ===")

    if force_sync:
        print("[*] Force flag detected. Bypassing 2-hour freshness check...")
    elif check_existing_firebase_cookie(max_age_hours=2.0):
        print("\n[SUCCESS] Cloud Firebase is healthy and up-to-date with active mobile bypass token.")
        sys.exit(0)

    max_retries = 3
    for attempt in range(1, max_retries + 1):
        print(f"\n--- Sync Attempt {attempt}/{max_retries} ---")
        cookie = sync_cookie_attempt()
        if cookie:
            print(f"\n[SUCCESS] Active mobile bypass cookie stored in Firebase: {cookie}")
            sys.exit(0)
        print(f"[!] Attempt {attempt} failed, waiting 5 seconds before retry...")
        time.sleep(5)

    # Post-check fallback: only pass CI if the existing Firebase cookie still passes live validation
    print("\n[*] Checking if existing Firebase cookie is still valid as an active fallback...")
    try:
        data = fetch_existing_firebase_data()
        fallback_cookie = data.get("cookie", "")
        if fallback_cookie and "t_hash_t=" in fallback_cookie and test_cookie_validity(fallback_cookie):
            print(f"\n[✓] FALLBACK ACTIVE: Existing token ({fallback_cookie[:35]}...) is still valid in Firebase.")
            sys.exit(0)
    except Exception as e:
        print(f"[-] Fallback check error: {e}")

    print("\n[ERROR] All sync attempts failed and no valid fallback cookie exists.")
    sys.exit(1)


if __name__ == "__main__":
    main()
    
