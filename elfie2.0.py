import asyncio
import json
import os
import xml.etree.ElementTree as ET
from datetime import datetime

import httpx


RSS_URL = "https://www.etsy.com/shop/ElfieDolls/rss"

CHECK_INTERVAL = 5

IMESSAGE_RECIPIENTS = ["+15555550100", "+15555550101"]  # replace with your own iMessage numbers

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(SCRIPT_DIR, "seen_listings.json")

# Etsy can block requests that don't look like they're coming from a browser.
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}

# Conditional GET caching state (ETag / Last-Modified)
_last_etag = None
_last_modified = None


class RateLimited(Exception):
    def __init__(self, wait_seconds):
        self.wait_seconds = wait_seconds
        super().__init__(f"Rate limited, wait {wait_seconds}s")

class BlockedOrChallenged(Exception):
    """Etsy returned 200 but the body isn't valid RSS (CAPTCHA/challenge page)."""
    pass


def timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


async def _send_to_one(recipient, message):

    escaped = message.replace('"', '\\"')

    applescript = f'''
    tell application "Messages"
        set targetService to 1st service whose service type = iMessage
        set targetBuddy to buddy "{recipient}" of targetService
        send "{escaped}" to targetBuddy
    end tell
    '''

    proc = await asyncio.create_subprocess_exec(
        "osascript", "-e", applescript,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
    )
    await proc.wait()


async def send_imessage(message):
    await asyncio.gather(*(_send_to_one(recipient, message) for recipient in IMESSAGE_RECIPIENTS))


def load_seen():

    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return set(json.load(f))

    return set()


def save_seen(items):

    with open(STATE_FILE, "w") as f:
        json.dump(list(items), f)


def normalize_url(url):
    url = url.split("?")[0]
    return url.rstrip("/")


async def get_listings(client):
    global _last_etag, _last_modified

    headers = dict(HEADERS)
    if _last_etag:
        headers["If-None-Match"] = _last_etag
    if _last_modified:
        headers["If-Modified-Since"] = _last_modified

    response = await client.get(RSS_URL, headers=headers, timeout=10)

    if response.status_code == 304:
        return None

    if response.status_code == 429:
        retry_after = response.headers.get("Retry-After")
        wait = float(retry_after) if retry_after else 30
        raise RateLimited(wait)

    response.raise_for_status()

    content_type = response.headers.get("Content-Type", "")
    if "xml" not in content_type.lower():
        raise BlockedOrChallenged(f"Unexpected content-type: {content_type!r}")

    try:
        root = ET.fromstring(response.content)
    except ET.ParseError as e:
        raise BlockedOrChallenged(f"Feed did not parse as XML: {e}")

    listings = {}
    for item in root.iter("item"):
        link_el = item.find("link")
        title_el = item.find("title")
        if link_el is None or not (link_el.text or "").strip():
            continue
        url = normalize_url(link_el.text.strip())
        title = (title_el.text or "").strip() if title_el is not None else ""
        listings[url] = title or "New ElfieDolls Product"

    # NOTE: zero items is a legitimate state for this shop (can sell out
    # completely between drops) - do NOT treat as blocked/challenged.

    _last_etag = response.headers.get("ETag")
    _last_modified = response.headers.get("Last-Modified")

    return listings


async def monitor():

    seen = load_seen()
    backoff = CHECK_INTERVAL

    print(f"[{timestamp()}] Starting Etsy monitor (RSS mode)...")
    asyncio.create_task(send_imessage("✅ ElfieDolls monitor started successfully."))

    async with httpx.AsyncClient(http2=True) as client:

        # Initial scan (never conditional - no cached ETag yet)
        current = await get_listings(client)

        print(f"[{timestamp()}] Initial scan found {len(current)} listings:")
        for url, title in current.items():
            print(f"  - {title} ({url})")

        if not seen:
            seen.update(current.keys())
            save_seen(seen)
            print(f"[{timestamp()}] Saved {len(seen)} existing listings as the baseline (no alerts sent for these).")

        blocked_streak = 0

        while True:

            try:

                current = await get_listings(client)
                backoff = CHECK_INTERVAL  # reset backoff on a successful call
                blocked_streak = 0

                if current is None:
                    # 304 Not Modified - feed unchanged, nothing to do
                    await asyncio.sleep(CHECK_INTERVAL)
                    continue

                print(f"[{timestamp()}] Scan found {len(current)} listings.")

                new_found = False

                for url, title in current.items():

                    if url not in seen:
                        print(f"[{timestamp()}] NEW PRODUCT:", title, url)

                        asyncio.create_task(
                            send_imessage(f"🚨 ElfieDolls New Product\n\n{title}\n\n{url}"))
                        seen.add(url)
                        new_found = True

                if new_found:
                    save_seen(seen)

            except RateLimited as e:
                print(f"[{timestamp()}] 429 rate limited, backing off {e.wait_seconds}s")
                await asyncio.sleep(e.wait_seconds)
                backoff = min(backoff * 2, 60)  # cap backoff growth
                continue

            except BlockedOrChallenged as e:
                blocked_streak += 1
                print(f"[{timestamp()}] Possible block/challenge ({blocked_streak}x): {e}")
                if blocked_streak == 3:
                    asyncio.create_task(send_imessage("⚠️ ElfieDolls Monitor may be blocked by Etsy - check manually."))
                backoff = min(max(backoff * 2, 30), 300)

            except Exception as e:
                print(f"[{timestamp()}] Error:", e)

            await asyncio.sleep(backoff)

asyncio.run(monitor())