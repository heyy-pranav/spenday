import { chromium } from '@playwright/test';

const PREVIEW = 'http://127.0.0.1:4173';
const { spawn } = await import('node:child_process');
const preview = spawn('npm', ['run', 'preview', '--', '--port', '4173', '--host', '127.0.0.1'], {
  cwd: process.cwd(), shell: true, stdio: 'ignore'
});
await new Promise((r) => setTimeout(r, 5000));
const browser = await chromium.launch({ channel: 'chrome', args: ['--no-sandbox'] });
const checks = [];
for (const vp of [
  { w: 390, h: 844, name: 'phone-390x844' },
  { w: 844, h: 390, name: 'landscape-844x390' },
  { w: 1440, h: 900, name: 'desktop' }
]) {
  const ctx = await browser.newContext({
    viewport: { width: vp.w, height: vp.h },
    hasTouch: vp.name !== 'desktop',
    isMobile: vp.name !== 'desktop'
  });
  const page = await ctx.newPage();
  await page.goto(`${PREVIEW}/`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(800);
  const data = await page.evaluate(() => ({
    device: document.documentElement.dataset.device,
    headerInView: (() => { const el = document.querySelector('.topbar'); if (!el) return null; const r = el.getBoundingClientRect(); return r.top >= -2 && r.top < window.innerHeight; })(),
    noHOverflow: document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1,
    tapTransparent: (() => { try { return getComputedStyle(document.body).webkitTapHighlightColor; } catch { return 'n/a'; } })(),
    navMaxWidth: (() => { const n = document.querySelector('.mobile-nav-bottom-center'); return n ? getComputedStyle(n).maxWidth : 'no-nav'; })()
  }));
  // Profile -> login
  await page.goto(`${PREVIEW}/`);
  let loginUrl = 'n/a';
  const btn = page.locator('#mobileProfileBtn');
  if (await btn.count()) { await btn.click({ force: true }); await page.waitForTimeout(800); loginUrl = page.url(); }
  const backdrop = await page.locator('#menuBackdrop').count();
  checks.push({ viewport: vp.name, ...data, loginUrl, backdrop });
  await ctx.close();
}
await browser.close();
preview.kill();
console.log(JSON.stringify(checks, null, 2));
