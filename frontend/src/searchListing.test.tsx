import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import html from "../index.html?raw";
import { App } from "./App";
import { ThemeProvider } from "./state/ThemeProvider";
import { FakeEventSource } from "./test/fakeEventSource";

// index.html is what search engines get before any script runs.
const page = new DOMParser().parseFromString(html, "text/html");
const PORTFOLIO = "https://hamzacodes.dev";

beforeEach(() => FakeEventSource.install());
afterEach(() => vi.unstubAllGlobals());

it("the served title says what Stacklight does and fits in a search result", () => {
  expect(page.title).toMatch(/^Stacklight: .*documents/);
  expect(page.title.length).toBeLessThanOrEqual(60);
});

it("the served description is short enough not to be cut off", () => {
  const text = page.querySelector('meta[name="description"]')?.getAttribute("content") ?? "";
  expect(text).toMatch(/documents/);
  expect(text.length).toBeGreaterThan(70);
  expect(text.length).toBeLessThanOrEqual(160);
});

it("the served HTML names the page's one address", () => {
  expect(page.querySelector('link[rel="canonical"]')?.getAttribute("href")).toBe("https://stacklight.hamzacodes.dev/");
});

it("the served HTML links to the portfolio without running scripts", () => {
  // Scripting is off in DOMParser documents, so <noscript> content is parsed as elements.
  expect(page.querySelector(`body a[href="${PORTFOLIO}"]`)?.textContent).toBe("Hamza Hameed");
});

it("the first screen shows a link to the portfolio", () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response("[]", { headers: { "Content-Type": "application/json" } })));
  render(<ThemeProvider><App /></ThemeProvider>);
  expect(screen.getByRole("link", { name: "Hamza Hameed" })).toHaveAttribute("href", PORTFOLIO);
});
