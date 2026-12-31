import { type ReactNode, useId, useLayoutEffect, useRef } from "react";
import { Button, type Look } from "./button";

interface DialogProps {
  title: string;
  /** Stays open, because what it has sent is still under way and may fail. */
  busy?: boolean;
  onClose: () => void;
  children: ReactNode;
}

/** Is open as long as it is there. */
export function Dialog({ title, busy, onClose, children }: DialogProps) {
  const id = useId();
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    // Gives the focus back, which a dialog that only vanishes does not.
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={id}
      onCancel={(event) => busy && event.preventDefault()}
      onClose={() => ref.current?.open || onClose()}
      className="m-auto w-[min(30rem,calc(100vw-2rem))] rounded-xl bg-white p-6 text-ink shadow-[0_10px_30px_rgb(13_15_1/0.12)] backdrop:bg-ink/40"
    >
      <div className="flex flex-col gap-5">
        <h2 id={id} className="text-lg font-semibold">
          {title}
        </h2>
        {children}
      </div>
    </dialog>
  );
}

interface ConfirmProps extends DialogProps {
  yes: string;
  look?: Look;
  onYes: () => void;
}

export function Confirm({ title, yes, look = "danger", onYes, onClose, children }: ConfirmProps) {
  return (
    <Dialog title={title} onClose={onClose}>
      <div className="flex flex-col gap-2 text-soft">{children}</div>
      <div className="flex flex-wrap justify-end gap-3">
        <Button onClick={onClose}>Abbrechen</Button>
        <Button
          look={look}
          onClick={() => {
            onClose();
            onYes();
          }}
        >
          {yes}
        </Button>
      </div>
    </Dialog>
  );
}
