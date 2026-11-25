// What is loaded right now, shared by every tab, with fetched examinations cached.
// React components read it through useAppData(), which re-renders them when data or trim change.

import { useSyncExternalStore } from "react";
import { api, Dataset, Exam, Surface, TableData } from "./api";

type Listener = () => void;

class AppState {
  dataset: Dataset | null = null;
  surface: Surface | null = null;
  trim = false;
  private exams = new Map<string, Promise<Exam>>();
  private pads = new Map<string, Promise<Uint8Array>>();
  private listeners: Listener[] = [];
  /** Goes up by one whenever the data or the trim option changes. */
  revision = 0;
  private tables = new Map<boolean, Promise<TableData>>();

  /** Be told when new data is loaded or the trim option changes. Returns the unsubscribe function. */
  onChange = (listener: Listener): (() => void) => {
    this.listeners.push(listener);
    return () => { this.listeners = this.listeners.filter((l) => l !== listener); };
  };

  private changed(): void {
    this.revision++;
    this.listeners.forEach((l) => l());
  }

  async setDataset(dataset: Dataset): Promise<void> {
    this.dataset = dataset;
    this.surface = await api.surface();
    this.exams.clear();
    this.pads.clear();
    this.tables.clear();
    this.changed();
  }

  setTrim(trim: boolean): void {
    if (trim === this.trim) return;
    this.trim = trim;
    this.exams.clear();
    this.pads.clear();
    this.tables.clear();
    this.changed();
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

/** The loaded dataset, the shaded surface and the trim option; re-renders the component when they change. */
export function useAppData(): { dataset: Dataset | null; surface: Surface | null; trim: boolean; revision: number } {
  const revision = useSyncExternalStore(state.onChange, () => state.revision, () => 0);
  return { dataset: state.dataset, surface: state.surface, trim: state.trim, revision };
}
