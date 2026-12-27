import { useEffect, useRef, useState } from "react";
import type { Scene } from "../packages/contracts";
import registry from "./component-registry.json";
import type { Part, Stage } from "./stage.js";

const icons = {
  up: "M12 19V5M6 11l6-6 6 6",
  down: "M12 5v14M6 13l6 6 6-6",
  new: "M12 20h8M4 16.5V20h3.5L18.7 8.8a2 2 0 0 0 0-2.8l-.7-.7a2 2 0 0 0-2.8 0z",
  plus: "M12 5v14M5 12h14",
  minus: "M5 12h14",
  pause: "M9 6v12M15 6v12",
  play: "M8 5.5v13l10-6.5z",
  sun: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  moon: "M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z",
  reset: "M4 12a8 8 0 1 0 2.6-5.9M4 4v4.5h4.5",
};
export const Icon = ({ name }: { name: keyof typeof icons }) => (
  <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
    <path d={icons[name]} />
  </svg>
);

// Browsers allow few 3D views at once. Past this many, the one out of sight the longest
// rests as a still picture, and wakes when the driver scrolls back to it.
const MOST = 4;
type Card = { seen: number; visible: boolean; rest(): void };
const awake = new Set<Card>();
function makeRoom() {
  const hidden = [...awake]
    .filter((c) => !c.visible)
    .sort((a, b) => a.seen - b.seen);
  while (awake.size > MOST && hidden.length) hidden.shift()!.rest();
}

export function SceneCard({ scene }: { scene: Scene }) {
  const parts = (Object.keys(registry) as Part[]).filter(
    (p) => registry[p].assembly === scene.assembly,
  );
  const figure = useRef<HTMLElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const label = useRef<HTMLSpanElement>(null);
  const viewer = useRef<Stage>(null);
  const card = useRef<Card>(null);
  const losses = useRef(0);
  const [can, setCan] = useState<{ playing: boolean; demo?: string }>();
  const [part, setPart] = useState<Part>(scene.focus);
  const [still, setStill] = useState("");
  const [on, setOn] = useState(true);
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  const [paused, setPaused] = useState(
    () => matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  useEffect(() => {
    const me: Card = {
      seen: performance.now(),
      visible: true,
      rest() {
        setStill(viewer.current?.picture() ?? "");
        setOn(false);
        awake.delete(me);
      },
    };
    card.current = me;
    // Wake a little early, so that it is ready when it scrolls into view.
    const watch = new IntersectionObserver(
      (changes) => {
        const e = changes.at(-1)!;
        me.visible = e.isIntersecting;
        me.seen = performance.now();
        if (e.isIntersecting) setOn(true);
        else makeRoom();
      },
      { rootMargin: "300px 0px" },
    );
    watch.observe(figure.current!);
    return () => {
      watch.disconnect();
      awake.delete(me);
    };
  }, []);
  useEffect(() => {
    if (!on) return;
    let gone = false;
    let made: Stage | undefined;
    const again = Boolean(can);
    awake.add(card.current!);
    makeRoom();
    setState("loading");
    // The 3D code is large, so it loads only when a view is needed.
    import("./stage.js")
      .then(async ({ createStage, load }) => {
        const build = await load(scene.assembly);
        if (gone || !stage.current) return;
        made = createStage(stage.current, build, {
          highlight: scene.highlight,
          reduced: matchMedia("(prefers-reduced-motion: reduce)").matches,
          paused,
          onPart: setPart,
          onPause: setPaused,
          onLabel(at) {
            if (!label.current) return;
            label.current.hidden = !at;
            if (at)
              label.current.style.transform = `translate(${at.x}px, ${at.y}px)`;
          },
          onLost() {
            // The browser took the 3D view away. Try once more before giving up.
            if (++losses.current > 1) return setState("failed");
            setOn(false);
            setTimeout(() => card.current?.visible && setOn(true), 300);
          },
        });
        viewer.current = made;
        setCan({ playing: made.playing, demo: made.demo });
        // The first time it travels to the part. Later it is simply there.
        if (again) made.stay(part);
        else made.open(scene.focus);
        setState("ready");
      })
      .catch(() => !gone && setState("failed"));
    return () => {
      gone = true;
      made?.dispose();
      viewer.current = null;
    };
  }, [on]);
  const also = scene.highlight.map((p) => registry[p].name.toLowerCase());
  const ready = on && state === "ready";
  return (
    <figure
      className="scene"
      ref={figure}
      data-assembly={scene.assembly}
      data-part={part}
    >
      {state === "failed" ? (
        <p className="flat">
          3D is not available in this browser. Here is a description instead.
        </p>
      ) : (
        <>
          <div className="stage">
            <div className="view" ref={stage} />
            {!ready &&
              (still ? (
                <img src={still} alt="" />
              ) : (
                <p className="flat">Loading the 3D view…</p>
              ))}
            <span ref={label} className="pin" hidden>
              {registry[part].name}
            </span>
            {can?.demo && (
              <button
                className="demo"
                disabled={!ready}
                onClick={() => viewer.current?.act()}
              >
                {can.demo}
              </button>
            )}
            <div className="controls" role="group" aria-label="View controls">
              {can?.playing && (
                <button
                  aria-label={paused ? "Play" : "Pause"}
                  title={paused ? "Play" : "Pause"}
                  disabled={!ready}
                  onClick={() => viewer.current?.toggle()}
                >
                  <Icon name={paused ? "play" : "pause"} />
                </button>
              )}
              <button
                aria-label="Zoom in"
                title="Zoom in"
                disabled={!ready}
                onClick={() => viewer.current?.zoom(0.8)}
              >
                <Icon name="plus" />
              </button>
              <button
                aria-label="Zoom out"
                title="Zoom out"
                disabled={!ready}
                onClick={() => viewer.current?.zoom(1.25)}
              >
                <Icon name="minus" />
              </button>
              <button
                aria-label="Reset view"
                title="Reset view"
                disabled={!ready}
                onClick={() => viewer.current?.show(scene.focus)}
              >
                <Icon name="reset" />
              </button>
            </div>
          </div>
          <div className="parts" role="group" aria-label="Parts">
            {parts.map((p) => (
              <button
                key={p}
                aria-pressed={p === part}
                disabled={!ready}
                onClick={() => viewer.current?.show(p)}
              >
                {registry[p].name}
              </button>
            ))}
          </div>
        </>
      )}
      <figcaption>
        <p aria-live="polite">{registry[part].text}</p>
        {also.length > 0 && state !== "failed" && (
          <p>Glowing parts are also worth a look: {also.join(", ")}.</p>
        )}
        <small>Generic illustration. Your car may look different.</small>
      </figcaption>
    </figure>
  );
}
