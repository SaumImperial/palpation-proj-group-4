import { useEffect, useState } from "react";
import { dismissNotice, Notice, onNotices } from "../../lib/log";

/** Errors and warnings in plain words, at the top of the page. The details are in the browser console. */
export default function ErrorBanner() {
  const [notices, setNotices] = useState<Notice[]>([]);
  useEffect(() => onNotices(setNotices), []);
  if (!notices.length) return null;
  return (
    <div className="banners" role="alert">
      {notices.map((n) => (
        <div key={n.id} className={`banner ${n.kind}`}>
          <span><b>{n.message}</b>{n.hint ? ` ${n.hint}` : ""}</span>
          <button className="icon" title="Dismiss" onClick={() => dismissNotice(n.id)}>×</button>
        </div>
      ))}
    </div>
  );
}
