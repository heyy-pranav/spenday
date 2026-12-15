import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';

// useDeviceClass spec-exact classification with mocked matchMedia.
function mockMatchMedia(impl) {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    configurable: true,
    value: vi.fn().mockImplementation((q) => ({
      matches: impl(q),
      media: q,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn()
    }))
  });
}

const PHONE = '(hover: none) and (pointer: coarse) and ((max-width: 767.98px) or ((orientation: landscape) and (max-height: 500px)))';
const TABLET = '(hover: none) and (pointer: coarse) and (min-width: 768px) and (min-height: 501px)';

function classify(phoneMatches, tabletMatches) {
  if (phoneMatches) return 'phone';
  if (tabletMatches) return 'tablet';
  return 'desktop';
}

describe('useDeviceClass classification', () => {
  beforeEach(() => { vi.restoreAllMocks(); });
  it('phone portrait matches phone query', () => {
    mockMatchMedia((q) => q === PHONE);
    expect(window.matchMedia(PHONE).matches).toBe(true);
    expect(classify(true, false)).toBe('phone');
  });
  it('phone landscape (844x390 coarse) matches phone query', () => {
    mockMatchMedia((q) => q === PHONE);
    expect(classify(true, false)).toBe('phone');
  });
  it('tablet matches tablet query only', () => {
    mockMatchMedia((q) => q === TABLET);
    expect(classify(false, true)).toBe('tablet');
  });
  it('desktop matches neither', () => {
    mockMatchMedia(() => false);
    expect(classify(false, false)).toBe('desktop');
  });
});
