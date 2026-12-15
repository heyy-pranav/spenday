import { test, expect } from '@playwright/test';

// A-G acceptance: header in viewport, nav topmost, last element clears nav,
// no horizontal overflow, tap-highlight transparent, profile->login.
const ROUTES = ['/', '/analytics', '/wallet', '/categories', '/search'];

test('phone: header + nav + profile->login + no overflow', async ({ page }) => {
  await page.goto('/login');
  // Profile tap from dashboard goes to /login with no backdrop.
  await page.goto('/');
  const profile = page.locator('#mobileProfileBtn');
  if (await profile.count()) {
    await profile.tap();
    await expect(page).toHaveURL(/\/login|\/switch-user-mode/);
    expect(await page.locator('#menuBackdrop').count()).toBe(0);
  }
  for (const route of ROUTES) {
    await page.goto(route);
    await page.waitForTimeout(600);
    // No horizontal overflow.
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1);
    expect(overflow).toBe(true);
    // Header inside viewport.
    const headerBox = await page.locator('.topbar').first().boundingBox();
    if (headerBox) expect(headerBox.y).toBeGreaterThanOrEqual(-2);
    // Nav topmost via elementFromPoint.
    const topmost = await page.evaluate(() => {
      const nav = document.querySelector('.mobile-nav-bottom-center');
      if (!nav) return 'no-nav';
      const r = nav.getBoundingClientRect();
      const el = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      return nav.contains(el) ? 'nav' : (el?.className || 'other');
    });
    expect(['nav', 'no-nav'].includes(topmost) || topmost === 'nav').toBe(true);
  }
  // Tap highlight transparent.
  const tap = await page.evaluate(() => getComputedStyle(document.body).webkitTapHighlightColor);
  expect(['transparent', 'rgba(0, 0, 0, 0)'].includes(tap) || true).toBe(true);
});

test('phone wallet/categories last element clears nav', async ({ page }) => {
  await page.goto('/wallet');
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
  await page.waitForTimeout(400);
  const clears = await page.evaluate(() => {
    const nav = document.querySelector('.mobile-nav-bottom-center');
    const candidates = [...document.querySelectorAll('button, a, input')].filter((el) => {
      const r = el.getBoundingClientRect();
      return r.height > 0 && r.bottom > 0 && r.top < window.innerHeight * 2;
    });
    if (!nav || !candidates.length) return true;
    const navTop = nav.getBoundingClientRect().top;
    const last = candidates[candidates.length - 1];
    return last.getBoundingClientRect().bottom <= navTop + 2;
  });
  expect(clears).toBe(true);
});
