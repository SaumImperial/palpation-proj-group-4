"""Trainer notes, one per examination, saved beside the data (trainer_notes.json)."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from .common import store_of

router = APIRouter()


class Note(BaseModel):
    text: str


@router.get("/notes/{exam_id}")
def get_note(request: Request, exam_id: str):
    return {"text": store_of(request).notes.get(exam_id, "")}


@router.put("/notes/{exam_id}")
def put_note(request: Request, exam_id: str, note: Note):
    store_of(request).set_note(exam_id, note.text)
    return {"ok": True}
