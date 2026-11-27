import type { Dataset } from "../../lib/api";

/** Key for the maps and pressure plot. */
export default function Legend({ dataset }: { dataset: Dataset }) {
  const s = dataset.settings;
  const item = (colour: string, text: string, square = false) => (
    <span key={text}><i className={square ? "square" : "dot"} style={{ background: colour }} />{text}</span>
  );
  return (
    <div className="legend">
      {item(s.handColours["1"], "left finger path")}
      {item(s.handColours["2"], "right finger path")}
      <span className="sep">pressure:</span>
      {item(s.levelColours.light, "light")}
      {item(s.levelColours.medium, "medium")}
      {item(s.levelColours.deep, "deep")}
      <span className="sep" />
      {item("#238b45", "examined", true)}
      {item(s.missedColour, "missed", true)}
    </div>
  );
}
