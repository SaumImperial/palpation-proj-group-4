// Turning numbers into text, and saving a table as CSV.

import { MetricInfo } from "./api";

export function clockText(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
}

export function formatValue(value: number | null | undefined, info: MetricInfo, signed = false): string {
  if (value == null || Number.isNaN(value)) return info.key.endsWith("_first_s") && !signed ? "never" : "–";
  const text = (signed && value >= 0 ? "+" : "") + value.toFixed(info.decimals);
  return info.unit === "%" || info.unit === "s" ? `${text} ${info.unit}` : text;
}

export function median(values: number[]): number | null {
  if (!values.length) return null;
  const s = [...values].sort((a, b) => a - b), mid = s.length / 2;
  return s.length % 2 ? s[Math.floor(mid)] : (s[mid - 1] + s[mid]) / 2;
}

/** Download rows as a CSV file. */
export function downloadCsv(name: string, header: string[], rows: (string | number | null | undefined)[][]): void {
  const cell = (v: string | number | null | undefined) => {
    const text = v == null ? "" : String(v);
    return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  const lines = [header.map(cell).join(","), ...rows.map((r) => r.map(cell).join(","))];
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/csv" }));
  link.download = name;
  link.click();
  URL.revokeObjectURL(link.href);
}
