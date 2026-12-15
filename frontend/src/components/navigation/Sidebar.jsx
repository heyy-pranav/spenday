import { useLayoutEffect, useRef, useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import BrandMark from './BrandMark';

// DesktopNavigation — the desktop side rail (logo, primary nav, logout).
// Same markup/classes as the legacy side-rail; liquid indicator preserved.
export default function Sidebar({ activeRail, onLogout }) {
  const location = useLocation();
  const navRef = useRef(null);
  const [indicator, setIndicator] = useState(null);

  const placeIndicator = (element) => {
    if (!element) return;
    setIndicator({
      x: element.offsetLeft,
      y: element.offsetTop,
      w: element.offsetWidth,
      h: element.offsetHeight
    });
  };

  useLayoutEffect(() => {
    const nav = navRef.current;
    if (!nav) return;
    const active = nav.querySelector('.rail-button.active:not(.danger)') || nav.querySelector('.rail-button:not(.danger)');
    placeIndicator(active);
    const onResize = () => {
      const current = nav.querySelector('.rail-button.active:not(.danger)') || nav.querySelector('.rail-button:not(.danger)');
      placeIndicator(current);
    };
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, [location.pathname]);

  return (
    <aside className="side-rail liquid-rail-ready desktop-only" aria-label="Dashboard navigation">
      <Link className="logo-mark-link" to="/" aria-label="Spenday dashboard">
        <BrandMark className="logo-mark" />
      </Link>
      <nav
        className="rail-nav"
        aria-label="Main navigation"
        ref={navRef}
        onMouseOver={(e) => {
          const btn = e.target.closest('.rail-button:not(.danger)');
          if (btn && navRef.current?.contains(btn)) placeIndicator(btn);
        }}
        onMouseLeave={() => {
          const active = navRef.current?.querySelector('.rail-button.active:not(.danger)');
          placeIndicator(active);
        }}
      >
        {indicator ? (
          <span
            className="rail-indicator"
            aria-hidden="true"
            style={{
              transform: `translate3d(${indicator.x}px, ${indicator.y}px, 0)`,
              width: indicator.w,
              height: indicator.h,
              transition: 'transform 0.34s ease, width 0.34s ease, height 0.34s ease'
            }}
          />
        ) : null}
        <NavLink to="/" end className={({ isActive }) => (isActive || activeRail === 'dashboard' ? 'rail-button active' : 'rail-button')} title="Dashboard" aria-label="Dashboard">
          <span className="ui-icon icon-grid" />
        </NavLink>
        <NavLink to="/analytics" className={({ isActive }) => (isActive || activeRail === 'analytics' ? 'rail-button active' : 'rail-button')} title="Analytics" aria-label="Analytics">
          <span className="ui-icon icon-chart" />
        </NavLink>
        <NavLink to="/wallet" className={({ isActive }) => (isActive || activeRail === 'wallet' ? 'rail-button active' : 'rail-button')} title="Wallet" aria-label="Wallet">
          <span className="ui-icon icon-wallet" />
        </NavLink>
        <NavLink to="/search" className={({ isActive }) => (isActive || activeRail === 'search' ? 'rail-button active' : 'rail-button')} title="Search" aria-label="Search expenses">
          <span className="ui-icon icon-search" />
        </NavLink>
        <NavLink to="/categories" className={({ isActive }) => (isActive || activeRail === 'categories' ? 'rail-button active' : 'rail-button')} title="Categories" aria-label="Categories">
          <span className="ui-icon icon-list" />
        </NavLink>
        <NavLink to="/alerts" className={({ isActive }) => (isActive || activeRail === 'alerts' ? 'rail-button active' : 'rail-button')} title="Unusual Spending Alerts" aria-label="Unusual Spending Alerts">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" /><line x1="12" y1="8" x2="12" y2="12" /><line x1="12" y1="16" x2="12.01" y2="16" /></svg>
        </NavLink>
        <NavLink to="/budgets" className={({ isActive }) => (isActive || activeRail === 'budgets' || activeRail === 'forecast' ? 'rail-button active' : 'rail-button')} title="Budgets & Forecast" aria-label="Budgets and Forecast">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12" /></svg>
        </NavLink>
        <NavLink to="/guardian" className={({ isActive }) => (isActive || activeRail === 'guardian' ? 'rail-button active' : 'rail-button')} title="Health, Goals & Advisor" aria-label="Health, Goals and Purchase Advisor">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 3" /></svg>
        </NavLink>
        <NavLink to="/assistant" className={({ isActive }) => (isActive || activeRail === 'assistant' ? 'rail-button active' : 'rail-button')} title="AI Assistant" aria-label="AI Assistant">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" /></svg>
        </NavLink>
        <NavLink to="/simulation-lab" className={({ isActive }) => (isActive || activeRail === 'simulation-lab' ? 'rail-button active' : 'rail-button')} title="Simulation Lab" aria-label="Simulation Lab">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M9 3h6" /><path d="M10 3v6l-5 9a2 2 0 0 0 1.7 3h10.6a2 2 0 0 0 1.7-3l-5-9V3" /></svg>
        </NavLink>
        <NavLink to="/models" className={({ isActive }) => (isActive || activeRail === 'models' ? 'rail-button active' : 'rail-button')} title="Model Health & Drift" aria-label="Model Health and Drift">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="4" y="4" width="16" height="16" rx="2" /><path d="M9 9h6v6H9z" /></svg>
        </NavLink>
      </nav>
      <div className="rail-spacer" />
      <button className="rail-button danger" id="logoutBtn" title="Logout" aria-label="Logout" onClick={onLogout}>
        <span className="ui-icon icon-logout" />
      </button>
    </aside>
  );
}
