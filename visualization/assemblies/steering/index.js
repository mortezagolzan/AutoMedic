import {
  V,
  box,
  cyl,
  cylinder,
  group,
  lathe,
  mesh,
  pi,
  plate,
  rod,
  shade,
  tor,
} from "../../shapes.js";
import { wheel as roadWheel } from "../wheel.js";

const OUT = 0.66,
  ARM = 0.15,
  LINK = 0.3;

// Seen from the front of the car, with the rack behind the wheels' centre line.
export function build(m) {
  const { black, chrome, iron, dark, orange, blue, rubber, alloy, head } = m;
  const root = group();

  const housing = group(root, 0, 0, ARM);
  rod(housing, alloy, [-0.27, 0, 0], [0.27, 0, 0], 0.036);
  for (const s of [-1, 1]) {
    rod(housing, dark, [0.262 * s, 0, 0], [0.285 * s, 0, 0], 0.043);
    box(housing, dark, 0.19 * s, -0.045, 0, 0.055, 0.05, 0.075, 0.012);
  }
  const tower = rod(
    housing,
    alloy,
    [0.12, -0.03, 0.02],
    [0.12, 0.085, 0.02],
    0.046,
  );
  tower.renderOrder = 1;

  // The toothed bar that slides inside the housing.
  const bar = group(root, 0, 0, ARM);
  rod(bar, blue, [-0.33, 0, 0], [0.33, 0, 0], 0.021);
  for (let i = 0; i < 24; i++)
    box(bar, chrome, -0.075 + i * 0.0165, 0, 0.018, 0.0075, 0.034, 0.014);
  const pinion = group(root, 0.12, 0.005, ARM + 0.046);
  cyl(pinion, chrome, 0, 0, 0, 0.018, 0.075);
  for (let i = 0; i < 12; i++) {
    const a = (i * pi) / 6;
    const t = box(
      pinion,
      chrome,
      0.021 * Math.cos(a),
      0,
      0.021 * Math.sin(a),
      0.01,
      0.07,
      0.005,
    );
    t.rotation.y = -a;
  }

  // Column and steering wheel, leaning back towards the driver.
  const foot = [0.12, 0.09, ARM + 0.046],
    knee = [0.17, 0.27, ARM - 0.02],
    top = [0.24, 0.52, -0.42];
  rod(root, iron, foot, knee, 0.013);
  rod(root, iron, knee, top, 0.016);
  mesh(root, cyl(root, dark, ...knee, 0.026, 0.045).geometry, dark, ...foot);
  const hand = group(root, ...top);
  hand.quaternion.setFromUnitVectors(
    V(0, 0, 1),
    V(...top)
      .sub(V(...knee))
      .normalize(),
  );
  const spin = group(hand);
  tor(spin, black, 0, 0, 0.03, 0.17, 0.0145);
  cylinder(spin, dark, 0, 0, 0.015, 0.05, 0.05);
  for (const a of [0, pi, -pi / 2]) {
    const s = group(spin);
    s.rotation.z = a;
    box(s, head, 0.1, 0, 0.024, 0.13, 0.026, 0.012, 0.004);
  }

  const sides = [-1, 1].map((s) => {
    // The knuckle and wheel turn around an upright axis.
    const knuckle = group(root, OUT * s, 0, 0);
    cyl(knuckle, iron, 0, 0, 0, 0.034, 0.24);
    for (const y of [-0.13, 0.13]) cyl(knuckle, chrome, 0, y, 0, 0.022, 0.03);
    box(knuckle, iron, 0, -0.01, ARM / 2, 0.036, 0.03, ARM + 0.02, 0.01);
    const road = group(knuckle, 0.14 * s, 0, 0);
    road.rotation.y = (pi / 2) * s;
    roadWheel(road, m);
    const hub = group(knuckle, 0.05 * s, 0, 0);
    hub.rotation.y = pi / 2;
    cylinder(hub, iron, 0, 0, 0, 0.055, 0.09);

    // The tie rod runs from the end of the rack to the knuckle's arm.
    const tie = group(root);
    rod(tie, orange, [0, 0, 0], [LINK - 0.05, 0, 0], 0.0125);
    rod(tie, chrome, [LINK - 0.1, 0, 0], [LINK - 0.07, 0, 0], 0.02, 6);
    rod(tie, orange, [LINK - 0.075, 0, 0], [LINK - 0.02, 0, 0], 0.0185);
    cyl(tie, orange, LINK, 0, 0, 0.031, 0.034);
    lathe(
      tie,
      rubber,
      [
        [0.029, -0.015],
        [0.03, -0.028],
        [0.014, -0.045],
      ],
      LINK,
      0,
      0,
    );
    cyl(tie, chrome, LINK, -0.045, 0, 0.011, 0.045);
    const boot = group(root);
    for (let i = 0; i < 9; i++)
      tor(boot, rubber, 0, 0, 0, 0.034 - i * 0.0018, 0.0075).rotation.y =
        pi / 2;
    return { s, knuckle, road, tie, boot };
  });
  shade(root, 0, -0.33, 0, 2.2, 1.1);

  const across = V(1, 0, 0);
  return {
    root,
    spread: 1.75,
    farthest: 3.1,
    start: [0, 0.1, 0, 0.3, 0.42, 1, 2.1],
    playing: true,
    parts: {
      tie_rod: {
        pose: [0.42, 0.01, ARM, -0.3, 0.45, 1, 1.15],
        pin: () => [sides[1].tie.position.x + 0.06, 0.015, ARM + 0.012],
        meshes: sides.map((q) => q.tie),
        opened: 0,
      },
      steering_rack: {
        pose: [0.06, 0.03, ARM, 0.12, 0.4, 1, 1.05],
        pin: [-0.12, 0.07, ARM],
        meshes: [bar],
      },
    },
    through: { steering_rack: [housing], tie_rod: sides.map((q) => q.road) },
    update({ phase, data }) {
      const turn = 0.42 * Math.sin(phase * 0.9);
      const slide = ARM * Math.sin(turn);
      bar.position.x = slide;
      pinion.rotation.y = -slide / 0.021;
      spin.rotation.z = -slide / 0.028;
      for (const { s, knuckle, tie, boot } of sides) {
        knuckle.rotation.y = turn;
        const end = V(OUT * s + ARM * Math.sin(turn), 0, ARM * Math.cos(turn));
        const start = V(0.35 * s + slide, 0, ARM);
        tie.position.copy(start);
        tie.quaternion.setFromUnitVectors(across, end.sub(start).normalize());
        const from = 0.285 * s,
          to = start.x;
        boot.children.forEach((q, i) => {
          q.position.set(from + ((to - from) * i) / 8, 0, ARM);
        });
      }
      data.rack = slide.toFixed(3);
    },
  };
}
