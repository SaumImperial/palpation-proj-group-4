// Builds the page: every view and the toolbar.

import { App } from "./app";
import { guard } from "./dom";
import { CompareView } from "./teaching/compare";
import { reviewExtras } from "./teaching/reviewExtras";
import { TableView } from "./teaching/table";
import { AnalysisView } from "./views/analysis";
import { ReviewView } from "./views/review";
import { SummaryView } from "./views/summary";
import { View3D } from "./views/view3d";

const review = new ReviewView(reviewExtras);
const compare = new CompareView();
const summary = new SummaryView();
const analysis = new AnalysisView((id) => { app.show(summary); summary.showExam(id); });
const table = new TableView(
  (ids) => { compare.openSet(ids); app.show(compare); },
  (id) => { app.show(review); review.showExam(id); });
const app = new App([review, compare, summary, analysis, table, new View3D()]);
guard(() => app.start());
