import { Link, NavLink } from 'react-router-dom';

// Topbar — greeting, responsive top pills, and notification/message/profile menus.
// Same markup/classes as the legacy topbar.
export default function Topbar({
  greeting,
  user,
  isAuthenticated,
  displayName,
  initial,
  openPanel,
  onTogglePanel,
  onLogin,
  onSwitchMode,
  onLogout
}) {
  return (
    <nav className="topbar">
      <div className="greeting">
        <Link className="brand-title-link" to="/" aria-label="Go to dashboard top">
          <h1 className="brand-word">Spenday</h1>
        </Link>
        <p id="timeGreeting">{greeting}</p>
      </div>
      <div className="mobile-top-nav-wrap mobile-tablet-only">
        <nav className="mobile-nav-top-left" aria-label="Sections navigation">
          <NavLink to="/analytics" className={({ isActive }) => `mobile-nav-pill${isActive ? ' active' : ''}`} title="Analytics" aria-label="Analytics">
            <span className="ui-icon icon-chart" aria-hidden="true" />
            <span>Analytics</span>
          </NavLink>
          <NavLink to="/wallet" className={({ isActive }) => `mobile-nav-pill${isActive ? ' active' : ''}`} title="Wallet" aria-label="Wallet">
            <span className="ui-icon icon-wallet" aria-hidden="true" />
            <span>Wallet</span>
          </NavLink>
          <NavLink to="/categories" className={({ isActive }) => `mobile-nav-pill${isActive ? ' active' : ''}`} title="Categories" aria-label="Categories">
            <span className="ui-icon icon-list" aria-hidden="true" />
            <span>Categories</span>
          </NavLink>
          <NavLink to="/alerts" className={({ isActive }) => `mobile-nav-pill${isActive ? ' active' : ''}`} title="Alerts" aria-label="Alerts">
            <span>Alerts</span>
          </NavLink>
          <NavLink to="/budgets" className={({ isActive }) => `mobile-nav-pill${isActive ? ' active' : ''}`} title="Budgets" aria-label="Budgets">
            <span>Budgets</span>
          </NavLink>
          <NavLink to="/guardian" className={({ isActive }) => `mobile-nav-pill${isActive ? ' active' : ''}`} title="Guardian" aria-label="Guardian">
            <span>Guardian</span>
          </NavLink>
          <NavLink to="/assistant" className={({ isActive }) => `mobile-nav-pill${isActive ? ' active' : ''}`} title="Assistant" aria-label="Assistant">
            <span>Assistant</span>
          </NavLink>
          <NavLink to="/simulation-lab" className={({ isActive }) => `mobile-nav-pill${isActive ? ' active' : ''}`} title="Simulation Lab" aria-label="Simulation Lab">
            <span>Sim Lab</span>
          </NavLink>
          <NavLink to="/models" className={({ isActive }) => `mobile-nav-pill${isActive ? ' active' : ''}`} title="Models" aria-label="Models">
            <span>Models</span>
          </NavLink>
        </nav>
      </div>
      <div className="top-actions">
        <div className="action-menu desktop-only">
          <button className="round-action" id="notificationBtn" title="Notifications" aria-expanded={openPanel === 'notification' ? 'true' : 'false'} aria-controls="notificationPanel" onClick={() => onTogglePanel('notification')}>
            <span className="ui-icon icon-bell" />
          </button>
          <div className={`menu-panel${openPanel === 'notification' ? ' is-open' : ''}`} id="notificationPanel">
            <strong>Notifications</strong>
            <p id="notificationText">Your dashboard is up to date.</p>
          </div>
        </div>
        <div className="action-menu desktop-only">
          <button className="round-action" id="messageBtn" title="Messages" aria-expanded={openPanel === 'message' ? 'true' : 'false'} aria-controls="messagePanel" onClick={() => onTogglePanel('message')}>
            <span className="ui-icon icon-mail" />
          </button>
          <div className={`menu-panel${openPanel === 'message' ? ' is-open' : ''}`} id="messagePanel">
            <strong>Messages</strong>
            <p>No messages yet. Expense alerts will appear here.</p>
          </div>
        </div>
        <div className="action-menu">
          <button className={`avatar desktop-only${isAuthenticated && user.picture ? ' has-photo' : ''}`} id="profileBtn" aria-label="User profile" aria-expanded={openPanel === 'profile' ? 'true' : 'false'} aria-controls="profilePanel" onClick={() => onTogglePanel('profile')}>
            {isAuthenticated && user.picture ? (
              <img className="avatar-photo" src={user.picture} alt="" decoding="async" referrerPolicy="no-referrer" />
            ) : null}
            <span className="ui-icon icon-user" id="avatarGuestIcon" aria-hidden="true" hidden={isAuthenticated} />
            <span id="avatarInitial" hidden={!isAuthenticated || Boolean(user.picture)}>{isAuthenticated && !user.picture ? initial : ''}</span>
          </button>
          <div className={`menu-panel profile-panel${isAuthenticated ? '' : ' is-signed-out'}${openPanel === 'profile' ? ' is-open' : ''}`} id="profilePanel">
            <strong id="profileName">{isAuthenticated ? displayName : 'Login or sign up'}</strong>
            <p id="profileSubtitle">{isAuthenticated ? (user.email || 'Signed in with OAuth2') : 'Start your Spenday experience and keep your spending secure.'}</p>
            <button type="button" id="profileAddBtn" hidden={!isAuthenticated} onClick={onSwitchMode}>
              Switch user mode
            </button>
            {isAuthenticated ? (
              <button type="button" className="profile-danger" id="profileLogoutBtn" onClick={onLogout}>
                Logout
              </button>
            ) : (
              <button type="button" className="profile-secondary" id="profileLoginBtn" onClick={onLogin}>
                Login or sign up
              </button>
            )}
          </div>
        </div>
      </div>
    </nav>
  );
}
