// What is loaded right now, shared by every view.

import { api, Dataset, Exam, Surface, TableData } from "./api";

type Listener = () => void;

class AppState {
  dataset: Dataset | null = null;
  surface: Surface | null = null;
  trim = false;
  private exams = new Map<string, Promise<Exam>>();
  private pads = new Map<string, Promise<Uint8Array>>();
  private listeners: Listener[] = [];
  private tables = new Map<boolean, Promise<TableData>>();

  /** Views call this to be told when new data is loaded or the trim option changes. */
  onChange(listener: Listener): void { this.listeners.push(listener); }

  async setDataset(dataset: Dataset): Promise<void> {
    this.dataset = dataset;
    this.surface = await api.surface();
    this.exams.clear();
    this.pads.clear();
    this.tables.clear();
    this.listeners.forEach((l) => l());
  }

  setTrim(trim: boolean): void {
    if (trim === this.trim) return;
    this.trim = trim;
    this.exams.clear();
    this.pads.clear();
    this.listeners.forEach((l) => l());
  }

  /** One examination with samples and metrics; fetched once, then remembered. */
  exam(id: string): Promise<Exam> {
    const key = `${id}|${this.trim}`;
    let found = this.exams.get(key);
    if (!found) {
      found = api.exam(id, this.trim);
      found.catch(() => this.exams.delete(key));
      this.exams.set(key, found);
    }
    return found;
  }

  /** Pressure-pad frames for one examination. Only the last two are kept because they are large. */
  padFrames(id: string): Promise<Uint8Array> {
    const key = `${id}|${this.trim}`;
    let found = this.pads.get(key);
    if (!found) {
      found = api.padFrames(id, this.trim);
      found.catch(() => this.pads.delete(key));
      if (this.pads.size >= 2) this.pads.delete(this.pads.keys().next().value!);
      this.pads.set(key, found);
    }
    return found;
  }

  /** Every examination's measures, for ranks and group charts. */
  table(): Promise<TableData> {
    let found = this.tables.get(this.trim);
    if (!found) {
      found = api.table(this.trim);
      found.catch(() => this.tables.delete(this.trim));
      this.tables.set(this.trim, found);
    }
    return found;
  }

  get settings() { return this.dataset!.settings; }
}

export const state = new AppState();
