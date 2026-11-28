import { useEffect, useState } from "react";
import type { Exam } from "../../lib/api";
import { guard } from "../../lib/log";
import { state } from "../../lib/state";

/** Load several examinations (cached in state), only while `active`. The ones already loaded are returned
 *  straight away, in the order of `ids`, so a grid of many fills in tile by tile; null until the first arrives. */
export function useExams(ids: string[], active: boolean, revision: unknown): Exam[] | null {
  const [loaded, setLoaded] = useState<Record<string, Exam>>({});
  const key = ids.join(",");
  useEffect(() => { setLoaded({}); }, [revision]);
  useEffect(() => {
    if (!active) return;
    let current = true;
    guard(async () => {
      await Promise.all(ids.map(async (id) => {
        const e = await state.exam(id);
        if (current) setLoaded((old) => (old[id] === e ? old : { ...old, [id]: e }));
      }));
    });
    return () => { current = false; };
  }, [key, active, revision]);  // eslint-disable-line react-hooks/exhaustive-deps
  const exams = ids.map((id) => loaded[id]).filter((e): e is Exam => !!e);
  return exams.length ? exams : null;
}
