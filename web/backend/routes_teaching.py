"""Teaching extras: all-examinations table, senior average, jump-to events and trainer notes."""

from __future__ import annotations

import numpy as np
from fastapi import APIRouter, Request
from pydantic import BaseModel

from . import payloads
from .core import metrics

router = APIRouter(prefix="/api/teaching")


class Note(BaseModel):
    text: str


def _group_rows(table, column: str, title: str) -> list[dict]:
    means = metrics.group_means(table, column)
    counts = table.groupby(column).size()
    return [{"group": f"{title}: {name}", "count": int(counts[name]), **means.loc[name].to_dict()}
            for name in means.index]


@router.get("/table")
def get_table(request: Request, trim: bool = False):
    table = request.app.state.store.table(trim)
    return payloads.clean({
        "rows": table.to_dict(orient="records"),
        "groups": _group_rows(table, "level", "Experience") + _group_rows(table, "mode", "Mode"),
    })


@router.get("/reference")
def get_reference(request: Request, trim: bool = False):
    """Average of every measure over the senior clinicians (null if there are none)."""
    return payloads.clean(request.app.state.store.senior_average(trim))


@router.get("/exams/{exam_id}/events")
def get_events(request: Request, exam_id: str, trim: bool = False):
    """Teaching moments to jump to. time is null when it never happened."""
    store = request.app.state.store
    d = store.data(exam_id, trim)
    geometry = store.dataset.geometry
    s = d.proc.samples
    on = s["contact"].to_numpy()
    first = float(s["t"].to_numpy()[on][0]) if on.any() else None
    events = [{"label": "First touch", "time": first}]
    events += [{"label": f"Start of {geometry.breasts[p.breast].label.lower()}", "time": p.t_start}
               for p in d.proc.phases]
    for lump in geometry.lumps:
        wait = d.metrics[f"lump{lump.lump_id}_first_s"]
        never = first is None or np.isnan(wait)
        events.append({"label": f"First contact with lump {lump.lump_id}", "time": None if never else first + wait})
    for e in store.transcript(exam_id, trim):
        events.append({"label": f"Said: {e['label'].lower()}" + (f" ({e['where']})" if e["where"] else ""),
                       "time": e["time"]})
    return payloads.clean(events)


@router.get("/notes/{exam_id}")
def get_note(request: Request, exam_id: str):
    return {"text": request.app.state.store.notes.get(exam_id, "")}


@router.put("/notes/{exam_id}")
def put_note(request: Request, exam_id: str, note: Note):
    request.app.state.store.set_note(exam_id, note.text)
    return {"ok": True}
