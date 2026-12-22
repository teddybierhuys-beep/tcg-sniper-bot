"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

/** Loads a GET endpoint and exposes reload(). Pass null to skip loading. */
export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const latest = useRef(0);

  const reload = useCallback(async () => {
    if (!path) return;
    const request = ++latest.current; // a slow, older answer must not replace a newer one
    try {
      const fresh = await api<T>(path);
      if (request !== latest.current) return;
      setData(fresh);
      setError(null);
    } catch (e) {
      if (request === latest.current) setError(e instanceof Error ? e.message : "Laden is niet gelukt");
    }
  }, [path]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- fetch on mount / path change
    void reload();
  }, [reload]);

  return { data, error, reload, setData };
}

/** The value once it has stopped changing for a moment, e.g. a search box while someone types. */
export function useSettled<T>(value: T, ms = 300): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return settled;
}

/** Reads again every so often while the page is on screen, and right away when you come back to it. */
export function useAutoRefresh(reload: () => unknown, everyMs = 60_000) {
  useEffect(() => {
    let last = Date.now();
    const refresh = () => {
      if (document.hidden || Date.now() - last < Math.min(everyMs, 15_000)) return;
      last = Date.now();
      void reload();
    };
    const timer = setInterval(refresh, everyMs);
    document.addEventListener("visibilitychange", refresh);
    return () => { clearInterval(timer); document.removeEventListener("visibilitychange", refresh); };
  }, [reload, everyMs]);
}
