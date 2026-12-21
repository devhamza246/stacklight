import { act, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { initialRun, type RunState } from "../state/runReducer";
import { ChatPanel } from "./ChatPanel";

const noop = () => {};
const composer = { mode: "ask" as const, setMode: noop, tone: "support" as const, setTone: noop, askText: "", setAskText: noop, draftText: "", setDraftText: noop };
const panel = (run: RunState) => (
  <ChatPanel run={run} submitted="How long is the refund window?" notice={null} composer={composer} composerDisabled={false}
    sending={false} onSubmit={noop} onPick={noop} onAudit={noop} onRetry={noop} onRephrase={noop} onTour={noop}
    onViewTrace={noop} onViewQueue={noop} openChunkId={null} onOpenSource={noop} inputRef={{ current: null }} />
);
const verified = { type: "verified" as const, faithfulness: 1, claims_supported: 1, claims_total: 1 };
const running: RunState = { ...initialRun, phase: "running", verified, text: "30 days." };

let scrollTo: ReturnType<typeof vi.fn>;
beforeEach(() => {
  vi.useFakeTimers();
  scrollTo = vi.fn();
  Element.prototype.scrollTo = scrollTo as unknown as typeof Element.prototype.scrollTo;
  vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener() {}, removeEventListener() {} }));
  // The result starts far below the top of the thread.
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
    return { top: this.classList.contains("result") ? 900 : 0, height: 600, bottom: 600 } as DOMRect;
  });
});
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe("ChatPanel result scroll", () => {
  it("scrolls to and focuses the result when a run finishes", () => {
    const { rerender, container } = render(panel(running));
    scrollTo.mockClear();
    rerender(panel({ ...running, phase: "done" }));
    act(() => { vi.advanceTimersByTime(200); });
    expect(scrollTo).toHaveBeenCalledWith(expect.objectContaining({ behavior: "smooth", top: 884 }));
    expect(document.activeElement).toBe(container.querySelector(".result"));
  });

  it("does nothing for a run that is already done on first render, or a failed run", () => {
    const { rerender, container } = render(panel({ ...running, phase: "done" }));
    scrollTo.mockClear();
    act(() => { vi.advanceTimersByTime(500); });
    rerender(panel({ ...running, phase: "failed" }));
    act(() => { vi.advanceTimersByTime(500); });
    expect(scrollTo).not.toHaveBeenCalledWith(expect.objectContaining({ top: 884 })); // only the streaming follow-bottom may scroll
    expect(document.activeElement).not.toBe(container.querySelector(".result"));
  });
});
