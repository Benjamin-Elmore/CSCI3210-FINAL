import { NavLink, Link } from 'react-router';

export default function Header() {
  return (
    <header className="site-header">
      <Link className="site-header__name" to="/">Compartment</Link>
      <nav className="site-nav" aria-label="Sections">
        <ul className="site-nav__list">
          <li><NavLink to="/" end>Library</NavLink></li>
        </ul>
      </nav>
    </header>
  );
}
