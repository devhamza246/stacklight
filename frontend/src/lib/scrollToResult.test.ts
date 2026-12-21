import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { scrollToResult } from "./scrollToResult";

function rig(threadTop: number, threadH: number, elTop: number, scrollTop = 0) {
  const thread = document.createElement("div");
  const el = document.createElement("div");
  thread.appendChild(el);
  document.body.appendChild(thread);
  thread.getBoundingClientRect = () => ({ top: threadTop, height: threadH, bottom: threadTop + threadH } as DOMRect);
  el.getBoundingClientRect = () => ({ top: elTop } as DOMRect);
  Object.defineProperty(thread, "scrollTop", { value: scrollTop, configurable: true });
  const scrollTo = vi.fn();
  thread.scrollTo = scrollTo as unknown as typeof thread.scrollTo;
  const focus = vi.spyOn(el, "focus");
  return { thread, el, scrollTo, focus };
}
const media = (reduce: boolean) =>
  vi.stubGlobal("matchMedia", (q: string) => ({ matches: reduce && q.includes("reduce"), addEventListener() {}, removeEventListener() {} }));

beforeEach(() => { vi.useFakeTimers(); media(false); });
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); document.body.innerHTML = ""; });

describe("scrollToResult", () => {
  it("smooth-scrolls the thread so the result starts near the top, and focuses it without scrolling", () => {
    const { thread, el, scrollTo, focus } = rig(60, 600, 900, 100);
    scrollToResult(thread, el);
    vi.advanceTimersByTime(200);
    expect(scrollTo).toHaveBeenCalledWith({ top: 100 + (900 - 60) - 16, behavior: "smooth" });
    expect(focus).toHaveBeenCalledWith({ preventScroll: true });
    expect(el.getAttribute("tabindex")).toBe("-1");
  });

  it("does not scroll when the result already starts on screen, but still moves focus", () => {
    const { thread, el, scrollTo, focus } = rig(60, 600, 120);
    scrollToResult(thread, el);
    vi.advanceTimersByTime(200);
    expect(scrollTo).not.toHaveBeenCalled();
    expect(focus).toHaveBeenCalledWith({ preventScroll: true });
  });

  it("jumps instantly when the visitor prefers reduced motion", () => {
    media(true);
    const { thread, el, scrollTo } = rig(60, 600, 900);
    scrollToResult(thread, el);
    vi.advanceTimersByTime(200);
    expect(scrollTo).toHaveBeenCalledWith(expect.objectContaining({ behavior: "auto" }));
  });

  it.each(["wheel", "touchstart", "keydown", "mousedown"])("backs off, scroll and focus, if the visitor %s first", (type) => {
    const { thread, el, scrollTo, focus } = rig(60, 600, 900);
    scrollToResult(thread, el);
    window.dispatchEvent(new Event(type));
    vi.advanceTimersByTime(500);
    expect(scrollTo).not.toHaveBeenCalled();
    expect(focus).not.toHaveBeenCalled();
  });

  it("cancel() stops a pending scroll and removes its listeners", () => {
    const { thread, el, scrollTo } = rig(60, 600, 900);
    const cancel = scrollToResult(thread, el);
    cancel();
    vi.advanceTimersByTime(500);
    expect(scrollTo).not.toHaveBeenCalled();
  });
});
