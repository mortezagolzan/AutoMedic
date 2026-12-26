import { useEffect, useRef, useState } from "react";
import type { Scene } from "../../packages/contracts";
import scenes from "../../data/scenes.json";
import type { Part, Viewer } from "./viewer.js";

const library: Record<Scene["assembly"], Part[]> = {
  front_disc_brake: ["wheel", "rotor", "pads", "caliper"],
  coil_on_plug: ["engine", "coil", "spark_plug"],
};
// Only one 3D view runs at a time. Opening another closes it.
let closeOther: (() => void) | undefined;

export function SceneCard({ scene }: { scene: Scene }) {
  const parts = library[scene.assembly];
  const brakes = scene.assembly === "front_disc_brake";
  const stage = useRef<HTMLDivElement>(null);
  const label = useRef<HTMLSpanElement>(null);
  const viewer = useRef<Viewer>(null);
  const [part, setPart] = useState<Part>(scene.focus);
  const [open, setOpen] = useState(true);
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  const [paused, setPaused] = useState(
    () => matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  useEffect(() => {
    if (!open) return;
    let gone = false;
    let made: Viewer | undefined;
    const close = () => setOpen(false);
    closeOther?.();
    closeOther = close;
    setState("loading");
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    setPaused(reduced);
    // The 3D code is large, so it loads only when a view is needed.
    import("./viewer.js")
      .then(({ createViewer }) => {
        if (gone || !stage.current) return;
        made = createViewer(stage.current, {
          parts,
          highlight: scene.highlight,
          reduced,
          onPart: setPart,
          onPause: setPaused,
          onLabel(at) {
            if (!label.current) return;
            label.current.hidden = !at;
            if (at)
              label.current.style.transform = `translate(${at.x}px, ${at.y}px)`;
          },
          onLost: () => setState("failed"),
        });
        viewer.current = made;
        made.open(scene.focus);
        setState("ready");
      })
      .catch(() => !gone && setState("failed"));
    return () => {
      gone = true;
      made?.dispose();
      viewer.current = null;
      if (closeOther === close) closeOther = undefined;
    };
  }, [open]);
  // Text after the view, or another view closing, must not push it off the screen.
  useEffect(() => {
    if (state === "ready") stage.current?.scrollIntoView({ block: "nearest" });
  }, [state]);
  const also = scene.highlight.map((p) => scenes[p].name.toLowerCase());
  return (
    <figure className="scene" data-assembly={scene.assembly} data-part={part}>
      {!open ? (
        <button className="quiet" onClick={() => setOpen(true)}>
          Open the 3D view: {scene.name}
        </button>
      ) : state === "failed" ? (
        <p className="flat">
          3D is not available in this browser. Here is a description instead.
        </p>
      ) : (
        <div className="stage" ref={stage}>
          {state === "loading" && <p className="flat">Loading the 3D view…</p>}
          <span ref={label} className="pin" hidden>
            {scenes[part].name}
          </span>
        </div>
      )}
      {open && state === "ready" && (
        <div className="tools">
          <div role="group" aria-label="Parts">
            {parts.map((p) => (
              <button
                key={p}
                aria-pressed={p === part}
                onClick={() => viewer.current?.show(p)}
              >
                {scenes[p].name}
              </button>
            ))}
          </div>
          <div role="group" aria-label="View controls">
            {brakes && (
              <>
                <button onClick={() => viewer.current?.brake()}>
                  Press the brake
                </button>
                <button onClick={() => viewer.current?.toggle()}>
                  {paused ? "Play" : "Pause"}
                </button>
              </>
            )}
            <button
              aria-label="Zoom in"
              onClick={() => viewer.current?.zoom(0.8)}
            >
              +
            </button>
            <button
              aria-label="Zoom out"
              onClick={() => viewer.current?.zoom(1.25)}
            >
              −
            </button>
            <button onClick={() => viewer.current?.show(scene.focus)}>
              Reset view
            </button>
          </div>
        </div>
      )}
      <figcaption>
        <p aria-live="polite">{scenes[part].text}</p>
        {also.length > 0 && open && state !== "failed" && (
          <p>Glowing parts are also worth a look: {also.join(", ")}.</p>
        )}
        <small>Generic illustration. Your car may look different.</small>
      </figcaption>
    </figure>
  );
}
