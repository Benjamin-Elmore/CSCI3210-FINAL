import { useEffect } from 'react';

// Sets the tab title, which is also what screen readers announce after a route change.
export function usePageTitle(title: string | null | undefined) {
  useEffect(() => {
    document.title = title ? `${title} | Compartment` : 'Compartment';
  }, [title]);
}
