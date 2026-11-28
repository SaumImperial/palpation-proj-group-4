"""Route planner: plan a search route for any patient's breast sizes and positions, and train the route model."""

from __future__ import annotations

import numpy as np
from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from .. import payloads
from ..analysis import metrics, pathing
from ..data.models import Geometry
from ..errors import DataError
from ..ml import route_model
from .common import store_of

router = APIRouter(prefix="/planner")


class BreastIn(BaseModel):
    centre_x: float
    centre_z: float
    radius: float = Field(gt=10, lt=200)


class PlanIn(BaseModel):
    breasts: dict[str, BreastIn]
    method: str = "model"                    # model, ideal or learned
    order: list[str] | None = None


class StrokeIn(BaseModel):
    x: list[float]
    z: list[float]


class DrawnIn(BaseModel):
    breasts: dict[str, BreastIn]
    strokes: list[StrokeIn]


MAX_DRAWN_POINTS = 20000
_model_routes: dict = {}                     # the model's route per patient, so redrawing doesn't replan it


def _geometry(body: PlanIn | DrawnIn) -> Geometry:
    if set(body.breasts) != {"negZ", "posZ"}:
        raise DataError("Both breasts are needed.", "Give a centre and radius for the right (negZ) and left (posZ) breast.")
    return Geometry.from_dict({"breasts": {k: b.model_dump() for k, b in body.breasts.items()}, "lumps": []})


@router.get("/model")
def get_model(request: Request):
    """What the route model was trained on and how well it did. trained = false before the first training."""
    m = store_of(request).route_model
    return payloads.clean({"trained": m is not None, **(m.report if m else {})})


@router.post("/train")
def post_train(request: Request):
    """Train the route model again on every loaded recording (about 15 seconds)."""
    m = store_of(request).train_route_model()
    return payloads.clean({"trained": True, **m.report})


@router.get("/study")
def get_study(request: Request):
    """The study model's breasts, as a starting point for a new patient."""
    g = store_of(request).require().geometry
    return {k: {"centre_x": b.centre_x, "centre_z": b.centre_z, "radius": b.radius} for k, b in g.breasts.items()}


@router.post("/plan")
def post_plan(request: Request, body: PlanIn):
    """A search route for this patient, from the trained model, the ideal strips, or the zone route."""
    store = store_of(request)
    geometry = _geometry(body)
    order = tuple(body.order) if body.order else tuple(sorted(geometry.breasts))
    grid = metrics.CoverageGrid(geometry)
    ideal = pathing.ideal_route(grid, geometry)
    if body.method == "ideal":
        keep = [i for k in order for i in np.flatnonzero(ideal.breast == k)]
        route = {"x": ideal.x[keep].tolist(), "z": ideal.z[keep].tolist(), "breast": ideal.breast[keep].tolist(),
                 "coverage_pct": 100.0, "travel_mm": ideal.length_mm, "steps": len(keep)}
    elif body.method == "learned":
        zones = [z for k in order for z in store.learned_route()["zones"] if z.split(":")[0] == k]
        xz = np.array([pathing.zone_centre(z, geometry) for z in zones]).reshape(-1, 2)
        breast = np.array([z.split(":")[0] for z in zones], dtype=object)
        route = {"x": xz[:, 0].tolist(), "z": xz[:, 1].tolist(), "breast": breast.tolist(), "zones": zones,
                 "travel_mm": pathing.Route(xz[:, 0], xz[:, 1], breast).length_mm, "steps": len(zones), "coverage_pct": None}
    elif body.method == "model":
        route = route_model.plan(store.trained_model(), geometry, order)
    else:
        raise DataError(f"'{body.method}' is not a planning method.", "Choose model, ideal or learned.")
    out = {**route, **payloads.route_xz(route["x"], route["z"], route["breast"]),
           "method": body.method, "idealMm": ideal.length_mm,
           "efficiencyPct": min(100.0, 100.0 * ideal.length_mm / route["travel_mm"])
           if route.get("travel_mm") and body.method != "learned" else None}
    out.pop("breast", None)
    return payloads.clean(out)


@router.post("/score")
def post_score(request: Request, body: DrawnIn):
    """Score a route drawn with the mouse: coverage, the Report's path measures, and how far it is from the
    ideal strips and from the trained model's route (if the model has been trained)."""
    geometry = _geometry(body)
    if any(len(st.x) != len(st.z) for st in body.strokes):
        raise DataError("A stroke has different numbers of x and z points.", "Send x and z of the same length.")
    if sum(len(st.x) for st in body.strokes) > MAX_DRAWN_POINTS:
        raise DataError("That drawing has too many points.", f"Keep it under {MAX_DRAWN_POINTS} points; clear it and draw again.")
    model = store_of(request).route_model
    compare = None
    if model is not None:
        key = (id(model), tuple(sorted((k, b.centre_x, b.centre_z, b.radius) for k, b in geometry.breasts.items())))
        if key not in _model_routes:
            _model_routes.clear()
            r = route_model.plan(model, geometry)
            _model_routes[key] = pathing.Route(np.asarray(r["x"], float), np.asarray(r["z"], float),
                                               np.asarray(r["breast"], dtype=object))
        compare = _model_routes[key]
    strokes = [(np.asarray(st.x, float), np.asarray(st.z, float)) for st in body.strokes]
    return payloads.clean(pathing.score_drawn(strokes, geometry, metrics.CoverageGrid(geometry), compare))
