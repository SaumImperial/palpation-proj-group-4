import { useEffect, useState } from "react";
import type { Exam } from "../../lib/api";
import { guard } from "../../lib/log";
import { state } from "../../lib/state";

/** Load several examinations (cached in state), only while `active`. */
export function useExams(ids: string[], active: boolean, revision: unknown): Exam[] | null {
  const [exams, setExams] = useState<Exam[] | null>(null);
  const key = ids.join(",");
  useEffect(() => {
    if (!active) return;
    let current = true;
    guard(async () => { const e = await Promise.all(ids.map((id) => state.exam(id))); if (current) setExams(e); });
    return () => { current = false; };
  }, [key, active, revision]);  // eslint-disable-line react-hooks/exhaustive-deps
  return exams && exams.length === ids.length ? exams : null;
}
