import type { TabProps } from "./types";

/** Placeholder until Carla's 3D viewer (react-three-fiber) is moved across. */
export default function View3DTab(_: TabProps) {
  return (
    <section className="view">
      <div className="card centre-card">
        <h3>3D view</h3>
        <p className="hint">The 3D palpation viewer from the carla/prototype branch is the next step of the integration.</p>
      </div>
    </section>
  );
}
