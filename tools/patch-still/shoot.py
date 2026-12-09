"""Render the patch still: python3 shoot.py <out.png> [query string]"""
import asyncio, sys
from playwright.async_api import async_playwright
OUT = sys.argv[1]; Q = sys.argv[2] if len(sys.argv) > 2 else ''
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        page = await b.new_page(viewport={'width': 1100, 'height': 700})
        errs = []
        page.on('pageerror', lambda e: errs.append(str(e)[:300])); page.on('console', lambda m: errs.append(m.text[:300]) if m.type == 'error' else None)
        await page.goto('http://localhost:8766/index.html' + ('?' + Q if Q else ''))
        await page.wait_for_function('window.__done', timeout=240000)
        print(await page.evaluate('window.__done'))
        data = await page.evaluate("document.querySelector('canvas').toDataURL('image/png')")
        import base64; open(OUT, 'wb').write(base64.b64decode(data.split(',')[1]))
        print('errors:', errs[:4]); await b.close()
asyncio.run(main())
