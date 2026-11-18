// Team edition: the agreed features 1-4 only (load, process, visualise, analyse + report).
// Nothing from src/teaching/ is imported here, so that folder can be deleted from this edition.

import { App } from "./app";
import { guard } from "./dom";
import { ReviewView } from "./views/review";
import { SummaryView } from "./views/summary";
import { View3D } from "./views/view3d";

const app = new App([new ReviewView(), new SummaryView(), new View3D()], "team");
guard(() => app.start());
