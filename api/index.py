from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from . import payloads, store
from .errors import NotFoundError, PalpationError

app = FastAPI(docs_url="/api/py/docs", openapi_url="/api/py/openapi.json")


@app.exception_handler(PalpationError)
def show_error(request: Request, err: PalpationError):
    """Send our own errors to the front end as a message and a hint."""
    return JSONResponse(status_code=err.status, content={"message": err.message, "hint": err.hint})


@app.get("/api/py/helloFastApi")
def hello_fast_api():
    return {"message": "Hello from FastAPI"}


@app.get("/api/py/settings")
def get_settings():
    return payloads.settings()


@app.get("/api/py/dataset")
def get_dataset():
    """List of examinations plus where the breasts and lumps are."""
    return payloads.dataset(store.dataset())


@app.get("/api/py/surface")
def get_surface():
    """Height map used to draw the 3D model."""
    surface = store.dataset().surface
    if surface is None:
        raise NotFoundError("This data folder has no 3D surface file.",
                            "The viewer can still show the flat map.")
    return payloads.surface(surface)


@app.get("/api/py/exams/{exam_id}")
def get_exam(exam_id: str, trim: bool = False):
    """Cleaned samples for playback. trim=true cuts the waiting time at both ends."""
    return payloads.exam(store.exam(exam_id), store.processed(exam_id, trim))


@app.get("/api/py/exams/{exam_id}/pad")
def get_pad(exam_id: str, trim: bool = False):
    """Pressure pad maps for the whole exam: accumulated pressure, time in contact and peak."""
    return payloads.pad(store.pad(exam_id, trim))


@app.get("/api/py/exams/{exam_id}/pad/frames")
def get_pad_frames(exam_id: str, trim: bool = False):
    """Pad frames for playback as raw bytes: one byte per sensor, one frame per sample."""
    return Response(store.pad(exam_id, trim).frames.tobytes(), media_type="application/octet-stream")
