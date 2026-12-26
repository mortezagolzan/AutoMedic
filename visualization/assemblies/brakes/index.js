import {
  box,
  circle,
  cylinder,
  grid,
  group,
  line,
  pi,
  ringGeo,
  sector,
  shade,
  tau,
  tor,
} from "../../shapes.js";
import { ease, pulse } from "../../animations/index.js";
import { wheel as roadWheel } from "../wheel.js";

export function build(m) {
  const {
    paint,
    black,
    chrome,
    dark,
    alloy,
    disc,
    iron,
    orange,
    brown,
    amber,
  } = m;
  const root = group(),
    body = group(root),
    wheel = group(root),
    brake = group(root, 0, 0, 0.027),
    caliper = group(brake),
    piston = group(brake),
    pads = group(brake),
    rotor = group(brake);
  for (let s of [-1, 1]) {
    const q = group(caliper);
    q.rotation.z = 0.43 * s;
    cylinder(q, iron, 0.117, 0, -0.062, 0.015, 0.055, 18);
    for (let z of [-0.04, -0.048, -0.056, -0.064, -0.072])
      tor(q, black, 0.117, 0, z, 0.015, 0.002);
    cylinder(q, alloy, 0.117, 0, -0.093, 0.012, 0.016, 6);
  }
  tor(caliper, orange, 0.115, 0, -0.085, 0.029, 0.002);
  cylinder(caliper, iron, 0.115, 0, -0.088, 0.009, 0.008, 6);
  line(
    caliper,
    black,
    [
      [0.115, 0, -0.09],
      [0.102, 0.016, -0.115],
      [0.067, 0.019, -0.129],
      [0.028, 0.046, -0.145],
    ],
    0.004,
  );
  roadWheel(wheel, m);
  for (let z of [-0.009, 0.009]) ringGeo(rotor, disc, 0.066, 0.142, z, 0.007);
  circle(rotor, 54, (g) => box(g, iron, 0, 0.106, 0, 0.004, 0.07, 0.012));
  for (let rad of [0.082, 0.087, 0.137, 0.14])
    tor(rotor, iron, 0, 0, 0.0126, rad, 0.00036);
  cylinder(rotor, iron, 0, 0, 0.012, 0.081, 0.037, 96);
  cylinder(rotor, chrome, 0, 0, 0.032, 0.073, 0.006, 96);
  cylinder(rotor, dark, 0, 0, 0.037, 0.039, 0.014);
  tor(rotor, alloy, 0, 0, 0.044, 0.035, 0.003);
  cylinder(rotor, iron, 0, 0, 0.044, 0.028, 0.011);
  cylinder(rotor, dark, 0, 0, 0.052, 0.019, 0.016, 6);
  circle(rotor, 5, (g) => {
    cylinder(g, iron, 0, 0.056, 0.036, 0.011, 0.004);
    cylinder(g, chrome, 0, 0.056, 0.049, 0.007, 0.032, 24);
    for (let z of [0.045, 0.049, 0.053, 0.057, 0.061])
      tor(g, iron, 0, 0.056, z, 0.007, 0.00055);
  });
  for (let s of [-1, 1]) {
    sector(pads, dark, 0.093, 0.136, 0.45, 0.02 * s, 0.011);
    sector(pads, amber, 0.091, 0.138, 0.49, 0.029 * s, 0.005);
  }
  sector(caliper, brown, 0.09, 0.162, 0.56, -0.043, 0.023);
  sector(caliper, orange, 0.143, 0.169, 0.43, 0, 0.094);
  for (let s of [-1, 1]) {
    let g = group(caliper);
    g.rotation.z = 0.412 * s;
    box(g, orange, 0.128, 0, 0, 0.064, 0.04, 0.101, 0.009);
    box(g, brown, 0.118, 0, 0.045, 0.049, 0.026, 0.017, 0.006);
    cylinder(g, iron, 0.108, 0, 0.056, 0.009, 0.008, 6);
    cylinder(g, chrome, 0.108, 0, 0.061, 0.005, 0.003, 6);
  }
  sector(caliper, orange, 0.099, 0.16, 0.395, 0.047, 0.023);
  box(caliper, orange, 0.126, 0, 0.055, 0.065, 0.076, 0.018, 0.009);
  for (let a of [-0.016, 0, 0.016])
    box(caliper, brown, 0.129, a, 0.064, 0.034, 0.003, 0.002, 0.001);
  cylinder(caliper, brown, 0.115, 0, -0.067, 0.032, 0.036);
  caliper.rotation.z = pads.rotation.z = 0.18;
  piston.rotation.z = 0.18;
  // One piston behind the inner pad. Brake fluid pushes it out.
  const plunger = group(piston);
  cylinder(plunger, chrome, 0.115, 0, -0.056, 0.024, 0.044);
  cylinder(plunger, dark, 0.115, 0, -0.0335, 0.018, 0.003);
  for (const z of [-0.047, -0.052])
    tor(plunger, m.rubber, 0.115, 0, z, 0.024, 0.0018);
  for (const q of pads.children) q.userData.z = q.position.z;
  // Wheel arch, the edge of the front door and a small section of the sill.
  grid(body, paint, 360, 22, (u, v) => {
    let x = (u - 0.5) * 3.16,
      d = Math.abs(x),
      low =
        d < 0.366
          ? Math.sqrt(0.366 ** 2 - x * x)
          : Math.max(-0.162, -(d - 0.366) * 17);
    let h = low + (0.557 + x * 0.08 - low) * v;
    return [
      x,
      h,
      0.089 -
        0.035 * Math.abs(x) ** 1.3 -
        0.018 * Math.cos((h + 0.22) * 8) -
        0.021 * Math.exp(-(((h - 0.414 - 0.054 * x) * 41) ** 2)),
    ];
  });
  const arc = Array.from({ length: 69 }, (_, i) => [
    0.367 * Math.cos((pi * i) / 68),
    0.367 * Math.sin((pi * i) / 68),
    0.103,
  ]);
  line(body, paint, arc, 0.013);
  grid(body, black, 64, 4, (u, t) => [
    0.36 * Math.cos(pi * u),
    0.36 * Math.sin(pi * u),
    -0.21 + 0.311 * t,
  ]);
  line(
    body,
    black,
    [
      [0.472, -0.142, 0.068],
      [0.508, 0.17, 0.1],
      [0.492, 0.463, 0.085],
      [0.513, 0.58, 0.06],
    ],
    0.004,
  );
  box(body, paint, 1, -0.153, 0.055, 1.2, 0.055, 0.083, 0.018);
  box(body, paint, -1, -0.147, 0.045, 1.2, 0.054, 0.082, 0.018);
  cylinder(body, black, 0, 0, -0.175, 0.358, 0.025);
  const back = group(root);
  cylinder(back, iron, 0, 0, -0.048, 0.08, 0.068);
  cylinder(back, black, 0, 0, -0.107, 0.046, 0.073);
  box(back, dark, 0, 0.096, -0.111, 0.071, 0.212, 0.07, 0.026);
  shade(body, 0, -0.318, -0.032, 1.4, 0.61);
  for (let j = 0; j < 5; j++) {
    const a = (tau * j) / 5 + 0.4;
    let g = group(wheel);
    g.rotation.z = a;
    box(g, iron, 0, 0.203, 0.09, 0.009, 0.031, 0.009, 0.003);
  }
  // An asymmetric engraved mark on the moving disc helps the eye follow its motion.
  for (let n = 0; n < 3; n++) {
    let g = group(rotor);
    g.rotation.z = 0.1 * n;
    box(g, iron, 0, 0.111, 0.0128, 0.0018, 0.043, 0.0003).rotation.z = -0.21;
  }
  let fadeMeshes = [];
  for (let p of [wheel, body])
    p.traverse((a) => {
      if (a.isMesh) {
        a.material = a.material.clone();
        a.userData.factor = a.material.opacity;
        fadeMeshes.push(a);
      }
    });
  function fade(f) {
    for (const q of fadeMeshes) {
      q.visible = f > 0.003;
      if (!q.visible) continue;
      const clear = f < 0.999 || !!q.material.map;
      if (q.material.transparent !== clear) {
        q.material.transparent = clear;
        q.material.needsUpdate = true;
      }
      q.material.opacity = f * q.userData.factor;
      q.material.depthWrite = f > 0.96 && !q.material.map;
    }
  }
  const covers = { pads: [caliper], brake_piston: [caliper] };
  return {
    root,
    spread: 1.08,
    farthest: 1.74,
    start: "wheel",
    playing: true,
    demo: { label: "Press the brake", seconds: 3.7 },
    // Slow to a stop while the pads hold the disc, then let go.
    speed: (s) =>
      s === null
        ? 1
        : s < 2.6
          ? 1 - ease((s - 0.4) / 1.5)
          : ease((s - 2.6) / 1),
    parts: {
      wheel: {
        pose: [0, 0.025, 0, -0.23, 0.126, 1, 1.43],
        pin: [0.158, 0.122, 0.105],
        meshes: [wheel],
      },
      rotor: {
        pose: [0, 0, 0.027, -0.4, 0.21, 1, 0.675],
        pin: [-0.104, 0.056, 0.042],
        meshes: [rotor],
      },
      pads: {
        pose: [0.11, 0.02, 0.03, 0.9, 0.55, 0.75, 0.42],
        pin: [0.112, 0.06, 0.03],
        meshes: [pads],
        demo: true,
      },
      caliper: {
        pose: [0.06, 0.012, 0.048, 0.33, 0.27, 1, 0.52],
        pin: [0.124, 0.025, 0.092],
        meshes: [caliper],
        demo: true,
      },
      brake_piston: {
        pose: [0.1, 0.02, -0.02, 1, 0.42, -0.5, 0.46],
        pin: [0.112, 0.045, -0.03],
        meshes: [piston],
        demo: true,
      },
    },
    through: covers,
    // Zooming by hand moves between the wheel and what is behind it.
    chosen: (part, d) =>
      d < 1.12 && part === "wheel" ? "rotor" : d > 1.22 ? "wheel" : part,
    limits: (d) =>
      ease((1.35 - d) / 0.37) < 0.2
        ? [0.76, 1.77, 1.22]
        : [0.1, pi - 0.08, Infinity],
    glow: (d) => ease((1.35 - d) / 0.37),
    update({ phase, demo, distance, data }) {
      fade(1 - ease((1.35 - distance) / 0.37));
      const braking = demo === null ? 0 : pulse(demo, 0, 2.6, 0.5);
      wheel.rotation.z = rotor.rotation.z = phase * 1.9;
      // The pads close on the disc by a hair. Enough to see, not to scale.
      for (const q of pads.children)
        q.position.z = q.userData.z - Math.sign(q.userData.z) * 0.006 * braking;
      plunger.position.z = 0.006 * braking;
      data.wheel = wheel.rotation.z.toFixed(3);
      data.rotor = rotor.rotation.z.toFixed(3);
      data.caliper = caliper.rotation.z.toFixed(3);
      data.braking = braking.toFixed(2);
    },
  };
}
