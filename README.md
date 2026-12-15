# Elfie Etsy Monitor

A small Python script that watches an Etsy shop's RSS feed and sends an iMessage the moment a new listing appears. I built it to catch limited doll drops from a shop that sells out within minutes.

## How it works

The monitor polls the shop's RSS feed every few seconds and compares the listing URLs against a local `seen_listings.json` file. Anything new triggers an iMessage through AppleScript and the Messages app. On the first run it saves the existing listings as a baseline so you are not alerted about items that were already there.

A few details that make it hold up in practice:

- Conditional requests (ETag / Last-Modified) so an unchanged feed costs almost nothing.
- Exponential backoff when Etsy returns a 429, honoring the Retry-After header.
- Detection of CAPTCHA or challenge pages that come back as a 200, with a warning message after three in a row.
- Async sending so alerts to several recipients go out at the same time.

## Files

- `elfie2.0.py`: the current version (async, httpx with HTTP/2, caching, backoff, multiple recipients)
- `elfie.py`: the first version (requests-based)
- `test_message.py`: sends a single test iMessage to confirm Messages automation works
- `dump_html.py`: saves the rendered shop page with Playwright, used while investigating how Etsy serves listings

## Setup

This only runs on macOS, since it sends messages through the Messages app.

1. `pip install -r requirements.txt`
2. Open `elfie2.0.py` and replace the placeholder numbers in `IMESSAGE_RECIPIENTS` with your own iMessage phone numbers or Apple ID emails.
3. Change `RSS_URL` to the shop you want to watch.
4. Run `python test_message.py` once and approve the macOS prompt that lets Terminal control Messages.
5. Run `python elfie2.0.py`.

## Notes

Please be considerate with the polling interval. `CHECK_INTERVAL` is in seconds and the script is meant for personal use on a single shop.
