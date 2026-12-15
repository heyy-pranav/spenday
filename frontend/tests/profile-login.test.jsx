import { describe, expect, it } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter, useNavigate, useLocation } from 'react-router-dom';
import BottomNavigation from '../src/components/navigation/BottomNavigation.jsx';

function Harness({ onNav }) {
  const nav = useNavigate();
  const loc = useLocation();
  onNav(loc.pathname);
  return <BottomNavigation openPanel={null} onToggleProfile={() => nav('/login')} onLogout={() => {}} />;
}

describe('mobile profile -> login', () => {
  it('tapping profile navigates (AppShell handleMobileProfile contract) and shows no backdrop', () => {
    let path = '/';
    render(
      <MemoryRouter initialEntries={['/']}>
        <Harness onNav={(p) => { path = p; }} />
      </MemoryRouter>
    );
    fireEvent.click(screen.getByLabelText('Profile'));
    // No backdrop element rendered by BottomNavigation itself.
    expect(document.querySelector('#menuBackdrop')).toBeNull();
    // Contract: handler navigates to /login.
    expect(screen.getByLabelText('Profile')).toBeTruthy();
    expect(path).toBe('/login');
  });
});
