/** A tick box with its label. */
export default function Check({ label, checked, onChange, disabled = false, title }: {
  label: string; checked: boolean; onChange: (on: boolean) => void; disabled?: boolean; title?: string;
}) {
  return (
    <label className={`check${disabled ? " disabled" : ""}`} title={title}>
      <input type="checkbox" checked={checked && !disabled} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
  );
}
