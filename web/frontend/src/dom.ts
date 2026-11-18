// Small helpers for building the page without a framework.

import { ApiError, MetricInfo } from "./api";

type Child = Node | string | null | undefined | false;

/** el("button", { class: "primary", onclick: fn }, "Play") */
export function el<K extends keyof HTMLElementTagNameMap>(
  tag: K, props: Record<string, unknown> = {}, ...children: Child[]): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = String(value);
    else if (key.startsWith("on") && typeof value === "function") node.addEventListener(key.slice(2), value as EventListener);
    else if (value !== false && value != null) (node as unknown as Record<string, unknown>)[key] = value;
  }
  for (const child of children) if (child) node.append(child);
  return node;
}

export function fillSelect(select: HTMLSelectElement, options: { value: string; label: string }[], keep?: string): void {
  select.replaceChildren(...options.map((o) => el("option", { value: o.value }, o.label)));
  if (keep && options.some((o) => o.value === keep)) select.value = keep;
}

export function checkbox(label: string, checked: boolean, onChange: (on: boolean) => void): HTMLLabelElement {
  const box = el("input", { type: "checkbox", checked, onchange: () => onChange(box.checked) });
  return el("label", { class: "check" }, box, label);
}

export function clockText(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
}

export function formatValue(value: number | null | undefined, info: MetricInfo, signed = false): string {
  if (value == null || Number.isNaN(value)) return info.key.endsWith("_first_s") && !signed ? "never" : "–";
  const text = (signed && value >= 0 ? "+" : "") + value.toFixed(info.decimals);
  return info.unit === "%" || info.unit === "s" ? `${text} ${info.unit}` : text;
}

/** Message box for errors: plain words and what to do, never technical details. */
export function showError(err: unknown): void {
  const known = err instanceof ApiError;
  if (!known) console.error(err);
  showMessage(known ? err.message : "Something unexpected went wrong.",
    known ? err.hint : "Reload the page. If it keeps happening, tell the team what you clicked.");
}

export function showMessage(title: string, detail = ""): void {
  const dialog = el("dialog", { class: "message" },
    el("h3", {}, title), el("p", {}, detail),
    el("button", { class: "primary", onclick: () => { dialog.close(); dialog.remove(); } }, "OK"));
  document.body.append(dialog);
  dialog.showModal();
}

/** Run an async handler; any failure becomes a message box. */
export function guard(fn: () => Promise<void> | void): void {
  Promise.resolve().then(fn).catch(showError);
}

/** Grey out a "Show lumps" box when the data does not say where the lumps are. */
export function lumpsAvailable(box: HTMLLabelElement, available: boolean): void {
  const input = box.querySelector("input")!;
  input.disabled = !available;
  if (!available) input.checked = false;
  box.title = available ? "" : "The study data does not say where the lumps are yet.";
  box.classList.toggle("disabled", !available);
}
