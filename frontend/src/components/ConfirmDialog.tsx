import { useEffect, useRef, type ReactNode } from 'react';

interface Props {
  open: boolean;
  title: string;
  message: string;
  confirmLabel: string;
  busy?: boolean;
  error?: string;
  children?: ReactNode;
  onConfirm: () => void;
  onCancel: () => void;
}

// Optional children (e.g. a date field) sit between the message and the buttons.
// Native <dialog>: showModal() traps focus, Esc cancels, and focus returns to the opener on close.
export default function ConfirmDialog({ open, title, message, confirmLabel, busy, error, children, onConfirm, onCancel }: Props) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog ref={ref} className="dialog" aria-labelledby="dialog-title" aria-describedby="dialog-message"
      onCancel={(e) => { e.preventDefault(); onCancel(); }}>
      <h2 id="dialog-title">{title}</h2>
      <p id="dialog-message">{message}</p>
      {children}
      {error && <p className="alert alert--error" role="alert">{error}</p>}
      <div className="button-row">
        <button className="button button--quiet" type="button" onClick={onCancel} autoFocus>Cancel</button>
        <button className="button" type="button" onClick={onConfirm} disabled={busy}>
          {busy ? 'Working…' : confirmLabel}
        </button>
      </div>
    </dialog>
  );
}
