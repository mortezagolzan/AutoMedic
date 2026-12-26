import * as T from "three";
import {
  V,
  box,
  circle,
  cyl,
  cylinder,
  group,
  mesh,
  pi,
  ringGeo,
  rod,
  sector,
  shade,
  spring,
  tor,
} from "../../shapes.js";
import { ease, flow, pulse } from "../../animations/index.js";
import { light } from "../../materials/index.js";

const REST = -0.35,
  PRESSED = -0.14,
  FLOOR = 0.4;

export function build(m) {
  const { black, chrome, dark, alloy, disc, iron, orange, gold, blue } = m;
  const { rubber, clear, shell, brown } = m;
  const root = group();
  const fluid = 0xffb02e;

  // The wall between the driver and the engine bay, and the floor under the pedal.
  const cabin = group(root);
  box(cabin, shell, -0.2, 0.08, 0, 0.016, 0.62, 0.5, 0.006);
  box(cabin, dark, -0.5, -0.235, 0, 0.6, 0.016, 0.5, 0.006);

  // The pedal hangs from a hinge at the top.
  box(cabin, iron, -0.31, 0.315, 0, 0.22, 0.03, 0.09, 0.006);
  for (const z of [-0.035, 0.035])
    box(cabin, iron, -0.42, 0.285, z, 0.05, 0.08, 0.008, 0.003);
  const pedal = group(root, -0.42, 0.28, 0);
  cylinder(pedal, chrome, 0, 0, 0, 0.012, 0.1);
  box(pedal, blue, 0, -0.2, 0, 0.03, 0.42, 0.022, 0.006);
  const pad = group(pedal, -0.012, -0.41, 0);
  pad.rotation.z = 0.25;
  box(pad, blue, 0, 0, 0, 0.018, 0.085, 0.13, 0.006);
  box(pad, rubber, -0.014, 0, 0, 0.014, 0.08, 0.124, 0.005);
  for (let i = -2; i <= 2; i++)
    box(pad, black, -0.022, i * 0.015, 0, 0.004, 0.005, 0.11, 0.001);
  const push = group(root);
  rod(push, chrome, [-0.42, 0.12, 0], [-0.1, 0.12, 0], 0.009);
  cylinder(push, chrome, -0.42, 0.12, 0, 0.014, 0.05);

  // The booster adds force to the driver's foot.
  const booster = group(root);
  rod(booster, black, [-0.18, 0.12, 0], [-0.1, 0.12, 0], 0.15, 64);
  rod(booster, black, [-0.1, 0.12, 0], [-0.085, 0.12, 0], 0.168, 64);
  rod(booster, dark, [-0.085, 0.12, 0], [-0.03, 0.12, 0], 0.145, 64);
  rod(booster, black, [-0.03, 0.12, 0], [-0.005, 0.12, 0], 0.085, 48);
  for (const s of [-1, 1])
    rod(
      booster,
      chrome,
      [-0.01, 0.12, 0.06 * s],
      [0.03, 0.12, 0.06 * s],
      0.008,
    );

  // Master cylinder: two pistons push the fluid into the lines.
  const master = group(root);
  const barrel = group(master);
  rod(barrel, alloy, [0.02, 0.12, 0], [0.32, 0.12, 0], 0.046, 48);
  rod(barrel, alloy, [0.32, 0.12, 0], [0.34, 0.12, 0], 0.034, 6);
  box(barrel, alloy, 0.012, 0.12, 0, 0.014, 0.07, 0.17, 0.006);
  const pistons = [0.06, 0.18].map((x) => {
    const g = group(master, x, 0.12, 0);
    rod(g, gold, [0, 0, 0], [0.035, 0, 0], 0.035, 40);
    rod(g, black, [0.012, 0, 0], [0.02, 0, 0], 0.037, 40);
    return g;
  });
  const springs = [0.095, 0.215].map((x) => {
    const g = group(master, x, 0.12, 0);
    // Springs hang down, so turn them to lie along the cylinder.
    g.rotation.z = pi / 2;
    spring(g, chrome, 0.024, 0.003, 5);
    return g;
  });

  // The see-through tank on top holds the brake fluid.
  const tank = group(root, 0.17, 0.225, 0);
  box(tank, clear, 0, 0, 0, 0.22, 0.09, 0.1, 0.012);
  const level = box(tank, light(fluid, 0.85), 0, 0, 0, 0.2, 0.07, 0.084);
  cyl(tank, black, 0, 0.06, 0, 0.036, 0.03);
  for (const x of [-0.06, 0.06]) cyl(tank, black, x, -0.055, 0, 0.013, 0.03);

  // One wheel's brake at the end of the line.
  const wheel = group(root, 0.74, -0.15, 0.06);
  const rotor = group(wheel);
  for (const z of [-0.009, 0.009]) ringGeo(rotor, disc, 0.07, 0.16, z, 0.007);
  circle(rotor, 40, (g) => box(g, iron, 0, 0.115, 0, 0.004, 0.08, 0.012));
  cylinder(rotor, iron, 0, 0, 0.012, 0.085, 0.036);
  circle(rotor, 5, (g) =>
    cylinder(g, chrome, 0, 0.055, 0.045, 0.008, 0.04, 20),
  );
  const clamp = group(wheel);
  clamp.rotation.z = pi - 0.25;
  sector(clamp, orange, 0.105, 0.185, 0.42, 0.04, 0.024);
  sector(clamp, brown, 0.105, 0.185, 0.42, -0.04, 0.024);
  sector(clamp, orange, 0.165, 0.19, 0.42, 0, 0.09);

  // A steel line, then a rubber hose that can move with the wheel.
  const path = (pts) => new T.CatmullRomCurve3(pts.map((p) => V(...p)));
  const front = path([
    [0.12, 0.08, 0.02],
    [0.13, 0.0, 0.06],
    [0.2, -0.05, 0.1],
    [0.36, -0.05, 0.11],
    [0.47, -0.09, 0.11],
    [0.52, -0.16, 0.1],
    [0.575, -0.13, 0.06],
  ]);
  const rear = path([
    [0.25, 0.08, -0.02],
    [0.26, 0.0, -0.08],
    [0.36, -0.03, -0.16],
    [0.62, 0.02, -0.22],
    [0.98, 0.04, -0.24],
  ]);
  const lines = group(root);
  mesh(lines, new T.TubeGeometry(front, 90, 0.013, 14), clear);
  mesh(root, new T.TubeGeometry(rear, 70, 0.007, 10), iron);
  for (const at of [0.03, 0.62, 0.97]) {
    const nut = group(lines);
    front.getPointAt(at, nut.position);
    nut.quaternion.setFromUnitVectors(V(0, 0, 1), front.getTangentAt(at));
    cylinder(nut, gold, 0, 0, 0, 0.019, 0.026, 6);
  }
  const bead = new T.SphereGeometry(0.0085, 12, 8);
  const inside = Array.from({ length: 34 }, () =>
    mesh(root, bead, light(fluid)),
  );

  // Only for the leak: fluid drips from the hose and gathers on the ground.
  const hole = front.getPointAt(0.68);
  const leak = group(root);
  const drips = Array.from({ length: 9 }, () => mesh(leak, bead, light(fluid)));
  const puddle = cyl(
    leak,
    light(fluid, 0.8),
    hole.x,
    -0.352,
    hole.z,
    0.12,
    0.003,
  );
  const crack = tor(leak, light(0xff3b1f), 0, 0, 0, 0.017, 0.004);
  crack.position.copy(hole);
  crack.quaternion.setFromUnitVectors(V(0, 0, 1), front.getTangentAt(0.68));
  shade(root, 0.15, -0.356, 0, 2, 1);

  let angle = 0,
    before = 0;
  return {
    root,
    spread: 1.75,
    farthest: 3,
    start: [0.12, 0.02, 0, 0.12, 0.28, 1, 2.15],
    playing: true,
    demo: { label: "Show a fluid leak", seconds: 7 },
    parts: {
      brake_pedal: {
        pose: [-0.36, 0.08, 0, -0.55, 0.22, 1, 1.25],
        pin: () => [
          pedal.position.x + 0.4 * Math.sin(pedal.rotation.z),
          -0.08,
          0.07,
        ],
        meshes: [pedal],
      },
      brake_booster: {
        pose: [-0.08, 0.12, 0, 0.45, 0.3, 1, 1.15],
        pin: [-0.06, 0.2, 0.14],
        meshes: [booster],
      },
      master_cylinder: {
        pose: [0.16, 0.14, 0, 0.25, 0.32, 1, 0.95],
        pin: [0.27, 0.12, 0.05],
        meshes: pistons,
      },
      brake_line: {
        pose: [0.42, -0.08, 0.06, 0.12, 0.3, 1, 1.15],
        pin: [0.34, -0.05, 0.12],
        meshes: [lines],
        demo: true,
      },
    },
    through: { master_cylinder: [barrel] },
    update({ phase, demo, data }) {
      // Normally the pedal stops part way, because the fluid cannot be squeezed.
      const foot = demo === null ? pulse(phase % 4.5, 1, 2.8, 0.45) : 0;
      const sink = demo === null ? 0 : pulse(demo, 0.6, 5.6, 1.8);
      pedal.rotation.z = REST + (PRESSED - REST) * foot + (FLOOR - REST) * sink;
      const moved = 0.16 * (Math.sin(pedal.rotation.z) - Math.sin(REST));
      push.position.x = 0.16 * Math.sin(pedal.rotation.z);
      pistons[0].position.x = 0.06 + moved * 0.7;
      pistons[1].position.x = 0.18 + moved * 0.6;
      springs.forEach((s, i) => {
        const from = pistons[i].position.x + 0.035,
          to = i ? 0.318 : pistons[1].position.x;
        s.position.x = from;
        s.scale.y = to - from;
      });
      // With pressure the disc stops. With a leak it keeps turning.
      angle += Math.max(0, phase - before) * 2.2 * (1 - foot);
      before = phase;
      rotor.rotation.z = angle;
      flow(inside, front, 0.02 * foot + 0.12 * sink);
      const lost = demo === null ? 0 : ease((demo - 0.9) / 3.6);
      level.scale.y = 1 - 0.8 * lost;
      level.position.y = -0.028 * lost;
      leak.visible = demo !== null;
      crack.visible = demo !== null;
      drips.forEach((d, i) => {
        const at = ((demo ?? 0) * 1.5 + i / drips.length) % 1;
        d.visible = sink > 0.08;
        d.position.set(
          hole.x,
          hole.y - 0.012 - at * at * (hole.y + 0.338),
          hole.z,
        );
      });
      puddle.scale.set(0.05 + lost, 1, 0.05 + lost * 0.6);
      data.pedal = pedal.rotation.z.toFixed(3);
      data.leak = lost.toFixed(2);
    },
  };
}
