import { useEffect, useState } from 'react';

// useDeviceClass — centralized device classification.
//
// DEVICE TYPE (desktop / tablet / phone) is determined from device
// characteristics (pointer, hover, touch, platform signals). Viewport width
// is used ONLY as supporting information for genuine touch-only devices.
// Browser zoom is NEVER detected (no devicePixelRatio, no screen/innerWidth
// ratios, no zoom formulas). An actual desktop/laptop therefore remains
// "desktop" at ANY browser zoom level.
function classifyDevice() {
  if (typeof window === 'undefined' || typeof navigator === 'undefined') {
    return 'desktop';
  }

  const ua = navigator.userAgent || '';
  const maxTouchPoints = Number(navigator.maxTouchPoints || 0);

  const safeMatchMedia = (query) => {
    try {
      return window.matchMedia(query).matches;
    } catch {
      return false;
    }
  };

  // Platform / user-agent signals (supporting, never zoom-derived).
  const isPhoneUA = /Mobi|Android.*Mobile|iPhone|iPod|BlackBerry|IEMobile|Opera Mini|Windows Phone/i.test(ua);
  const isTabletUA =
    /iPad|Tablet|PlayBook|Silk|Kindle|KFAPWI|KFTHWI|SM-T|SM-P|GT-P|Nexus 7|Nexus 9|Nexus 10|Pixel Tablet/i.test(ua);
  const isAndroid = /Android/i.test(ua);
  // iPadOS 13+ reports as Macintosh with touch support.
  const isIPadOSDesktopMode = /Macintosh/i.test(ua) && maxTouchPoints > 1;

  if (isPhoneUA) return 'phone';
  if (isTabletUA || isIPadOSDesktopMode) return 'tablet';
  // Android without a "Mobile" token is a tablet-class device.
  if (isAndroid && !/Mobile/i.test(ua)) return 'tablet';

  // Pointer / hover / touch capability signals.
  const hasFinePointer = safeMatchMedia('(pointer: fine)');
  const hasCoarsePointer = safeMatchMedia('(pointer: coarse)');
  const canHover = safeMatchMedia('(hover: hover)');
  const cannotHover = safeMatchMedia('(hover: none)');
  const hasTouch = maxTouchPoints > 0 || 'ontouchstart' in window;

  // ACTUAL DESKTOP/LAPTOP + ANY BROWSER ZOOM = DESKTOP UI.
  // A mouse/trackpad capability survives zoom, while CSS viewport width does not.
  if (hasFinePointer || canHover) return 'desktop';

  // Genuine touch-only devices: viewport width is supporting info only
  // (orientation changes layout space, never the device class family beyond
  // the phone/tablet split already established by touch characteristics).
  if (hasCoarsePointer || cannotHover || hasTouch) {
    const viewportWidth = window.innerWidth || 0;
    if (viewportWidth > 0 && viewportWidth <= 767) return 'phone';
    return 'tablet';
  }

  // Ambiguous environment (no pointer info): stay desktop-safe so zoom can
  // never flip a laptop into phone/tablet UI.
  return 'desktop';
}

export default function useDeviceClass() {
  const [device, setDevice] = useState(() => classifyDevice());

  useEffect(() => {
    const update = () => {
      setDevice((prev) => {
        const next = classifyDevice();
        return prev === next ? prev : next;
      });
    };

    update();

    let coarseMql = null;
    let fineMql = null;
    let hoverMql = null;
    try {
      coarseMql = window.matchMedia('(pointer: coarse)');
      fineMql = window.matchMedia('(pointer: fine)');
      hoverMql = window.matchMedia('(hover: hover)');
    } catch {
      coarseMql = null;
      fineMql = null;
      hoverMql = null;
    }

    const onChange = () => update();
    if (coarseMql?.addEventListener) coarseMql.addEventListener('change', onChange);
    if (fineMql?.addEventListener) fineMql.addEventListener('change', onChange);
    if (hoverMql?.addEventListener) hoverMql.addEventListener('change', onChange);
    window.addEventListener('resize', onChange);
    window.addEventListener('orientationchange', onChange);

    return () => {
      if (coarseMql?.removeEventListener) coarseMql.removeEventListener('change', onChange);
      if (fineMql?.removeEventListener) fineMql.removeEventListener('change', onChange);
      if (hoverMql?.removeEventListener) hoverMql.removeEventListener('change', onChange);
      window.removeEventListener('resize', onChange);
      window.removeEventListener('orientationchange', onChange);
    };
  }, []);

  // Expose the single primary device class for CSS gating via data-device.
  useEffect(() => {
    try {
      document.documentElement.dataset.device = device;
      document.body.dataset.device = device;
    } catch {
      /* ignore */
    }
  }, [device]);

  return device;
}
