import DOMPurify from 'dompurify';
import { useMemo } from 'react';

// The server already cleans Markdown with bleach on save; DOMPurify is the second layer at render time.
export default function SafeHtml({ html, className }: { html: string; className?: string }) {
  const clean = useMemo(() => DOMPurify.sanitize(html, { USE_PROFILES: { html: true }, FORBID_ATTR: ['style'] }), [html]);
  return <div className={className} dangerouslySetInnerHTML={{ __html: clean }} />;
}
