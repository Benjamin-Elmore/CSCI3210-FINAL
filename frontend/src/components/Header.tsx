import { useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router';
import { useAuth } from '../auth';
import { useToast } from './Toast';

export default function Header() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const notify = useToast();
  const [error, setError] = useState('');

  async function signOut() {
    setError('');
    try {
      await logout();
      notify('Signed out.');
      navigate('/login');
    } catch {
      setError('Sign-out failed. Try again.');
    }
  }

  return (
    <header className="site-header">
      <Link className="site-header__name" to="/">Compartment</Link>
      <nav className="site-nav" aria-label="Sections">
        <ul className="site-nav__list">
          {user ? (
            <>
              <li><NavLink to="/" end>Library</NavLink></li>
              {(user.role === 'lead' || user.role === 'security_officer') && <li><NavLink to="/read-ins">Read-ins</NavLink></li>}
              {user.role === 'security_officer' && (
                <>
                  <li><NavLink to="/admin/users">Users</NavLink></li>
                  {user.can_view_metrics && (
                    <>
                      <li><NavLink to="/admin/stats">Stats</NavLink></li>
                      <li><NavLink to="/admin/audit">Audit</NavLink></li>
                    </>
                  )}
                </>
              )}
              <li><NavLink to="/profile">Profile</NavLink></li>
            </>
          ) : (
            <>
              <li><NavLink to="/login">Sign in</NavLink></li>
              <li><NavLink to="/register">Register</NavLink></li>
            </>
          )}
        </ul>
      </nav>
      {user && (
        <div className="session">
          <span className="session__who">{user.username} <span aria-hidden="true">/</span> {user.role_label} <span aria-hidden="true">/</span> L{user.clearance}</span>
          <button className="button button--quiet" type="button" onClick={signOut}>Sign out</button>
          {error && <span className="field__error" role="alert">{error}</span>}
        </div>
      )}
    </header>
  );
}
