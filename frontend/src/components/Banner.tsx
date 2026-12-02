import type { Level } from '../api';

// Full-width classification strip. The text label carries the meaning; the pattern only reinforces it.
export default function Banner({ level, label }: { level: Level; label: string }) {
  return (
    <p className={`banner banner--l${level}`}>
      <span className="visually-hidden">Classification: </span>
      {label.toUpperCase()}
    </p>
  );
}
