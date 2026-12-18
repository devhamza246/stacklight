export const TOUR_SEEN_KEY = "stacklight-tour-seen";

/** True for a visitor who has never finished or skipped the tour (storage may be blocked: then treat as new). */
export function shouldAutoStartTour(): boolean {
  try { return !localStorage.getItem(TOUR_SEEN_KEY); } catch { return true; }
}

export function markTourSeen(): void {
  try { localStorage.setItem(TOUR_SEEN_KEY, "1"); } catch { /* ignore */ }
}

/**
 * Waits `delay` ms, then calls `start`, unless the visitor has already used the page
 * (typed, clicked or pressed a key) in the meantime. Returns a cancel function.
 */
export function scheduleAutoTour(start: () => void, delay = 1500): () => void {
  if (!shouldAutoStartTour()) return () => {};
  let touched = false;
  const touch = () => { touched = true; };
  const evts = ["pointerdown", "keydown", "input"] as const;
  evts.forEach((e) => document.addEventListener(e, touch, true));
  const t = window.setTimeout(() => { if (!touched) start(); }, delay);
  return () => { window.clearTimeout(t); evts.forEach((e) => document.removeEventListener(e, touch, true)); };
}
