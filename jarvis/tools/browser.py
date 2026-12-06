"""Browser-Steuerung über Playwright (eigenes, sichtbares Chromium-Fenster mit gespeichertem Profil)."""
from __future__ import annotations
import asyncio
import base64
import json
import re
from urllib.parse import quote_plus

from playwright.async_api import async_playwright, Page, BrowserContext

from .. import config

_TAG_JS = r"""
() => {
  document.querySelectorAll('[data-jarvis-id]').forEach(e => e.removeAttribute('data-jarvis-id'));
  const sel = 'a[href], button, input, textarea, select, [role=button], [role=link], [role=tab], [role=option], [role=menuitem], [role=checkbox], [contenteditable=true]';
  const out = [];
  let i = 0;
  for (const el of document.querySelectorAll(sel)) {
    const r = el.getBoundingClientRect();
    const st = getComputedStyle(el);
    if (r.width < 2 || r.height < 2 || st.visibility === 'hidden' || st.display === 'none') continue;
    if (r.bottom < 0 || r.top > innerHeight * 3) continue;
    i++;
    el.setAttribute('data-jarvis-id', String(i));
    let label = (el.getAttribute('aria-label') || el.innerText || el.value || el.placeholder || el.title || el.name || '').trim().replace(/\s+/g, ' ');
    if (label.length > 80) label = label.slice(0, 80) + '…';
    let kind = el.tagName.toLowerCase();
    if (kind === 'input') kind += ':' + (el.type || 'text');
    const href = el.getAttribute('href');
    out.push(`[${i}] ${kind} "${label}"` + (href && !href.startsWith('javascript') ? ` -> ${href.slice(0, 100)}` : ''));
    if (i >= 150) break;
  }
  return out;
}
"""


class Browser:
    def __init__(self):
        self._pw = None
        self.ctx: BrowserContext | None = None
        self._lock = asyncio.Lock()

    async def page(self) -> Page:
        async with self._lock:
            if self.ctx is None:
                self._pw = await async_playwright().start()
                self.ctx = await self._pw.chromium.launch_persistent_context(
                    user_data_dir=str(config.DATA_DIR / "browser-profile"),
                    headless=False,
                    viewport={"width": 1280, "height": 860},
                    locale="de-AT",
                    args=["--disable-blink-features=AutomationControlled"],
                )
                self.ctx.on("close", lambda _: self._reset())
            pages = [p for p in self.ctx.pages if not p.is_closed()]
            return pages[-1] if pages else await self.ctx.new_page()

    def _reset(self):
        self.ctx = None

    async def close(self):
        try:
            if self.ctx:
                await self.ctx.close()
            if self._pw:
                await self._pw.stop()
        except Exception:
            pass

    # ---------- Werkzeuge ----------
    async def open(self, url: str) -> str:
        if not re.match(r"^[a-z]+://", url) and not url.startswith("file:"):
            url = "https://" + url
        p = await self.page()
        await p.goto(url, wait_until="domcontentloaded", timeout=45000)
        await self._settle(p)
        await self._dismiss_consent(p)
        return await self.read()

    async def read(self, max_chars: int = 6000) -> str:
        p = await self.page()
        try:
            text = await p.evaluate("() => document.body ? document.body.innerText : ''")
        except Exception:
            text = ""
        text = re.sub(r"\n{3,}", "\n\n", text or "").strip()
        if len(text) > max_chars:
            text = text[:max_chars] + "\n…(gekürzt)"
        try:
            elements = await p.evaluate(_TAG_JS)
        except Exception:
            elements = []
        return (
            f"URL: {p.url}\nTitel: {await p.title()}\n\n--- Text ---\n{text}\n\n"
            f"--- Klickbare Elemente (ID für browser_click/browser_type) ---\n" + "\n".join(elements)
        )

    async def click(self, element_id: int) -> str:
        p = await self.page()
        loc = p.locator(f'[data-jarvis-id="{element_id}"]').first
        if await loc.count() == 0:
            return "Element nicht gefunden – zuerst browser_read aufrufen, IDs ändern sich nach Seitenwechsel."
        await loc.scroll_into_view_if_needed(timeout=5000)
        await loc.click(timeout=10000)
        await self._settle(p)
        return await self.read()

    async def type(self, element_id: int, text: str, submit: bool = False) -> str:
        p = await self.page()
        loc = p.locator(f'[data-jarvis-id="{element_id}"]').first
        if await loc.count() == 0:
            return "Element nicht gefunden – zuerst browser_read aufrufen."
        await loc.fill(text, timeout=10000)
        if submit:
            await loc.press("Enter")
            await self._settle(p)
        return await self.read()

    async def press(self, key: str) -> str:
        p = await self.page()
        await p.keyboard.press(key)
        await self._settle(p)
        return await self.read()

    async def scroll(self, direction: str = "down") -> str:
        p = await self.page()
        await p.mouse.wheel(0, 800 if direction == "down" else -800)
        await asyncio.sleep(0.8)
        return await self.read()

    async def back(self) -> str:
        p = await self.page()
        await p.go_back(wait_until="domcontentloaded")
        await self._settle(p)
        return await self.read()

    async def screenshot(self) -> str:
        p = await self.page()
        png = await p.screenshot(type="png")
        return base64.b64encode(png).decode()

    # ---------- Google Maps: Läden finden ----------
    async def maps_find_places(self, query: str, max_results: int = 15, only_without_website: bool = False) -> str:
        p = await self.page()
        await p.goto(f"https://www.google.com/maps/search/{quote_plus(query)}?hl=de", wait_until="domcontentloaded", timeout=45000)
        await self._dismiss_consent(p)
        await asyncio.sleep(2.5)

        feed = p.locator('div[role="feed"]')
        links: dict[str, str] = {}
        if await feed.count():
            for _ in range(12):
                for a in await p.locator("a.hfpxzc").all():
                    name = await a.get_attribute("aria-label")
                    href = await a.get_attribute("href")
                    if name and href and name not in links:
                        links[name] = href
                if len(links) >= max_results * (3 if only_without_website else 1):
                    break
                await feed.first.evaluate("el => el.scrollBy(0, 2500)")
                await asyncio.sleep(1.4)
        else:
            links[await p.title()] = p.url  # direkter Treffer

        results = []
        for name, href in list(links.items()):
            if len(results) >= max_results:
                break
            try:
                await p.goto(href, wait_until="domcontentloaded", timeout=30000)
                await p.locator("h1").first.wait_for(timeout=10000)
                await asyncio.sleep(1.0)
                info = await p.evaluate(r"""
                  () => {
                    const q = s => document.querySelector(s);
                    const web = q('a[data-item-id="authority"]');
                    const phone = q('button[data-item-id^="phone:tel:"]');
                    const addr = q('button[data-item-id="address"]');
                    const rat = q('div.F7nice');
                    const cat = q('button.DkEaL');
                    return {
                      name: (q('h1')||{}).innerText || '',
                      website: web ? web.href : null,
                      phone: phone ? phone.getAttribute('data-item-id').replace('phone:tel:','') : null,
                      address: addr ? (addr.getAttribute('aria-label')||'').replace(/^Adresse:\s*/,'') : null,
                      rating: rat ? rat.innerText.replace(/\s+/g,' ').trim() : null,
                      category: cat ? cat.innerText : null,
                    };
                  }""")
                info["maps_url"] = p.url
                if only_without_website and info.get("website"):
                    continue
                results.append(info)
            except Exception as e:
                results.append({"name": name, "fehler": str(e)[:120]})
        return json.dumps({"suche": query, "anzahl": len(results), "orte": results}, ensure_ascii=False, indent=1)

    # ---------- Helfer ----------
    async def _settle(self, p: Page):
        try:
            await p.wait_for_load_state("domcontentloaded", timeout=8000)
            await p.wait_for_load_state("networkidle", timeout=4000)
        except Exception:
            pass

    async def _dismiss_consent(self, p: Page):
        """Cookie-Banner: immer die datensparsamste Option (ablehnen)."""
        for label in ("Alle ablehnen", "Reject all", "Ablehnen", "Nur notwendige", "Nur erforderliche"):
            try:
                btn = p.get_by_role("button", name=label, exact=False).first
                if await btn.count() and await btn.is_visible():
                    await btn.click(timeout=3000)
                    await self._settle(p)
                    return
            except Exception:
                continue


browser = Browser()
