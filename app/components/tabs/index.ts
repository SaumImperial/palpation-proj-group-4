// The tabs. Each is a React component that gets TabProps from the shell. Tabs are grouped: the top row
// shows the groups, and a group with more than one tab shows them as sub-tabs in a second row.

import type { ComponentType } from "react";
import AnalysisTab from "./AnalysisTab";
import CompareTab from "./CompareTab";
import ExamsTab from "./ExamsTab";
import PathsTab from "./PathsTab";
import PlannerTab from "./PlannerTab";
import ReportTab from "./ReportTab";
import ReviewTab from "./ReviewTab";
import type { TabKey, TabProps } from "./types";
import View3DTab from "./View3DTab";

export interface Tab { key: TabKey; title: string; Component: ComponentType<TabProps> }
export interface TabGroup { key: string; title: string; tabs: Tab[] }

export const GROUPS: TabGroup[] = [
  { key: "visualization", title: "Visualization", tabs: [
    { key: "review", title: "2D view", Component: ReviewTab },
    { key: "view3d", title: "3D view", Component: View3DTab },
    { key: "compare", title: "Compare", Component: CompareTab },
  ] },
  { key: "analysis", title: "Analysis", tabs: [
    { key: "analysis", title: "Overview", Component: AnalysisTab },
    { key: "paths", title: "Paths", Component: PathsTab },
    { key: "planner", title: "Route planner", Component: PlannerTab },
    { key: "report", title: "Report", Component: ReportTab },
  ] },
  { key: "table", title: "All examinations", tabs: [{ key: "table", title: "All examinations", Component: ExamsTab }] },
];

/** Every tab, in order. */
export const TABS: Tab[] = GROUPS.flatMap((g) => g.tabs);

/** The group a tab belongs to. */
export const groupOf = (key: TabKey): TabGroup => GROUPS.find((g) => g.tabs.some((t) => t.key === key))!;
