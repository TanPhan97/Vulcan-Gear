/// <reference types="vite/client" />
import { afterEach, describe, expect, it } from "vitest";
import { KEYS } from "./Dialogs";
import { setLangValue, t, tr, trError, VI } from "./i18n";
import { BACKUP } from "./i18n/backup";
import { SERVER } from "./i18n/server";
import { THEMES } from "./theme";

const SOURCES = import.meta.glob(["./**/*.ts", "./**/*.tsx", "!./**/*.test.ts"], { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const PYTHON = Object.values(import.meta.glob("../../backend/src/vulcan_gear/*.py", { query: "?raw", import: "default", eager: true }) as Record<string, string>).join("\n");
const CSS = Object.values(import.meta.glob("./styles.css", { query: "?raw", import: "default", eager: true }))[0] as string;

const text = (s: string) => JSON.parse(`"${s}"`) as string;
const found = (src: string, re: RegExp) => [...src.matchAll(re)].map((m) => text(m[1]));
const S = '"((?:[^"\\\\]|\\\\.)*)"';
const missing = (keys: string[]) => [...new Set(keys)].filter((k) => !(k in VI));

afterEach(() => setLangValue("vi"));

describe("i18n", () => {
  it("every literal t() key has a Vietnamese translation", () => {
    const keys = Object.values(SOURCES).flatMap((src) => found(src, new RegExp(`\\bt\\(\\s*${S}\\s*[,)]`, "g")));
    expect(new Set(keys).size).toBeGreaterThan(100);
    expect(missing(keys)).toEqual([]);
  });

  it("every text that is chosen at run time has one too", () => {
    const inputs = found(SOURCES["./Inputs.tsx"], new RegExp(`(?:label|title|hint)="((?:[^"\\\\]|\\\\.)*)"`, "g")).filter((k) => /^[A-Z][a-z]/.test(k));
    const kinds = [...found(SOURCES["./kinds.ts"], new RegExp(`[[,]\\s*${S}(?=[,\\]])`, "g")), "Shaded with edges", "Shaded", "Hidden lines removed", "Wireframe"];
    expect(kinds).toContain("Worm wheel");
    expect(missing(kinds)).toEqual([]);
    const rows = found(SOURCES["./Results.tsx"], new RegExp(`\\[\\s*"\\w+",\\s*${S}`, "g"));
    expect(rows.length).toBeGreaterThan(15);
    const open = found(SOURCES["./Results.tsx"], new RegExp(`(?:belt|spline): ${S}`, "g"));
    const flanges = found(SOURCES["./Inputs.tsx"], new RegExp(`\\["(?:none|both|front|back)", ${S}\\]`, "g"));
    expect([open.length, flanges.length > 3]).toEqual([2, true]);
    const views = ["Front", "Back", "Left", "Right", "Top", "Bottom", "Isometric"];
    expect(missing([...inputs, ...rows, ...open, ...flanges, ...views, ...KEYS.flat().filter((k) => !/^(Ctrl \+|↑|(?:P|F1)$)/.test(k))])).toEqual([]);
  });

  it("every message of the Python side has one", () => {
    const raised = found(PYTHON, new RegExp(`(?:GearError|SolidWorksError)\\(\\s*${S}`, "g"));
    const issues = found(PYTHON, new RegExp(`\\("(?:warn|error)", ${S}\\)`, "g"));
    const steps = found(PYTHON, new RegExp(`(?:report|\\bp\\.(?:boss|cut|twisted_cut|along|around|chamfer|plane|mirror|revolve|loft_cut))\\(\\s*${S}`, "g"));
    expect([raised.length > 25, issues.length, steps.length > 10]).toEqual([true, 24, true]);
    expect(missing([...raised, ...issues, ...steps])).toEqual([]);
  });

  it("no text of the Python side is translated that is not there any more", () => {
    // Python joins literals over line ends
    const code = PYTHON.replace(/"\s*\n\s*"/g, "").replaceAll('\\"', '"');
    expect(Object.keys(SERVER).filter((k) => !code.includes(k))).toEqual([]);
  });

  it("keeps the placeholders in the translation", () => {
    const holes = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join();
    expect(Object.entries(VI).filter(([k, v]) => holes(k) !== holes(v))).toEqual([]);
  });

  it("translates the step in a message", () => {
    const m = { text: "Gear {n}: {step}", vars: { n: 1, step: "Tooth space" } };
    expect(tr(m)).toBe("Bánh 1: Rãnh răng");
    setLangValue("en");
    expect(tr(m)).toBe("Gear 1: Tooth space");
    expect(t("Saved: {path}", { path: "A {n}" })).toBe("Saved: A {n}");
  });

  it("the texts of src/backup are the ones of the other Vulcan apps", () => {
    expect(Object.keys(BACKUP).filter((k) => VI[k] !== BACKUP[k])).toEqual([]);
  });
});

describe("theme", () => {
  it("styles.css :root dark defaults match THEMES.dark", () => {
    const root = CSS.slice(CSS.indexOf(":root {"), CSS.indexOf("}", CSS.indexOf(":root {")));
    for (const [k, v] of Object.entries(THEMES.dark)) {
      expect(root.match(new RegExp(`--${k.replaceAll("_", "-")}:\\s*(#[0-9a-fA-F]{6})`))?.[1].toLowerCase(), k).toBe(v.toLowerCase());
    }
  });
  it("light and dark define the same tokens", () => {
    expect(Object.keys(THEMES.light).sort()).toEqual(Object.keys(THEMES.dark).sort());
  });
});

it("errors with a name in them are translated", () => {
  setLangValue("vi");
  expect(trError("Cannot write a.pdf: it is open in another program or write-protected")).toContain("Không ghi được a.pdf");
  expect(trError("The folder D:\\x (1) does not exist")).toBe("Thư mục D:\\x (1) không tồn tại");
  expect(trError("Something else")).toBe("Something else");
});
