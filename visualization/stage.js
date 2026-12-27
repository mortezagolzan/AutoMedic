// Draws one assembly and lets the driver look around it. Knows nothing about any part.
import * as T from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { V, pi } from "./shapes.js";
import { clamp } from "./animations/index.js";
import { lights, palette } from "./materials/index.js";
import { follow, plan } from "./camera/index.js";

// Each assembly loads only when it is needed.
const assemblies = {
  brakes: () => import("./assemblies/brakes/index.js"),
  brake_hydraulics: () => import("./assemblies/brake_hydraulics/index.js"),
  ignition: () => import("./assemblies/ignition/index.js"),
  suspension: () => import("./assemblies/suspension/index.js"),
  cooling: () => import("./assemblies/cooling/index.js"),
  charging: () => import("./assemblies/charging/index.js"),
  engine_internals: () => import("./assemblies/engine_internals/index.js"),
  fuel: () => import("./assemblies/fuel/index.js"),
  steering: () => import("./assemblies/steering/index.js"),
  exhaust: () => import("./assemblies/exhaust/index.js"),
  wheel_assembly: () => import("./assemblies/wheel_assembly/index.js"),
};
export const load = async (name) => (await assemblies[name]()).build;

/** Every mesh under these groups, each with its own material so it can change alone. */
function own(groups) {
  const found = [];
  for (const g of groups)
    g.traverse((m) => {
      if (!m.isMesh || !m.material.emissive) return;
      m.material = m.material.clone();
      found.push(m);
    });
  return found;
}

/**
 * Draw what `build` returns into `stage`. Throws if WebGL is unavailable.
 *
 * An assembly has a `root`, its `parts` (camera pose, label position, meshes) and may add:
 * `start` a part or pose to begin from, `through` the covers to look through for a part,
 * `playing` if it moves on its own, `demo` a short action with a button, and `update` to
 * place everything for one moment.
 */
export function createStage(
  stage,
  build,
  { highlight, reduced, paused = reduced, onPart, onPause, onLabel, onLost },
) {
  const scene = new T.Scene(),
    cam = new T.PerspectiveCamera(34, 1, 0.006, 60);
  const r = new T.WebGLRenderer({ antialias: true, alpha: true });
  const canvas = r.domElement;
  stage.prepend(canvas);
  r.setPixelRatio(Math.min(devicePixelRatio, 2));
  r.outputColorSpace = T.SRGBColorSpace;
  cam.position.set(-3, 2, 5);
  const ctrl = new OrbitControls(cam, canvas);
  ctrl.enablePan = false;
  ctrl.zoomSpeed = 0.8;
  // A finger can still scroll the chat up and down. Sideways drags turn the model.
  canvas.style.touchAction = "pan-y";
  const env = lights(scene);
  const model = build(palette());
  scene.add(model.root);

  // Covers turn see-through while a part behind them is shown.
  const covers = new Map();
  for (const [name, groups] of Object.entries(model.through ?? {}))
    for (const g of groups) {
      if (!covers.has(g))
        covers.set(g, { behind: [], meshes: own([g]), ghost: 0 });
      covers.get(g).behind.push(name);
    }
  for (const { meshes } of covers.values())
    for (const m of meshes) m.userData.solid = m.material.opacity;
  const glow = own(highlight.flatMap((name) => model.parts[name].meshes));
  for (const { material } of glow) {
    material.emissive.set(0xff3b1f);
    material.emissiveIntensity = 0;
  }

  const first = model.parts[model.start] ? model.start : null;
  let part = first,
    wanted = null,
    phase = 0,
    demo = null,
    anim = null,
    opened = 0,
    dirty = true;
  let previous = 0,
    frame = 0,
    onScreen = true,
    gone = false,
    waiting = null;

  const scale = () => Math.max(1, model.spread / cam.aspect);
  function setPart(name) {
    if (name !== part) {
      part = name;
      onPart(name);
    }
  }
  function limit([low, high, across]) {
    ctrl.minPolarAngle = low;
    ctrl.maxPolarAngle = high;
    ctrl.minAzimuthAngle = -across;
    ctrl.maxAzimuthAngle = across;
  }
  function draw(t) {
    const distance = cam.position.distanceTo(ctrl.target) / scale();
    if (!anim) {
      limit(model.limits?.(distance) ?? [0.1, pi - 0.1, Infinity]);
      if (model.chosen) setPart(model.chosen(part, distance));
    }
    let changing = false,
      most = 0;
    for (const c of covers.values()) {
      const clearer = c.behind.includes(part) ? 1 : 0;
      c.ghost = reduced
        ? clearer
        : c.ghost + clamp(clearer - c.ghost, -0.05, 0.05);
      changing ||= c.ghost !== clearer;
      most = Math.max(most, c.ghost);
      for (const { material, userData } of c.meshes) {
        const clear = c.ghost > 0 || userData.solid < 1;
        if (material.transparent !== clear) {
          material.transparent = clear;
          material.depthWrite = !clear;
          material.needsUpdate = true;
        }
        material.opacity = userData.solid * (1 - 0.84 * c.ghost);
      }
    }
    // The browser tests read what is on screen from here.
    const data = canvas.dataset;
    model.update?.({ phase, demo, opened, distance, part, data });
    const beat = reduced ? 0.35 : 0.28 + 0.22 * Math.sin(t / 420);
    for (const { material } of glow)
      material.emissiveIntensity = beat * (model.glow?.(distance) ?? 1);
    r.render(scene, cam);
    const pin = model.parts[part]?.pin ?? [0, 0, 0];
    const p = V(...(typeof pin === "function" ? pin() : pin)).project(cam),
      x = ((p.x + 1) * stage.clientWidth) / 2,
      y = ((1 - p.y) * stage.clientHeight) / 2;
    onLabel(
      !anim &&
        part &&
        waiting === null &&
        Math.abs(p.z) <= 1 &&
        x > 9 &&
        y > 18 &&
        x < stage.clientWidth - 9 &&
        y < stage.clientHeight - 18
        ? { x, y }
        : null,
    );
    data.phase = phase.toFixed(3);
    data.distance = distance.toFixed(3);
    data.ghost = most.toFixed(2);
    dirty = (glow.length > 0 && !reduced) || changing;
  }
  function setPose(a, f) {
    const u = follow(a, f, cam, ctrl.target);
    opened = a.before + (a.after - a.before) * u;
    if (f === 1) {
      anim = null;
      ctrl.enabled = true;
      a.then?.();
    }
    ctrl.update();
    dirty = true;
  }
  function travel(pose, after, { instant = false, then } = {}) {
    ctrl.enabled = false;
    anim = {
      ...plan(cam, ctrl.target, pose, scale()),
      before: opened,
      after,
      start: performance.now(),
      then,
    };
    limit([0.02, pi - 0.04, Infinity]);
    if (instant || reduced) {
      setPose(anim, 1);
      draw(performance.now());
    }
  }
  function move(name, options) {
    setPart(name);
    const { pose, opened: after = 0 } = model.parts[name];
    travel(pose, after, options);
  }
  /** Look at the whole assembly first. */
  function outside() {
    if (first) move(first, { instant: true });
    else travel(model.start, 0, { instant: true });
  }
  function act() {
    if (!model.demo) return;
    if (paused) {
      paused = false;
      onPause(false);
    }
    demo = 0;
    run();
  }
  let width = 0,
    height = 0,
    settled = false;
  function resize() {
    const w = stage.clientWidth,
      h = stage.clientHeight;
    if (!w || !h || (w === width && h === height)) return;
    [width, height] = [w, h];
    r.setSize(w, h);
    cam.aspect = w / h;
    cam.updateProjectionMatrix();
    ctrl.minDistance = 0.31;
    ctrl.maxDistance = model.farthest * scale();
    if (settled && part) move(part, { instant: true });
    else outside();
  }
  function tick(t) {
    frame = 0;
    if (gone) return;
    const delta = clamp((t - previous) / 1000, 0, 0.18);
    previous = t;
    if (anim) setPose(anim, clamp((t - anim.start) / 1200, 0, 1));
    if (demo !== null && !paused) {
      demo += delta;
      if (demo > model.demo.seconds) demo = null;
      dirty = true;
    }
    if (model.playing && !paused) {
      phase += (model.speed?.(demo) ?? 1) * delta;
      dirty = true;
    }
    if (dirty) draw(t);
    run();
  }
  // Nothing is drawn while the view is off screen or the tab is hidden.
  function run() {
    if (!frame && !gone && onScreen && !document.hidden)
      frame = requestAnimationFrame(tick);
  }
  const seen = new IntersectionObserver((changes) => {
    // A slow page can report several changes at once. The last one is true now.
    onScreen = changes.at(-1).isIntersecting;
    previous = performance.now();
    run();
  });
  const sized = new ResizeObserver(resize);
  const changed = () => {
    dirty = true;
  };
  // The page keeps scrolling unless the model has focus.
  const wheelGuard = (e) => {
    if (document.activeElement !== canvas) e.stopImmediatePropagation();
  };
  const lost = (e) => {
    e.preventDefault();
    if (!gone) onLost();
  };
  function stopWaiting() {
    clearTimeout(waiting);
    waiting = null;
  }
  function byHand(change) {
    stopWaiting();
    settled = true;
    if (!part && wanted) setPart(wanted);
    if (anim) opened = anim.after;
    anim = null;
    ctrl.enabled = true;
    const v = cam.position.clone().sub(ctrl.target);
    cam.position.copy(ctrl.target).add(change(v));
    ctrl.update();
    dirty = true;
    run();
  }
  const zoom = (k) =>
    byHand((v) =>
      v.setLength(clamp(v.length() * k, ctrl.minDistance, ctrl.maxDistance)),
    );
  const turn = (across, up) =>
    byHand((v) => {
      const s = new T.Spherical().setFromVector3(v);
      s.theta += across;
      s.phi = clamp(s.phi + up, 0.1, pi - 0.1);
      return v.setFromSpherical(s);
    });
  const keys = {
    ArrowLeft: () => turn(-0.15, 0),
    ArrowRight: () => turn(0.15, 0),
    ArrowUp: () => turn(0, -0.12),
    ArrowDown: () => turn(0, 0.12),
    "+": () => zoom(0.85),
    "=": () => zoom(0.85),
    "-": () => zoom(1.18),
  };
  const key = (e) => {
    if (keys[e.key]) {
      e.preventDefault();
      keys[e.key]();
    }
  };
  const focusCanvas = () => canvas.focus({ preventScroll: true });
  canvas.tabIndex = 0;
  canvas.setAttribute("role", "img");
  canvas.setAttribute(
    "aria-label",
    "3D illustration. Arrow keys turn it, plus and minus zoom.",
  );
  canvas.addEventListener("wheel", wheelGuard, { capture: true });
  canvas.addEventListener("webglcontextlost", lost);
  canvas.addEventListener("keydown", key);
  canvas.addEventListener("pointerdown", focusCanvas);
  document.addEventListener("visibilitychange", run);
  ctrl.addEventListener("change", changed);
  resize();
  seen.observe(stage);
  sized.observe(stage);
  run();
  return {
    playing: Boolean(model.playing),
    demo: model.demo?.label,
    /** Start from the outside, then travel in to the part. */
    open(name) {
      outside();
      onPart(name);
      if (name === first) return;
      wanted = name;
      const go = () => {
        waiting = null;
        settled = true;
        part = name;
        const { demo: shows } = model.parts[name];
        move(name, { then: () => shows && !reduced && !paused && act() });
      };
      if (reduced) go();
      else waiting = setTimeout(go, 1000);
    },
    /** Show a part at once, for a view that was open before. */
    stay(name) {
      settled = true;
      for (const c of covers.values())
        c.ghost = c.behind.includes(name) ? 1 : 0;
      move(name, { instant: true });
    },
    /** What is on screen now, as an image. */
    picture() {
      draw(performance.now());
      return canvas.toDataURL();
    },
    show(name) {
      stopWaiting();
      settled = true;
      demo = null;
      onPart(name);
      move(name);
      run();
    },
    act,
    toggle() {
      paused = !paused;
      onPause(paused);
      previous = performance.now();
      run();
    },
    zoom,
    dispose() {
      gone = true;
      clearTimeout(waiting);
      cancelAnimationFrame(frame);
      seen.disconnect();
      sized.disconnect();
      ctrl.dispose();
      document.removeEventListener("visibilitychange", run);
      canvas.removeEventListener("wheel", wheelGuard, { capture: true });
      canvas.removeEventListener("webglcontextlost", lost);
      canvas.removeEventListener("keydown", key);
      canvas.removeEventListener("pointerdown", focusCanvas);
      scene.traverse((o) => {
        o.geometry?.dispose();
        if (o.material) {
          o.material.map?.dispose();
          o.material.dispose();
        }
      });
      env.dispose();
      r.dispose();
      r.forceContextLoss();
      canvas.remove();
    },
  };
}
