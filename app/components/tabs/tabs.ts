// The tabs, in order. Each tab's content is a View (app/lib/view.ts) that the shell mounts.
// Cross-tab links (e.g. "Open its report") call `show` to switch tab.

import { AnalysisView } from "../../lib/views/analysis";
import { CompareView } from "../../lib/views/compare";
import { ReviewView } from "../../lib/views/review";
import { reviewExtras } from "../../lib/views/reviewExtras";
import { SummaryView } from "../../lib/views/summary";
import { TableView } from "../../lib/views/table";
import type { View } from "../../lib/view";

export interface TabDef {
  key: string;
  title: string;
  view?: View;          // plain-DOM view mounted by the shell
  react?: "view3d";     // or a React tab rendered by the shell
}

let built: TabDef[] | null = null;
let showTab: (key: string) => void = () => {};

/**
 * The tabs, built once per page load. Kept outside React so that development mode's double
 * rendering does not create every view (and its keyboard shortcuts) twice.
 */
export function getTabs(show: (key: string) => void): TabDef[] {
  showTab = show;
  built ??= buildTabs((key) => showTab(key));
  return built;
}

function buildTabs(show: (key: string) => void): TabDef[] {
  const review = new ReviewView(reviewExtras);
  const compare = new CompareView();
  const summary = new SummaryView();
  const analysis = new AnalysisView((id) => { show("report"); summary.showExam(id); });
  const table = new TableView(
    (ids) => { compare.openSet(ids); show("compare"); },
    (id) => { show("review"); review.showExam(id); });
  return [
    { key: "review", title: "Review", view: review },
    { key: "view3d", title: "3D view", react: "view3d" },
    { key: "compare", title: "Compare", view: compare },
    { key: "report", title: "Report", view: summary },
    { key: "analysis", title: "Analysis", view: analysis },
    { key: "table", title: "All examinations", view: table },
  ];
}
