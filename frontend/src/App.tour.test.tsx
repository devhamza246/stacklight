import { act, cleanup } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { shouldAutoStartTour } from "./lib/tourAuto";

describe("shouldAutoStartTour", () => {
  beforeEach(() => localStorage.clear());
  afterEach(() => { cleanup(); vi.restoreAllMocks(); });
  it("is true for a first visit", () => expect(shouldAutoStartTour()).toBe(true));
  it("is false once the tour was seen", () => {
    localStorage.setItem("stacklight-tour-seen", "1");
    expect(shouldAutoStartTour()).toBe(false);
  });
  it("is true when storage is blocked", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("blocked"); });
    expect(shouldAutoStartTour()).toBe(true);
  });
});

import { scheduleAutoTour } from "./lib/tourAuto";
describe("scheduleAutoTour", () => {
  beforeEach(() => { localStorage.clear(); vi.useFakeTimers(); });
  afterEach(() => vi.useRealTimers());
  it("starts after the delay for a new visitor", () => {
    const start = vi.fn();
    scheduleAutoTour(start, 1000);
    act(() => { vi.advanceTimersByTime(1000); });
    expect(start).toHaveBeenCalledTimes(1);
  });
  it("does not start if the visitor already interacted", () => {
    const start = vi.fn();
    scheduleAutoTour(start, 1000);
    document.body.dispatchEvent(new Event("pointerdown", { bubbles: true }));
    act(() => { vi.advanceTimersByTime(1000); });
    expect(start).not.toHaveBeenCalled();
  });
  it("does not start for a returning visitor", () => {
    localStorage.setItem("stacklight-tour-seen", "1");
    const start = vi.fn();
    scheduleAutoTour(start, 1000);
    act(() => { vi.advanceTimersByTime(1000); });
    expect(start).not.toHaveBeenCalled();
  });
});
