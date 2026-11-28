import type { Dataset, Surface } from "../../lib/api";

/** Another tab asked this one to show something (e.g. "Open its report"); `n` changes on every request. */
export interface TabRequest { id?: string; ids?: string[]; n: number }

export type TabKey = "review" | "view3d" | "paths" | "planner" | "compare" | "report" | "analysis" | "table";

/** What every tab gets from the shell. Tabs stay mounted when hidden, and only fetch while `active`. */
export interface TabProps {
  active: boolean;
  dataset: Dataset;
  surface: Surface | null;
  trim: boolean;
  request?: TabRequest;
  go: (tab: TabKey, request?: Omit<TabRequest, "n">) => void;
}
