// The page shell: toolbar for opening data, and one tab per view.

import { api, Dataset } from "./api";
import { checkbox, el, guard, showMessage } from "./dom";
import { state } from "./state";
import "./style.css";

export interface View {
  title: string;
  el: HTMLElement;
  /** New data was loaded (or the trim option changed). */
  onData(): void | Promise<void>;
  /** The tab was just opened. */
  onShow?(): void | Promise<void>;
}

export class App {
  private tabs = el("nav", { class: "tabs" });
  private status = el("footer", {}, "Loading…");
  private current: View | null = null;
  private version = el("select", { title: "Raw data: as recorded, cleaned by the app.\n"
    + "High force filtered: the customer's copy with force spikes removed.\n"
    + "Moving average: the customer's copy with position and force smoothed." });

  constructor(private views: View[], edition: string) {
    const files = el("input", { type: "file", multiple: true, accept: ".csv,.json,.npz", hidden: true });
    const folder = el("input", { type: "file", hidden: true });
    folder.setAttribute("webkitdirectory", "");
    for (const input of [files, folder]) {
      input.addEventListener("change", () => {
        const chosen = [...(input.files ?? [])];
        input.value = "";
        if (chosen.length) guard(async () => this.load(await api.upload(chosen, this.version.value || "raw")));
      });
    }
    const toolbar = el("header", {},
      el("strong", { class: "brand" }, "Palpation Review"),
      edition === "team" ? el("span", { class: "badge" }, "team edition") : null,
      el("button", { onclick: () => guard(async () => this.load(await api.openStudy(this.version.value || "raw"))) }, "Open study data"),
      el("button", { onclick: () => folder.click() }, "Open folder…"),
      el("button", { onclick: () => files.click() }, "Open file(s)…"),
      el("label", {}, "Version: ", this.version),
      checkbox("Trim waiting time at start and end", false, (on) => state.setTrim(on)),
      files, folder);

    const main = el("main");
    for (const view of views) {
      view.el.classList.add("view");
      view.el.hidden = true;
      main.append(view.el);
      this.tabs.append(el("button", { onclick: () => this.show(view) }, view.title));
    }
    this.version.addEventListener("change", () => guard(async () => this.load(await api.changeVersion(this.version.value))));
    document.getElementById("app")!.append(toolbar, this.tabs, main, this.status);
    state.onChange(() => guard(async () => {
      this.views.forEach((v) => v.el.classList.add("stale"));
      await this.refresh(this.current);
    }));
    this.show(views[0]);
  }

  /** Only the tab on screen is refreshed straight away; the others catch up when opened. */
  private async refresh(view: View | null): Promise<void> {
    if (!view || !state.dataset || !view.el.classList.contains("stale")) return;
    view.el.classList.remove("stale");
    await view.onData();
  }

  show(view: View): void {
    this.current = view;
    this.views.forEach((v, i) => {
      v.el.hidden = v !== view;
      this.tabs.children[i].classList.toggle("active", v === view);
    });
    guard(async () => { await this.refresh(view); await view.onShow?.(); });
  }

  async load(dataset: Dataset): Promise<void> {
    await state.setDataset(dataset);
    this.version.replaceChildren(...dataset.versions.map((v) =>
      el("option", { value: v.key, disabled: !v.available, selected: v.key === dataset.version }, v.label)));
    const label = dataset.versions.find((v) => v.key === dataset.version)?.label.toLowerCase() ?? dataset.version;
    const pads = dataset.exams.filter((e) => e.hasPad).length;
    this.status.textContent = `${dataset.exams.length} examination(s) loaded (${label}, ${pads} with pressure-pad data)`;
    if (dataset.problems.length) {
      showMessage(`${dataset.problems.length} file(s) could not be used and were skipped.`, dataset.problems.slice(0, 5).join("\n\n"));
    }
  }

  /** On start: carry on with whatever the server already has loaded, otherwise the study data. */
  async start(): Promise<void> {
    const dataset = (await api.status()).loaded ? await api.dataset() : await api.openStudy();
    await this.load(dataset);
  }
}
