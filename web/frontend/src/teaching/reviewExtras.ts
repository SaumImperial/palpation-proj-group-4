// Teaching extras for the review tab: jump to a teaching moment, a senior's
// reference path, and trainer notes. Not loaded in the team edition.

import { api } from "../api";
import { clockText, el, fillSelect, guard } from "../dom";
import { state } from "../state";
import { ReviewExtras, ReviewView } from "../views/review";

export function reviewExtras(view: ReviewView): ReviewExtras {
  const jump = el("select", { title: "Move playback to a teaching moment" });
  const ghost = el("select", { title: "Draw a senior clinician's path as a faint dashed line for comparison" });
  const notes = el("textarea", { placeholder: "Trainer notes for this examination. Saved automatically and printed on the report." });
  const saved = el("span", { class: "hint" });
  let noteFor = "";
  let timer = 0;

  jump.addEventListener("change", () => {
    if (jump.value !== "") view.clock.seek(Math.max(Number(jump.value) - 1, 0));   // a moment early, to see the approach
    jump.value = "";
  });
  ghost.addEventListener("change", () => guard(async () => {
    view.pane.setGhost(ghost.value ? await state.exam(ghost.value) : null);
  }));
  const save = () => {
    clearTimeout(timer);
    const id = noteFor, text = notes.value;
    if (id) guard(async () => { await api.saveNote(id, text); saved.textContent = "Saved"; });
  };
  notes.addEventListener("input", () => { saved.textContent = ""; clearTimeout(timer); timer = window.setTimeout(save, 700); });
  notes.addEventListener("blur", save);

  return {
    toolbar: [jump, el("label", {}, "Reference path: ", ghost)],
    side: [el("h4", {}, "Trainer notes ", saved), notes],
    onData() {
      const seniors = state.dataset!.exams.filter((e) => e.level === "senior");
      fillSelect(ghost, [{ value: "", label: "None" }, ...seniors.map((e) => ({ value: e.id, label: e.id }))]);
    },
    async onExam(exam) {
      const [events, note] = await Promise.all([api.events(exam.id, state.trim), api.note(exam.id)]);
      jump.replaceChildren(el("option", { value: "" }, "Jump to…"), ...events.map((e) =>
        el("option", { value: e.time == null ? "" : String(e.time), disabled: e.time == null },
          `${e.label} (${e.time == null ? "never" : clockText(e.time)})`)));
      noteFor = exam.id;
      notes.value = note.text;
      saved.textContent = "";
      view.pane.setGhost(ghost.value ? await state.exam(ghost.value) : null);
    },
  };
}
