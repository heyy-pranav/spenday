import { defineConfig, devices } from '@playwright/test';

// Repo-root Playwright: phone/tablet/desktop matrix with touch where applicable.
// Run against `vite preview` (frontend/dist) so we verify the deployed build.
export default defineConfig({
  testDir: './e2e',
  timeout: 60000,
  use: {
    baseURL: process.env.BASE_URL || 'http://127.0.0.1:4173',
    screenshot: 'only-on-failure'
  },
  projects: [
    { name: 'phone-390x844', use: { ...devices['iPhone 12'], viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true } },
    { name: 'phone-412x915', use: { viewport: { width: 412, height: 915 }, hasTouch: true, isMobile: true } },
    { name: 'phone-360x800', use: { viewport: { width: 360, height: 800 }, hasTouch: true, isMobile: true } },
    { name: 'landscape-844x390', use: { viewport: { width: 844, height: 390 }, hasTouch: true, isMobile: true } },
    { name: 'landscape-915x412', use: { viewport: { width: 915, height: 412 }, hasTouch: true, isMobile: true } },
    { name: 'ipad-768x1024', use: { viewport: { width: 768, height: 1024 }, hasTouch: true, isMobile: true } },
    { name: 'ipad-1024x768', use: { viewport: { width: 1024, height: 768 }, hasTouch: true, isMobile: true } },
    { name: 'desktop-1440x900', use: { viewport: { width: 1440, height: 900 }, hasTouch: false, isMobile: false } }
  ]
});
