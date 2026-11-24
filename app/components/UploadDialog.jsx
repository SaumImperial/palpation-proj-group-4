import { useEffect, useRef, useState } from 'react';
import { uploadSession } from '../lib/api.js';

const today = () => new Date().toISOString().slice(0, 10);

export default function UploadDialog({ open, onClose, onUploaded }) {
  const ref = useRef(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [form, setForm] = useState({ participantId: '', role: 'student', experienceLevel: 'novice', date: today(), notes: '' });
  const [file, setFile] = useState(null);

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  async function submit(e) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setResult(null);
    try {
      const res = await uploadSession(file, form);
      setResult({ ok: true, text: `${res.status}: ${res.filename} (${res.n_bytes.toLocaleString('en-GB')} bytes) → ${res.id}. ${res.message || ''}` });
      if (onUploaded) onUploaded(res);
    } catch (err) {
      setResult({ ok: false, text: err.detail ? `${err.message}: ${err.detail}` : err.message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog className="upload" ref={ref} onClose={onClose} aria-labelledby="upload-title">
      <form onSubmit={submit}>
        <div className="dialog-head">
          <h2 id="upload-title">Upload a session</h2>
          <button type="button" className="btn small" onClick={onClose} aria-label="Close">
            ✕
          </button>
        </div>
        <div className="dialog-body">
          <div className="field">
            <label htmlFor="up-file">Raw recording (CSV)</label>
            <input id="up-file" type="file" accept=".csv,text/csv" required onChange={(e) => setFile(e.target.files[0] || null)} />
          </div>
          <div className="field-row">
            <div className="field">
              <label htmlFor="up-pid">Participant id</label>
              <input id="up-pid" required placeholder="P15" value={form.participantId} onChange={set('participantId')} />
            </div>
            <div className="field">
              <label htmlFor="up-date">Date</label>
              <input id="up-date" type="date" required value={form.date} onChange={set('date')} />
            </div>
          </div>
          <div className="field-row">
            <div className="field">
              <label htmlFor="up-role">Role</label>
              <select id="up-role" value={form.role} onChange={set('role')}>
                <option value="student">student</option>
                <option value="clinician">clinician</option>
                <option value="other">other</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="up-level">Experience level</label>
              <select id="up-level" value={form.experienceLevel} onChange={set('experienceLevel')}>
                <option value="novice">novice</option>
                <option value="intermediate">intermediate</option>
                <option value="expert">expert</option>
              </select>
            </div>
          </div>
          <div className="field">
            <label htmlFor="up-notes">Notes (optional)</label>
            <textarea id="up-notes" rows={2} value={form.notes} onChange={set('notes')} />
          </div>
          {result && (
            <div className={`result ${result.ok ? 'ok' : 'bad'}`} role="status">
              {result.text}
            </div>
          )}
        </div>
        <div className="dialog-foot">
          <button type="button" className="btn" onClick={onClose}>
            Close
          </button>
          <button type="submit" className="btn primary" disabled={busy || !file}>
            {busy ? 'Uploading…' : 'Upload'}
          </button>
        </div>
      </form>
    </dialog>
  );
}
