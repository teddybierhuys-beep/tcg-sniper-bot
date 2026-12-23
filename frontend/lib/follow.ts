import { useEffect, useRef } from "react";

/** The "Product volgen" window can be opened from any page. Shown by components/AppShell.tsx. */
export const OPEN_FOLLOW = "lt-follow";
const FOLLOWED = "lt-followed";

export function openFollow() {
  window.dispatchEvent(new Event(OPEN_FOLLOW));
}

/** Tells the page behind the window that there is something new to show. */
export function followedSomething() {
  window.dispatchEvent(new Event(FOLLOWED));
}

/** Calls reload when a product was followed somewhere on the page or in the window. */
export function useFollowed(reload: () => unknown) {
  const latest = useRef(reload);
  useEffect(() => { latest.current = reload; });
  useEffect(() => {
    const on = () => void latest.current();
    window.addEventListener(FOLLOWED, on);
    return () => window.removeEventListener(FOLLOWED, on);
  }, []);
}

/** Does this text hold a web address? Otherwise it is a name or description to search for. */
export const hasLink = (text: string) => /https?:\/\/|(^|\s)([a-z0-9-]+\.)+[a-z]{2,}\//i.test(text);
