"use client";

import { useEffect, useRef, useState } from "react";
import { CheckCircle2, X } from "lucide-react";
import { Button } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { CONFIRM, TOAST, type ConfirmDetail, type ToastDetail } from "@/lib/feedback";

/** Shows short messages, "are you sure?" questions, and the reason when an action fails without the
 *  page itself saying so. Without this, a refused click looks like nothing happened. */
export function Feedback() {
  const [toast, setToast] = useState<ToastDetail | null>(null);
  const [question, setQuestion] = useState<ConfirmDetail | null>(null);

  useEffect(() => {
    const onToast = (e: Event) => setToast((e as CustomEvent<ToastDetail>).detail);
    const onConfirm = (e: Event) => setQuestion((e as CustomEvent<ConfirmDetail>).detail);
    const onReject = (e: PromiseRejectionEvent) => {
      if (!(e.reason instanceof ApiError)) return;
      e.preventDefault();
      if (e.reason.status !== 401) setToast({ text: e.reason.message, kind: "error" });
    };
    window.addEventListener(TOAST, onToast);
    window.addEventListener(CONFIRM, onConfirm);
    window.addEventListener("unhandledrejection", onReject);
    return () => {
      window.removeEventListener(TOAST, onToast);
      window.removeEventListener(CONFIRM, onConfirm);
      window.removeEventListener("unhandledrejection", onReject);
    };
  }, []);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), toast.kind === "error" ? 10_000 : 4_000);
    return () => clearTimeout(t);
  }, [toast]);

  return (
    <>
      {toast && (
        <div role={toast.kind === "error" ? "alert" : "status"}
          className={`fixed inset-x-4 bottom-4 z-[60] mx-auto flex max-w-md items-start gap-2 rounded-md border px-3 py-2 text-sm shadow-lg ${
            toast.kind === "error"
              ? "border-red-300 bg-red-50 text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200"
              : "border-green-300 bg-green-50 text-green-900 dark:border-green-900 dark:bg-green-950 dark:text-green-200"}`}>
          {toast.kind === "success" && <CheckCircle2 size={16} aria-hidden className="mt-0.5 shrink-0" />}
          <span className="flex-1">{toast.text}</span>
          <button onClick={() => setToast(null)} aria-label="Sluiten" className="p-0.5"><X size={15} /></button>
        </div>
      )}
      {question && <Question key={question.text} {...question} done={() => setQuestion(null)} />}
    </>
  );
}

function Question({ text, yes, danger, answer, done }: ConfirmDetail & { done: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { dialog.current?.showModal(); }, []);
  const choose = (ok: boolean) => { dialog.current?.close(); done(); answer(ok); };
  return (
    <dialog ref={dialog} aria-label="Weet je het zeker?" onCancel={(e) => { e.preventDefault(); choose(false); }}
      onKeyDown={(e) => e.stopPropagation()} onMouseDown={(e) => { if (e.target === dialog.current) choose(false); }}
      className="m-auto w-[calc(100%-2rem)] max-w-sm rounded-xl border border-zinc-200 bg-white p-0 text-zinc-900 shadow-xl backdrop:bg-black/50 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100">
      <div className="space-y-4 p-5">
        <p className="whitespace-pre-line text-sm">{text}</p>
        <div className="flex justify-end gap-2">
          <Button autoFocus variant="secondary" onClick={() => choose(false)}>Terug</Button>
          <Button variant={danger ? "danger" : "primary"} onClick={() => choose(true)}>{yes}</Button>
        </div>
      </div>
    </dialog>
  );
}
