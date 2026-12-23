/** Small messages and "are you sure?" questions that any page can use. Shown by components/Feedback.tsx. */
export type ToastDetail = { text: string; kind: "success" | "error" };
export type ConfirmDetail = { text: string; yes: string; danger: boolean; answer: (ok: boolean) => void };

export const TOAST = "lt-toast";
export const CONFIRM = "lt-confirm";

/** Says at the bottom of the screen that something worked (or didn't). */
export function toast(text: string, kind: ToastDetail["kind"] = "success") {
  window.dispatchEvent(new CustomEvent<ToastDetail>(TOAST, { detail: { text, kind } }));
}

/** Asks before something is deleted or lost. Resolves to true only when the user agrees. */
export function confirmAction(text: string, { yes = "Verwijderen", danger = true } = {}): Promise<boolean> {
  return new Promise((answer) => {
    window.dispatchEvent(new CustomEvent<ConfirmDetail>(CONFIRM, { detail: { text, yes, danger, answer } }));
  });
}
