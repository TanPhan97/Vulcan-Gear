import { t } from "./i18n";

/** "1,25" and "1.25" are the same; null when it is no number within the limits. */
export function parseNumber(text: string, min: number, max: number, integer = false): number | null {
  const s = text.trim().replace(",", ".");
  if (!/^[-+]?(\d+\.?\d*|\.\d+)$/.test(s)) return null;
  const v = Number(s);
  return v >= min && v <= max && (!integer || Number.isInteger(v)) ? v : null;
}

/** Without rounding noise: 25.4 / 8 shows as 3.175. */
export const formatNumber = (v: number) => String(Number(v.toFixed(5)));

export function clampText(min: number, max: number, integer = false): string {
  return integer ? t("A whole number from {min} to {max}", { min, max }) : t("A number from {min} to {max}", { min, max });
}
