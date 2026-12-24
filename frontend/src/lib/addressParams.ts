import { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';

/**
 * The filters of a page, kept in its address (1.56). The router changes the address a moment later than
 * asked, so with useSearchParams alone fast typing loses letters and two quick choices lose the first one.
 * Here the page sees its own latest change at once, and the address follows.
 */
export function useAddressParams(): [URLSearchParams, (next: URLSearchParams | ((now: URLSearchParams) => URLSearchParams)) => void] {
  const [url, setUrl] = useSearchParams();
  // The page's latest change, until the address shows it. The ref always has the newest one, even between
  // two drawings of the page, so a change that lands late never replaces a newer one.
  const [mine, setMine] = useState<URLSearchParams | null>(null);
  const pending = useRef<URLSearchParams | null>(null);
  const landed = url.toString();
  useEffect(() => {
    if (pending.current?.toString() !== landed) return;
    pending.current = null;
    setMine(null);
  }, [landed, mine]);
  const set = (next: URLSearchParams | ((now: URLSearchParams) => URLSearchParams)) => {
    const n = typeof next === 'function' ? next(new URLSearchParams(pending.current ?? url)) : next;
    pending.current = n;
    setMine(n);
    setUrl(n, { replace: true });
  };
  return [mine ?? url, set];
}
