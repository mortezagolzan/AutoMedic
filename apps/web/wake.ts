// The free server sleeps when nobody uses it, and takes about a minute to start.
import { useCallback, useEffect, useRef, useState } from "react";

// The host stops the server after 15 quiet minutes.
const FRESH = 10 * 60_000;
const GIVE_UP = 180_000;
/** Seconds to count down. A start on the live site took 43, and early is better than late. */
export const USUAL = 60;
const pause = (ms: number) => new Promise((r) => setTimeout(r, ms));

let heard = -Infinity;
/** The server answered just now, or a request failed and it must be checked again. */
export const heardFrom = (answered: boolean) =>
  void (heard = answered ? Date.now() : -Infinity);
export const awake = () => Date.now() - heard < FRESH;

let waiting: Promise<void> | undefined;
/** Resolves only after the server itself has answered. */
export function ready(api: string) {
  if (awake()) return Promise.resolve();
  waiting ??= wait(api).finally(() => (waiting = undefined));
  return waiting;
}
async function wait(api: string) {
  const deadline = Date.now() + GIVE_UP;
  // One stalled connection must not hold up the whole chat.
  const ask = (mode: RequestMode) =>
    fetch(api + "/health", {
      mode,
      signal: AbortSignal.timeout(8000),
      cache: "no-store",
    });
  while (Date.now() < deadline) {
    try {
      const response = await ask("cors");
      // While the server starts, the host may answer with a page of its own.
      if (response.ok && (await response.json()).status === "ready")
        return heardFrom(true);
    } catch (error) {
      // The host's own answers can't be read from another site, which looks just like
      // a browser extension that blocks the check. Only a blocked check fails again here.
      if (error instanceof TypeError)
        try {
          await ask("no-cors");
        } catch {
          try {
            // Opening a chat proves the same thing.
            const chat = await fetch(api + "/v1/sessions", {
              method: "POST",
              signal: AbortSignal.timeout(20_000),
            });
            if (chat.ok) return heardFrom(true);
          } catch {
            // Not yet.
          }
        }
    }
    await pause(2000);
  }
  throw Error("Startup timed out");
}

/** checking: too early to tell. waking: the server is starting. down: it did not start. */
export type Phase = "checking" | "waking" | "ready" | "down";
export function useServer(api: string | undefined) {
  const [phase, setPhase] = useState<Phase>("checking");
  const [justWoke, setJustWoke] = useState(false);
  const busy = useRef(false);
  const check = useCallback(async () => {
    if (!api || busy.current || awake()) return;
    busy.current = true;
    setPhase("checking");
    setJustWoke(false);
    let slow = false;
    // A server that is awake answers sooner, so most visitors never see the card.
    const timer = setTimeout(() => {
      slow = true;
      setPhase("waking");
    }, 1000);
    try {
      await ready(api);
      setPhase("ready");
      setJustWoke(slow);
    } catch {
      setPhase("down");
    } finally {
      clearTimeout(timer);
      busy.current = false;
    }
  }, []);
  useEffect(() => {
    void check();
    // The server may have gone to sleep while this tab was in the background.
    const back = () => void (document.hidden || check());
    document.addEventListener("visibilitychange", back);
    window.addEventListener("focus", back);
    return () => {
      document.removeEventListener("visibilitychange", back);
      window.removeEventListener("focus", back);
    };
  }, []);
  useEffect(() => {
    if (!justWoke) return;
    const timer = setTimeout(() => setJustWoke(false), 6000);
    return () => clearTimeout(timer);
  }, [justWoke]);
  return { phase, justWoke, check };
}
