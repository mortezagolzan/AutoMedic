import * as T from "three";
import {
  V,
  box,
  circle,
  cylinder,
  group,
  line,
  mesh,
  pi,
  ringGeo,
  shade,
  tau,
  tor,
} from "../../shapes.js";
import { flow } from "../../animations/index.js";
import { light, mat } from "../../materials/index.js";

const FRONT = 0.16,
  WIDE = 0.05;
// Pulleys the belt goes around, in order: x, y, radius and which side of the belt touches.
const crank = [0, -0.28, 0.13, 1],
  alternator = [0.33, 0.2, 0.058, 1],
  idler = [0.12, 0.07, 0.06, -1],
  pump = [-0.27, 0.16, 0.095, 1];
const ROUTE = [crank, alternator, idler, pump];

/** The belt's path: straight runs that touch each pulley, and arcs around them. */
function route() {
  const touch = ROUTE.map((a, i) => {
    const b = ROUTE[(i + 1) % ROUTE.length];
    const dx = b[0] - a[0],
      dy = b[1] - a[1],
      far = Math.hypot(dx, dy);
    const along = Math.atan2(dy, dx);
    // The normal points out of the loop on the ribbed side.
    const lean = Math.asin((a[3] * a[2] - b[3] * b[2]) / far);
    const n = along - pi / 2 + lean;
    return [
      [a[0] + a[3] * a[2] * Math.cos(n), a[1] + a[3] * a[2] * Math.sin(n), n],
      [b[0] + b[3] * b[2] * Math.cos(n), b[1] + b[3] * b[2] * Math.sin(n), n],
    ];
  });
  const pts = [];
  touch.forEach(([from, to], i) => {
    const next = touch[(i + 1) % touch.length][0],
      [x, y, rad, side] = ROUTE[(i + 1) % ROUTE.length];
    for (let k = 0; k < 24; k++)
      pts.push([
        from[0] + ((to[0] - from[0]) * k) / 24,
        from[1] + ((to[1] - from[1]) * k) / 24,
        from[2],
      ]);
    let sweep = next[2] - to[2];
    while (side * sweep < 0) sweep += side * tau;
    while (side * sweep > tau) sweep -= side * tau;
    for (let k = 0; k < 40; k++) {
      const a = to[2] + (sweep * k) / 40;
      pts.push([x + side * rad * Math.cos(a), y + side * rad * Math.sin(a), a]);
    }
  });
  return pts;
}

export function build(m) {
  const {
    black,
    chrome,
    iron,
    alloy,
    dark,
    orange,
    red,
    copper,
    rubber,
    head,
    blue,
    disc,
  } = m;
  const root = group();
  const block = group(root);
  box(block, head, 0, -0.06, -0.16, 0.62, 0.66, 0.34, 0.03);
  box(block, m.cover, 0, 0.3, -0.16, 0.56, 0.1, 0.28, 0.03);

  function pulley(p, rad, grooves = true) {
    const g = group(p, 0, 0, FRONT);
    ringGeo(g, dark, rad * 0.55, rad - 0.004, 0, WIDE);
    cylinder(g, iron, 0, 0, -0.005, rad * 0.6, WIDE * 0.55);
    cylinder(g, chrome, 0, 0, 0.015, rad * 0.2, 0.03, 6);
    if (grooves)
      for (let i = 0; i < 5; i++)
        tor(g, black, 0, 0, -0.018 + i * 0.009, rad - 0.004, 0.002);
    // Marks that make the turning visible.
    circle(g, 3, (h) =>
      cylinder(h, alloy, 0, rad * 0.42, WIDE * 0.24, rad * 0.09, 0.006),
    );
    return g;
  }
  const spots = ROUTE.map(([x, y]) => group(root, x, y, 0));
  const wheels = ROUTE.map(([, , rad, side], i) =>
    pulley(spots[i], rad, side > 0),
  );
  for (const i of [0, 3]) cylinder(spots[i], iron, 0, 0, 0.07, 0.035, 0.16);

  // The tensioner arm presses the idler against the back of the belt.
  const arm = group(spots[2], 0, 0, 0.1);
  const lever = box(arm, orange, -0.035, -0.05, 0, 0.05, 0.13, 0.03, 0.012);
  lever.rotation.z = -0.6;
  cylinder(arm, orange, -0.07, -0.1, 0, 0.045, 0.06);
  ringGeo(group(spots[2], 0, 0, FRONT + 0.028), orange, 0.02, 0.046, 0, 0.006);

  const pts = route();
  const belt = group(root);
  const pos = [],
    ids = [];
  pts.forEach(([x, y, a], i) => {
    for (const off of [0, 0.011])
      for (const s of [-1, 1])
        pos.push(
          x + off * Math.cos(a),
          y + off * Math.sin(a),
          FRONT + (s * WIDE) / 2.2,
        );
    const p = i * 4,
      q = ((i + 1) % pts.length) * 4;
    for (const [u, v] of [
      [0, 1],
      [1, 3],
      [3, 2],
      [2, 0],
    ])
      ids.push(p + u, p + v, q + v, p + u, q + v, q + u);
  });
  const g = new T.BufferGeometry();
  g.setAttribute("position", new T.Float32BufferAttribute(pos, 3));
  g.setIndex(ids);
  g.computeVertexNormals();
  mesh(belt, g, rubber);
  const track = new T.CurvePath();
  const at = pts.map(([x, y, a]) =>
    V(x + 0.012 * Math.cos(a), y + 0.012 * Math.sin(a), FRONT),
  );
  at.forEach((p, i) => track.add(new T.LineCurve3(p, at[(i + 1) % at.length])));
  const long = track.getLength();
  const marks = Array.from({ length: 14 }, () =>
    box(belt, light(0xe9f3f4), 0, 0, 0, 0.012, 0.0035, WIDE * 0.92),
  );

  // Alternator: a vented case with a spinning rotor and copper windings inside.
  const [ax, ay] = alternator;
  const alt = group(root, ax, ay, -0.02);
  const casing = group(alt);
  ringGeo(casing, alloy, 0.105, 0.125, 0, 0.17);
  for (const z of [-0.088, 0.088]) {
    ringGeo(casing, alloy, 0.03, 0.118, z, 0.012);
    circle(group(casing, 0, 0, z), 12, (h) =>
      box(h, black, 0, 0.08, 0, 0.014, 0.045, 0.014, 0.003),
    );
  }
  for (const s of [-1, 1])
    box(casing, alloy, 0.12 * s, 0.05 * s, 0, 0.07, 0.05, 0.1, 0.012);
  const windings = group(alt);
  ringGeo(windings, disc, 0.075, 0.1, 0, 0.07);
  circle(windings, 24, (h) =>
    tor(h, copper, 0, 0.087, 0, 0.011, 0.0045).scale.set(0.8, 1, 9),
  );
  const spin = group(alt);
  cylinder(spin, chrome, 0, 0, 0.05, 0.012, 0.26);
  cylinder(spin, copper, 0, 0, 0, 0.045, 0.06);
  for (const s of [-1, 1])
    circle(spin, 6, (h) => {
      h.rotation.z += s > 0 ? pi / 6 : 0;
      box(h, iron, 0, 0.055, 0.02 * s, 0.03, 0.03, 0.075, 0.005);
    });

  // Battery and the cable that charges it.
  const battery = group(root, 0.82, -0.16, 0.02);
  box(battery, black, 0, -0.02, 0, 0.36, 0.3, 0.24, 0.014);
  box(battery, dark, 0, 0.135, 0, 0.37, 0.05, 0.25, 0.012);
  box(battery, blue, 0, -0.03, 0.121, 0.28, 0.16, 0.004, 0.001);
  box(battery, chrome, -0.045, -0.03, 0.125, 0.05, 0.012, 0.003);
  box(battery, chrome, 0.06, -0.03, 0.125, 0.05, 0.012, 0.003);
  box(battery, chrome, -0.045, -0.03, 0.125, 0.012, 0.05, 0.003);
  for (let i = 0; i < 6; i++)
    cylinder(
      battery,
      black,
      -0.135 + i * 0.054,
      0.163,
      0.03,
      0.017,
      0.008,
    ).rotation.x = 0;
  for (const [x, c] of [
    [-0.12, red],
    [0.12, black],
  ]) {
    cylinder(battery, chrome, x, 0.18, -0.06, 0.018, 0.05).rotation.x = 0;
    box(battery, c, x, 0.185, -0.06, 0.06, 0.026, 0.055, 0.007);
  }
  const wire = [
    [ax + 0.05, ay + 0.02, -0.11],
    [ax + 0.17, ay + 0.1, -0.13],
    [0.62, 0.2, -0.1],
    [0.68, 0.12, -0.05],
    [0.7, 0.04, -0.04],
  ];
  line(root, red, wire, 0.011);
  line(
    root,
    black,
    [
      [0.94, 0.03, -0.04],
      [0.98, 0.09, -0.1],
      [0.95, 0.02, -0.2],
      [0.75, -0.25, -0.24],
      [0.3, -0.3, -0.24],
    ],
    0.011,
  );
  const curve = new T.CatmullRomCurve3(wire.map((p) => V(...p)));
  const sparks = Array.from({ length: 7 }, () =>
    mesh(root, new T.SphereGeometry(0.017, 14, 10), light(0xffe04a)),
  );
  shade(root, 0.25, -0.44, 0, 2, 1);

  return {
    root,
    spread: 1.5,
    farthest: 2.9,
    start: [0.3, -0.03, 0, 0.32, 0.26, 1, 1.85],
    playing: true,
    parts: {
      battery: {
        pose: [0.75, -0.06, 0, 0.3, 0.42, 1, 1.25],
        pin: [0.82, -0.05, 0.15],
        meshes: [battery],
      },
      alternator: {
        pose: [ax + 0.02, ay, 0.02, 0.85, 0.35, 0.8, 0.95],
        pin: [ax + 0.06, ay + 0.06, 0.07],
        meshes: [casing],
      },
      serpentine_belt: {
        pose: [0.02, -0.04, FRONT, 0.2, 0.12, 1, 1.45],
        pin: [-0.15, -0.09, FRONT + 0.03],
        meshes: [belt],
      },
    },
    through: { alternator: [casing] },
    update({ phase }) {
      const run = phase * 0.42;
      ROUTE.forEach(([, , rad, side], i) => {
        wheels[i].rotation.z = (side * run) / rad;
      });
      spin.rotation.z = run / alternator[2];
      marks.forEach((q, i) => {
        const u = (((run / long + i / marks.length) % 1) + 1) % 1;
        track.getPointAt(u, q.position);
        const d = track.getTangentAt(u);
        q.rotation.z = Math.atan2(d.y, d.x);
      });
      flow(sparks, curve, phase * 0.4);
    },
  };
}
