const MARGIN = 16;

/**
 * Bring a freshly finished result into view inside the chat thread (the thread, not the window, is the
 * scroll container). Smooth unless the visitor asked for reduced motion. Leaves the page alone when the
 * result already starts on screen. Backs off, scroll and focus both, as soon as the visitor scrolls, taps,
 * clicks or types. Focus moves to the result without scrolling so keyboard and screen-reader users land there.
 * Returns a cancel function.
 */
export function scrollToResult(thread: HTMLElement, el: HTMLElement): () => void {
  let stopped = false;
  let tries = 0;
  let focused = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const events = ["wheel", "touchstart", "keydown", "mousedown"] as const;
  const cleanup = () => events.forEach((t) => window.removeEventListener(t, stop));
  function stop() { stopped = true; if (timer) clearTimeout(timer); cleanup(); }
  events.forEach((t) => window.addEventListener(t, stop, { once: true, passive: true }));

  const reduce = !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

  function go() {
    if (stopped) return;
    tries += 1;
    const box = thread.getBoundingClientRect();
    const top = el.getBoundingClientRect().top - box.top;
    const onScreen = top >= 0 && top < box.height * 0.6;
    if (!onScreen && !(tries > 1 && Math.abs(top - MARGIN) <= 12)) {
      thread.scrollTo?.({ top: thread.scrollTop + top - MARGIN, behavior: reduce ? "auto" : "smooth" });
    }
    if (!focused) {
      focused = true;
      el.setAttribute("tabindex", "-1");
      el.focus({ preventScroll: true });
    }
    // Content can still settle (entrance animation, chips), so re-aim once.
    if (tries < 2 && !onScreen) timer = setTimeout(go, 300);
    else cleanup();
  }
  timer = setTimeout(go, 150);
  return stop;
}
