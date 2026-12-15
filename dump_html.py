import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        page = await browser.new_page()

        await page.goto(
            "https://www.etsy.com/shop/ElfieDolls",
            wait_until="networkidle"
        )

        await page.wait_for_timeout(5000)

        html = await page.content()

        with open("etsy.html", "w", encoding="utf-8") as f:
            f.write(html)

        print("Saved etsy.html")

        await browser.close()

asyncio.run(main())