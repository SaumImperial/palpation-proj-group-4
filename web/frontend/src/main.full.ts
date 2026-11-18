// Full edition: everything, including the teaching views.

import { api } from "./api";
import { App } from "./app";
import { guard } from "./dom";
import { state } from "./state";
import { CompareView } from "./teaching/compare";
import { reviewExtras } from "./teaching/reviewExtras";
import { TableView } from "./teaching/table";
import { ReviewView } from "./views/review";
import { SummaryView } from "./views/summary";
import { View3D } from "./views/view3d";

const review = new ReviewView(reviewExtras);
const compare = new CompareView();
const summary = new SummaryView(() => api.reference(state.trim));
const table = new TableView(
  (a, b) => { compare.openPair(a, b); app.show(compare); },
  (id) => { app.show(review); review.showExam(id); });
const app = new App([review, compare, summary, table, new View3D()], "full");
guard(() => app.start());
