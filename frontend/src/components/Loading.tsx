import { useEffect, useState } from 'react';

// The live API is on a free plan that sleeps after ~15 idle minutes; the first request can take up to a minute.
const SLOW_MS = 4000;

export default function Loading({ label = 'Loading' }: { label?: string }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setSlow(true), SLOW_MS);
    return () => window.clearTimeout(timer);
  }, []);
  return (
    <p className="loading" role="status">
      <span className="spinner" aria-hidden="true" />
      {label}…
      {slow && <span className="meta"> The server may be waking up; this can take up to a minute.</span>}
    </p>
  );
}
