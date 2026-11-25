import type { Dataset } from "../../lib/api";

/** Drop-down of every loaded examination. */
export default function ExamSelect({ dataset, value, onChange, label = "Examination:" }: {
  dataset: Dataset; value: string; onChange: (id: string) => void; label?: string | null;
}) {
  const select = (
    <select className="exam-select" value={value} onChange={(e) => onChange(e.target.value)}>
      {dataset.exams.map((e) => <option key={e.id} value={e.id}>{e.title}</option>)}
    </select>
  );
  return label ? <label>{label} {select}</label> : select;
}

/** The id to show: keep the current one if it is still loaded, otherwise the first examination. */
export function keepOrFirst(dataset: Dataset | null, current: string): string {
  if (!dataset?.exams.length) return "";
  return dataset.exams.some((e) => e.id === current) ? current : dataset.exams[0].id;
}
