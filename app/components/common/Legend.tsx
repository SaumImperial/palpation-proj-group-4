import type { Dataset } from "../../lib/api";
import Est, { estimatesByKey } from "./Estimate";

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
      <span className="sep">pressure<Est estimates={estimatesByKey(dataset, ["pressure_bands", "contact_force"])} />:</span>
      {item(s.levelColours.light, "light")}
      {item(s.levelColours.medium, "medium")}
      {item(s.levelColours.deep, "deep")}
      <span className="sep" />
      {item("#238b45", "examined", true)}
      {item(s.missedColour, "missed", true)}
      {estimatesByKey(dataset, ["breasts", "finger_radius"]).length > 0 && (
        <span>breast outlines and coverage<Est estimates={estimatesByKey(dataset, ["breasts", "finger_radius"])} /></span>
      )}
    </div>
  );
}
