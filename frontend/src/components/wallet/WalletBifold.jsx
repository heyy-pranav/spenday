import { useState, useMemo } from 'react';
import { formatWalletCardMask } from '../../utils/analytics';

// WalletBifold — luxury leather bifold wallet with dynamic cascading card stack,
// interactive front-card switching, accessible balance reveal, and responsive ID compartment.
export default function WalletBifold({
  cards,
  balance = 0,
  photo,
  statusClass = '',
  optionsOpen,
  onToggleOptions,
  onEditCards,
  onRemovePhoto,
  onOpenUpload
}) {
  const [activeCardId, setActiveCardId] = useState(null);
  const [balanceRevealed, setBalanceRevealed] = useState(false);

  // Normalize card data from object or array
  const cardList = useMemo(() => {
    if (!cards) return [];
    if (Array.isArray(cards)) {
      return cards.map((c, idx) => ({
        id: c.key || c.id || `card-${idx}`,
        name: c.name || `CARD ${idx + 1}`,
        label: c.label || 'Holder',
        info: c.info || '',
        number: c.number || '•••• •••• ••••'
      }));
    }
    return Object.entries(cards).map(([key, val]) => ({
      id: key,
      name: val.name || key.toUpperCase(),
      label: val.label || 'Holder',
      info: val.info || '',
      number: val.number || '•••• •••• ••••'
    }));
  }, [cards]);

  // Determine current active card (defaults to the front/last card or user selection)
  const activeCard = useMemo(() => {
    if (!cardList.length) return null;
    const found = cardList.find((c) => c.id === activeCardId);
    return found || cardList[cardList.length - 1];
  }, [cardList, activeCardId]);

  // Build the display stack: active card in front (highest z-index),
  // other cards cascading behind it.
  // When > 3 cards, cap visible strips at 3 and show +N badge on the back tier.
  const { visibleStack, extraCount } = useMemo(() => {
    if (!cardList.length) return { visibleStack: [], extraCount: 0 };
    if (!activeCard) return { visibleStack: cardList, extraCount: 0 };

    const others = cardList.filter((c) => c.id !== activeCard.id);
    const maxBackCards = 2;
    const visibleOthers = others.slice(0, maxBackCards);
    const extra = Math.max(0, others.length - maxBackCards);

    // Order from back to front: [backTier, (middleTier), frontTier(activeCard)]
    const stack = [...visibleOthers.reverse(), activeCard];
    return { visibleStack: stack, extraCount: extra };
  }, [cardList, activeCard]);

  // Format currency for balance reveal (INR)
  const formattedBalance = useMemo(() => {
    try {
      return new Intl.NumberFormat('en-IN', {
        style: 'currency',
        currency: 'INR',
        maximumFractionDigits: 2
      }).format(balance || 0);
    } catch {
      return `₹${Number(balance || 0).toFixed(2)}`;
    }
  }, [balance]);

  const handleCardClick = (id) => {
    setActiveCardId(id);
  };

  const handleCardKeyDown = (e, id) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      setActiveCardId(id);
    }
  };

  return (
    <section className="panel wallet-visual-panel">
      <div className="panel-head">
        <h2>Premium Bifold</h2>
        <div className="wallet-options">
          <button
            type="button"
            className="wallet-options-trigger"
            id="walletOptionsBtn"
            aria-label="Wallet options"
            aria-expanded={optionsOpen ? 'true' : 'false'}
            aria-controls="walletOptionsMenu"
            onClick={(e) => {
              e.stopPropagation();
              onToggleOptions();
            }}
          >
            ···
          </button>
          <div className={`wallet-options-menu${optionsOpen ? ' is-open' : ''}`} id="walletOptionsMenu">
            <button type="button" id="walletEditCardsBtn" onClick={onEditCards}>Edit cards</button>
            <button type="button" id="walletRemovePhotoBtn" onClick={onRemovePhoto}>Remove photo</button>
          </div>
        </div>
      </div>

      <div className="wallet-scene">
        <div className={`premium-bifold ${statusClass}`} id="premiumBifold">
          <div className="wallet-outer">
            <div className="leather-grain" />
            <div className="edge-shadow-top" />
            <div className="edge-shadow-bottom" />
            <div className="edge-shadow-left" />
            <div className="edge-shadow-right" />
            <div className="stitching" />
          </div>

          <div className="fold-shadow-left" />
          <div className="fold-shadow-right" />
          <div className="fold-line" />

          {/* Left Pocket: Cards Stack + Leather Balance Flap */}
          <div className="left-half">
            <div className="card-stack-area" role="region" aria-label="Wallet cards stack">
              {visibleStack.map((card, tierIndex) => {
                const isActive = card.id === activeCard?.id;
                const isBack = !isActive;
                const isTopTier = tierIndex === 0 && extraCount > 0;
                const cardZIndex = 10 + tierIndex;

                return (
                  <div
                    key={card.id}
                    className={`wcard wc-${card.id}${isActive ? ' is-active' : ' is-back'}`}
                    data-wallet-card={card.id}
                    role="button"
                    tabIndex={0}
                    aria-label={isActive ? `${card.name} card (active)` : `Bring ${card.name} card to front`}
                    style={{
                      '--tier': tierIndex,
                      zIndex: cardZIndex
                    }}
                    onClick={() => handleCardClick(card.id)}
                    onKeyDown={(e) => handleCardKeyDown(e, card.id)}
                  >
                    <div className="wcard-inner">
                      <div className="wcard-top">
                        <span data-card-name className="wcard-name">{card.name}</span>
                        <div className="wcard-top-right">
                          {isTopTier && (
                            <span className="wcard-extra-badge" title={`${extraCount} more cards tucked behind`}>
                              +{extraCount}
                            </span>
                          )}
                          <div className="wchip" aria-hidden="true" />
                        </div>
                      </div>
                      <div className="wcard-bottom" aria-hidden={isBack ? 'true' : 'false'}>
                        <div>
                          <span className="wlabel" data-card-label>{card.label}</span>
                          <span className="wvalue" data-card-info>{card.info}</span>
                        </div>
                        <div>
                          <span className="wstars" data-card-masked>{formatWalletCardMask(card.number)}</span>
                          <span className="wnumber" data-card-number>{card.number}</span>
                        </div>
                      </div>
                    </div>
                  </div>
                );
              })}

              {/* Brown Leather Pocket Pouch & Balance Flap */}
              <div className="pocket-strip">
                <svg viewBox="0 0 168 64" fill="none" xmlns="http://www.w3.org/2000/svg" className="pocket-svg" preserveAspectRatio="none">
                  <path d="M 0 10 C 0 5,3 5,6 5 C 12 5,15 14,24 14 L 144 14 C 153 14,156 5,162 5 C 165 5,168 5,168 10 L 168 52 C 168 62,156 64,144 64 L 24 64 C 12 64,0 62,0 52 Z" fill="#6B3510" />
                  <path d="M 4 11 C 4 7,7 7,9 7 C 14 7,16 15,24 15 L 144 15 C 152 15,154 7,159 7 C 161 7,164 7,164 11 L 164 52 C 164 61,154 63,144 63 L 24 63 C 14 63,4 61,4 52 Z" stroke="#9E5620" strokeWidth="1" strokeDasharray="5 3" />
                </svg>
                <div className="pocket-info">
                  <div className="bal-wrap" aria-live="polite">
                    <div className={`bal-stars${balanceRevealed ? ' is-hidden' : ''}`}>*****</div>
                    <div className={`bal-real${balanceRevealed ? ' is-visible' : ''}`} id="walletBalanceReveal">{formattedBalance}</div>
                  </div>
                  <div className="bal-label">Balance</div>
                  <button
                    type="button"
                    className="eye-toggle-btn"
                    id="walletBalanceToggleBtn"
                    aria-label={balanceRevealed ? "Hide balance" : "Show balance"}
                    aria-pressed={balanceRevealed}
                    onClick={(e) => {
                      e.stopPropagation();
                      setBalanceRevealed((prev) => !prev);
                    }}
                  >
                    <svg className={`ei ei-slash${balanceRevealed ? ' is-hidden' : ''}`} width="14" height="14" viewBox="0 0 24 24" fill="none" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" /><circle cx="12" cy="12" r="3" /><line x1="3" y1="3" x2="21" y2="21" />
                    </svg>
                    <svg className={`ei ei-open${balanceRevealed ? ' is-visible' : ''}`} width="14" height="14" viewBox="0 0 24 24" fill="none" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" /><circle cx="12" cy="12" r="3" />
                    </svg>
                  </button>
                </div>
              </div>
            </div>
          </div>

          {/* Right Pocket: Photo / ID Compartment */}
          <div className="right-half">
            <div className="id-slot-wrapper">
              <button
                className="id-window"
                id="idWindow"
                type="button"
                aria-haspopup="dialog"
                aria-controls="walletUploadModal"
                aria-label={photo ? "Change wallet photo or ID" : "Click to add photo or ID"}
                onClick={onOpenUpload}
              >
                <div className="inner-stitching-right" />
                {photo ? (
                  <img src={photo} alt="Wallet ID photo" className="wallet-earth-img" id="walletEarthImg" />
                ) : (
                  <div className="id-placeholder" id="idPlaceholder">
                    <span className="ui-icon icon-card" aria-hidden="true" />
                    <span>Click to add<br />photo / ID</span>
                  </div>
                )}
              </button>
              {photo ? (
                <div className="id-photo-controls">
                  <button
                    type="button"
                    className="id-control-pill"
                    aria-label="Replace photo"
                    onClick={(e) => {
                      e.stopPropagation();
                      onOpenUpload();
                    }}
                  >
                    Replace
                  </button>
                  <button
                    type="button"
                    className="id-control-pill danger"
                    aria-label="Remove photo"
                    onClick={(e) => {
                      e.stopPropagation();
                      onRemovePhoto();
                    }}
                  >
                    Remove
                  </button>
                </div>
              ) : null}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
