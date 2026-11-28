// The tabs, in order. Each is a React component that gets TabProps from the shell.

import type { ComponentType } from "react";
import AnalysisTab from "./AnalysisTab";
import CompareTab from "./CompareTab";
import ExamsTab from "./ExamsTab";
import PlannerTab from "./PlannerTab";
import ReportTab from "./ReportTab";
import ReviewTab from "./ReviewTab";
import type { TabKey, TabProps } from "./types";
import View3DTab from "./View3DTab";

export const TABS: { key: TabKey; title: string; Component: ComponentType<TabProps> }[] = [
  { key: "review", title: "Review", Component: ReviewTab },
  { key: "view3d", title: "3D view", Component: View3DTab },
  { key: "compare", title: "Compare", Component: CompareTab },
  { key: "report", title: "Report", Component: ReportTab },
  { key: "analysis", title: "Analysis", Component: AnalysisTab },
  { key: "planner", title: "Route planner", Component: PlannerTab },
  { key: "table", title: "All examinations", Component: ExamsTab },
];
