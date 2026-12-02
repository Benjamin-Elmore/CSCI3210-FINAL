import type { ReactNode } from 'react';

interface Props {
  id: string;
  label: string;
  errors?: string[] | undefined;
  hint?: string;
  children: ReactNode;
}

// Label, control, hint and error messages wired together with aria-describedby by id convention.
export default function Field({ id, label, errors, hint, children }: Props) {
  return (
    <div className={errors?.length ? 'field field--error' : 'field'}>
      <label htmlFor={id}>{label}</label>
      {children}
      {hint && <p className="field__hint" id={`${id}-hint`}>{hint}</p>}
      {errors?.length ? (
        <p className="field__error" id={`${id}-error`}>{errors.join(' ')}</p>
      ) : null}
    </div>
  );
}

export function describedBy(id: string, errors?: string[], hint?: boolean): string | undefined {
  const ids = [hint ? `${id}-hint` : '', errors?.length ? `${id}-error` : ''].filter(Boolean);
  return ids.length ? ids.join(' ') : undefined;
}
