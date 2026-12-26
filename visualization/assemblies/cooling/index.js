import * as T from "three";
import {
  V,
  box,
  circle,
  cyl,
  cylinder,
  group,
  line,
  mesh,
  pi,
  ringGeo,
  shade,
  spring,
  tor,
} from "../../shapes.js";
import { ease, flow } from "../../animations/index.js";
import { light, mat } from "../../materials/index.js";

export function build(m) {
  const {
    black,
    chrome,
    iron,
    alloy,
    dark,
    orange,
    gold,
    copper,
    head,
    rubber,
  } = m;
  const root = group();
  const hose = mat(0x26343c, 0.05, 0.5, 0.42);

  // Radiator: two tanks, thin tubes and fins between them.
  const radiator = group(root, -0.42, 0, 0.3);
  for (const s of [-1, 1]) {
    box(radiator, black, 0, 0.29 * s, 0, 0.78, 0.08, 0.09, 0.02);
    box(radiator, dark, 0.375 * s, 0, 0, 0.03, 0.5, 0.075, 0.006);
  }
  for (let i = 0; i < 17; i++)
    box(radiator, alloy, -0.34 + i * 0.0425, 0, 0, 0.012, 0.5, 0.05);
  const fins = new T.InstancedMesh(
    new T.BoxGeometry(0.72, 0.0022, 0.044),
    alloy,
    46,
  );
  for (let i = 0; i < 46; i++)
    fins.setMatrixAt(i, new T.Matrix4().setPosition(0, -0.24 + i * 0.01067, 0));
  radiator.add(fins);
  cylinder(radiator, dark, -0.2, 0.345, 0, 0.032, 0.03).rotation.x = 0;
  cylinder(radiator, black, -0.2, 0.362, 0, 0.042, 0.014, 12).rotation.x = 0;
  const glowTubes = Array.from({ length: 16 }, () => light(0xff5a36));

  // Fan behind the radiator.
  const fan = group(root, -0.42, 0, 0.2);
  ringGeo(fan, black, 0.235, 0.25, 0, 0.04);
  const blades = group(fan);
  cylinder(blades, black, 0, 0, 0, 0.05, 0.04);
  circle(blades, 7, (g) => {
    const b = box(g, dark, 0, 0.135, 0, 0.07, 0.18, 0.006, 0.002);
    b.rotation.y = 0.5;
  });

  // Engine block with the pump on its front and the thermostat on top.
  const engine = group(root, 0.42, 0, -0.18);
  box(engine, head, 0, -0.06, 0, 0.5, 0.5, 0.4, 0.03);
  box(engine, m.cover, 0, 0.22, 0, 0.46, 0.09, 0.32, 0.025);
  for (const x of [-0.17, 0, 0.17])
    box(engine, iron, x, -0.08, 0.2, 0.09, 0.36, 0.02, 0.008);

  const pump = group(root, 0.42, -0.06, 0.09);
  const casing = group(pump);
  ringGeo(casing, orange, 0.105, 0.128, 0, 0.09);
  ringGeo(casing, orange, 0.03, 0.128, 0.05, 0.012);
  for (let i = 0; i < 6; i++) {
    const a = (i * pi) / 3;
    cylinder(
      casing,
      chrome,
      0.117 * Math.cos(a),
      0.117 * Math.sin(a),
      0.06,
      0.009,
      0.014,
      6,
    );
  }
  const turning = group(pump);
  cylinder(turning, chrome, 0, 0, 0.05, 0.016, 0.15);
  cylinder(turning, copper, 0, 0, -0.03, 0.094, 0.008);
  circle(turning, 7, (g) => {
    const b = box(g, copper, 0.012, 0.056, 0, 0.007, 0.07, 0.05, 0.002);
    b.rotation.z = -0.45;
  });
  const pulley = group(turning, 0, 0, 0.125);
  cylinder(pulley, dark, 0, 0, 0, 0.075, 0.034);
  circle(pulley, 4, (g) => cylinder(g, black, 0, 0.045, 0.012, 0.013, 0.014));
  for (const z of [-0.008, 0, 0.008])
    tor(pulley, black, 0, 0, z, 0.075, 0.0022);

  // The valve opens by itself as the coolant warms up.
  const stat = group(root, 0.34, 0.295, -0.06);
  const housing = group(stat);
  const cap = mesh(
    housing,
    new T.SphereGeometry(0.085, 40, 20, 0, 2 * pi, 0, pi / 2),
    alloy,
    0,
    0.055,
    0,
  );
  cap.scale.y = 0.75;
  cyl(housing, alloy, 0, 0.02, 0, 0.085, 0.075);
  cyl(housing, alloy, 0, -0.022, 0, 0.115, 0.014);
  for (const s of [-1, 1])
    cyl(housing, chrome, 0.1 * s, -0.01, 0, 0.01, 0.018, 6);
  const valve = group(stat);
  ringGeo(valve, gold, 0.045, 0.074, 0, 0.006).rotation.x = pi / 2;
  const plug = group(valve);
  cyl(plug, gold, 0, 0, 0, 0.045, 0.007);
  cyl(plug, copper, 0, -0.035, 0, 0.018, 0.06);
  cyl(valve, chrome, 0, 0.035, 0, 0.005, 0.07);
  line(
    valve,
    gold,
    [
      [-0.055, 0, 0],
      [-0.03, 0.062, 0],
      [0.03, 0.062, 0],
      [0.055, 0, 0],
    ],
    0.005,
  );
  const push = group(plug);
  push.scale.y = 0.055;
  spring(push, chrome, 0.031, 0.0035, 4);

  // Coolant path: engine, thermostat, radiator, pump, engine.
  const path = (pts) => new T.CatmullRomCurve3(pts.map((p) => V(...p)));
  const hot = path([
    [0.34, 0.33, -0.02],
    [0.3, 0.37, 0.12],
    [0.1, 0.41, 0.23],
    [-0.04, 0.36, 0.28],
    [-0.1, 0.29, 0.3],
  ]);
  const cold = path([
    [-0.12, -0.29, 0.3],
    [0.02, -0.33, 0.29],
    [0.18, -0.27, 0.24],
    [0.27, -0.14, 0.15],
    [0.34, -0.07, 0.1],
  ]);
  const pipes = group(root);
  for (const curve of [hot, cold]) {
    mesh(pipes, new T.TubeGeometry(curve, 60, 0.036, 20), hose);
    for (const at of [0.15, 0.93]) {
      const ring = tor(pipes, chrome, 0, 0, 0, 0.037, 0.0035);
      curve.getPointAt(at, ring.position);
      ring.quaternion.setFromUnitVectors(V(0, 0, 1), curve.getTangentAt(at));
    }
  }
  const ball = new T.SphereGeometry(0.0125, 14, 10);
  const drops = (n, colour) =>
    Array.from({ length: n }, () => mesh(root, ball, light(colour)));
  const red = drops(13, 0xff4a26),
    blue = drops(12, 0x2f8ff0);
  // In the radiator the drops cool from red to blue on the way down.
  const falling = glowTubes.map((c, i) =>
    mesh(radiator, ball, c, -0.34 + i * 0.0425 + 0.021, 0, 0.03),
  );
  const [warm, cool] = [new T.Color(0xff4a26), new T.Color(0x2f8ff0)];
  shade(root, 0, -0.37, 0.05, 1.9, 1.1);

  return {
    root,
    spread: 1.7,
    farthest: 2.9,
    start: [0, 0.02, 0.05, 0.25, 0.38, 1, 1.8],
    playing: true,
    demo: { label: "Start from cold", seconds: 7 },
    parts: {
      radiator: {
        pose: [-0.38, 0.02, 0.28, -0.2, 0.2, 1, 1.45],
        pin: [-0.42, 0.12, 0.36],
        meshes: [radiator],
      },
      thermostat: {
        pose: [0.33, 0.32, -0.03, 0.35, 0.3, 1, 0.72],
        pin: [0.4, 0.33, 0],
        meshes: [valve],
        demo: true,
      },
      water_pump: {
        pose: [0.41, -0.05, 0.12, 0.42, 0.24, 1, 0.98],
        pin: [0.5, 0.0, 0.14],
        meshes: [casing],
      },
    },
    through: { thermostat: [housing], water_pump: [casing, pulley] },
    update({ phase, demo, data }) {
      // Cold for two seconds, then the valve opens and the hot side starts to move.
      const open = demo === null ? 1 : ease((demo - 2.2) / 1.8);
      plug.position.y = -0.03 * open;
      push.scale.y = 0.055 - 0.022 * open;
      turning.rotation.z = -phase * 4;
      blades.rotation.z = phase * 5 * (open > 0.5 ? 1 : 0);
      for (const d of [...red, ...blue, ...falling]) d.visible = open > 0.05;
      flow(red, hot, phase * 0.32);
      flow(blue, cold, phase * 0.32);
      falling.forEach((d, i) => {
        const at = (phase * 0.45 + i * 0.37) % 1;
        d.position.y = 0.24 - 0.48 * at;
        d.material.color.copy(warm).lerp(cool, at);
      });
      data.valve = open.toFixed(2);
    },
  };
}
