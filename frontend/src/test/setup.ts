import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach } from "vitest";

// The spotlight tour opens by itself on a first visit; tests start as a returning visitor unless they clear this.
beforeEach(() => { try { localStorage.setItem("stacklight-tour-seen", "1"); } catch { /* ignore */ } });
afterEach(() => cleanup());
