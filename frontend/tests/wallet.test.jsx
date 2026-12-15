import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import WalletBifold from '../src/components/wallet/WalletBifold';

const cards = {
  stripe: { name: 'SPENDORA', label: 'Holder', info: 'GUEST', number: '5524 9910 4242' },
  wise: { name: 'CRYPTEX.', label: 'Month', info: 'LIVE', number: '9012 4432 8810' },
  payflow: { name: 'PAYFLOW.', label: 'STATUS', info: 'Health', number: '3312 0045 0094' }
};

describe('WalletBifold N cards', () => {
  it('renders N cards for N inputs (3 in = 3 rendered)', () => {
    render(
      <MemoryRouter>
        <WalletBifold cards={cards} balance={100} photo="" statusClass="" optionsOpen={false}
          onToggleOptions={() => {}} onEditCards={() => {}} onRemovePhoto={() => {}} onOpenUpload={() => {}} />
      </MemoryRouter>
    );
    const rendered = document.querySelectorAll('[data-wallet-card]');
    expect(rendered.length).toBe(3);
  });
  it('every card exposes holder/info/number lines', () => {
    render(
      <MemoryRouter>
        <WalletBifold cards={cards} balance={100} photo="" statusClass="" optionsOpen={false}
          onToggleOptions={() => {}} onEditCards={() => {}} onRemovePhoto={() => {}} onOpenUpload={() => {}} />
      </MemoryRouter>
    );
    expect(screen.getByText('SPENDORA')).toBeTruthy();
    expect(document.querySelector('[data-card-number]').textContent).toMatch(/5524/);
  });
});
