import { Link } from 'react-router';
import { usePageTitle } from '../usePageTitle';

export default function NotFound() {
  usePageTitle('Not found');
  return (
    <div className="page-header">
      <p><Link className="back-link" to="/">← Library</Link></p>
      <h1>Page not found</h1>
      <p className="meta">The page does not exist, or you do not have access to it.</p>
    </div>
  );
}
