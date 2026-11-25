// What every tab's content implements. The shell (components/shell/AppShell.tsx) mounts `el`
// in the tab, calls onData() when new data is loaded or the trim option changes, and onShow()
// when the tab is opened. Only the tab on screen is refreshed straight away; the others catch up when opened.

export interface View {
  title: string;
  el: HTMLElement;
  /** New data was loaded (or the trim option changed). */
  onData(): void | Promise<void>;
  /** The tab was just opened. */
  onShow?(): void | Promise<void>;
}
