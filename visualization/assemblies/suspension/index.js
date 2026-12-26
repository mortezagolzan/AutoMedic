import {
  V,
  box,
  cyl,
  cylinder,
  group,
  lathe,
  line,
  mesh,
  pi,
  plate,
  ringGeo,
  rod,
  shade,
  spring,
  tor,
} from "../../shapes.js";
import { mat } from "../../materials/index.js";
import { wheel as roadWheel } from "../wheel.js";

// The front corner of a car, seen from the front. Out to the wheel is +x.
export function build(m) {
  const {
    black,
    chrome,
    iron,
    alloy,
    disc,
    rubber,
    amber,
    blue,
    orange,
    dark,
  } = m;
  const root = group();
  const TOP = 0.56,
    SEAT = 0.15,
    ARM = 0.47;

  // The body holds the top of the strut and the inner end of the arm.
  const tower = group(root);
  lathe(tower, m.shell, [
    [0.05, 0.6],
    [0.17, 0.6],
    [0.2, 0.57],
    [0.2, 0.36],
  ]);
  box(tower, m.shell, -0.31, 0.45, 0, 0.24, 0.26, 0.4, 0.02);
  cyl(tower, black, 0, 0.6, 0, 0.075, 0.03);
  for (let i = 0; i < 3; i++) {
    const a = (i * 2 * pi) / 3 + 0.5;
    cyl(
      tower,
      chrome,
      0.12 * Math.cos(a),
      0.612,
      0.12 * Math.sin(a),
      0.011,
      0.03,
      6,
    );
  }
  box(root, dark, -0.55, -0.3, 0, 0.16, 0.11, 0.6, 0.02);

  // Everything here rides up and down with the wheel.
  const low = group(root);
  const strut = group(root);
  const fixed = group(strut),
    tube = group(low);
  cyl(fixed, chrome, 0, 0.42, 0, 0.018, 0.36);
  cyl(fixed, chrome, 0, 0.625, 0, 0.014, 0.05, 6);
  cyl(tube, amber, 0, 0.08, 0, 0.047, 0.34);
  cyl(tube, black, 0, 0.252, 0, 0.05, 0.016);
  tor(tube, black, 0, -0.085, 0, 0.047, 0.004).rotation.x = pi / 2;
  lathe(tube, dark, [
    [0.045, SEAT - 0.03],
    [0.1, SEAT - 0.012],
    [0.128, SEAT - 0.006],
    [0.13, SEAT + 0.012],
  ]);
  lathe(fixed, dark, [
    [0.02, TOP + 0.022],
    [0.1, TOP + 0.014],
    [0.122, TOP - 0.004],
  ]);
  const coil = group(root, 0, TOP, 0);
  const wire = spring(coil, blue, 0.104, 0.0135, 6);

  // The knuckle carries the hub, the brake disc and the wheel.
  box(low, iron, 0.045, -0.11, 0, 0.085, 0.14, 0.075, 0.015);
  box(low, iron, 0.1, -0.2, 0, 0.055, 0.29, 0.085, 0.02);
  for (const y of [-0.07, -0.14])
    cylinder(low, chrome, 0.045, y, 0.04, 0.013, 0.016, 6);
  const hub = group(low, 0.15, -0.16, 0);
  hub.rotation.y = pi / 2;
  cylinder(hub, iron, 0, 0, -0.01, 0.06, 0.08);
  for (const z of [0.006, 0.022]) ringGeo(hub, disc, 0.05, 0.15, z, 0.008);
  cylinder(hub, dark, 0, 0, 0.04, 0.07, 0.03);
  const road = group(hub, 0, 0, 0.12);
  roadWheel(road, m);

  // The arm swings around its two bushings at the body.
  const arm = group(root, -0.4, -0.33, 0);
  const flat = group(arm);
  flat.rotation.x = -pi / 2;
  plate(
    flat,
    orange,
    [
      [0, 0.21],
      [0.05, 0.215],
      [0.3, 0.085],
      [ARM - 0.02, 0.04],
      [ARM + 0.03, 0],
      [ARM - 0.02, -0.04],
      [0.3, -0.085],
      [0.05, -0.215],
      [0, -0.21],
      [0.02, -0.13],
      [0.1, 0],
      [0.02, 0.13],
    ],
    0.032,
    [
      [
        [0.17, 0.08],
        [0.33, 0.03],
        [0.33, -0.03],
        [0.17, -0.08],
        [0.16, 0],
      ],
    ],
    0.007,
  );
  for (const z of [-0.2, 0.2]) {
    cylinder(arm, rubber, 0, 0, z, 0.042, 0.08);
    cylinder(arm, chrome, 0, 0, z, 0.016, 0.1);
    cylinder(arm, black, 0, 0, z, 0.03, 0.088);
  }
  const joint = group(low, ARM - 0.4, -0.33, 0);
  lathe(joint, rubber, [
    [0.018, 0.05],
    [0.034, 0.03],
    [0.038, 0.012],
    [0.03, 0],
  ]);
  cyl(joint, chrome, 0, 0.045, 0, 0.014, 0.06);
  cyl(joint, iron, 0, -0.015, 0, 0.033, 0.03);
  shade(root, 0, -0.49, 0, 1.3, 0.8);

  return {
    root,
    spread: 1.2,
    farthest: 2.6,
    start: [0, 0.08, 0, -0.55, 0.3, 1, 2],
    playing: true,
    demo: { label: "Hit a bump", seconds: 3 },
    parts: {
      shock_absorber: {
        pose: [0.02, 0.23, 0, -0.5, 0.2, 1, 1.25],
        pin: [0.02, 0.36, 0.03],
        meshes: [fixed, tube],
        demo: true,
      },
      spring: {
        pose: [0.02, 0.32, 0, -0.55, 0.25, 1, 1.05],
        pin: [0.08, 0.37, 0.09],
        meshes: [coil],
        demo: true,
      },
      control_arm: {
        pose: [-0.14, -0.26, 0, -0.35, 0.62, 1, 1.25],
        pin: [-0.24, -0.3, 0.13],
        meshes: [arm],
        demo: true,
      },
    },
    through: {
      shock_absorber: [coil, road, tower],
      spring: [road, tower],
      control_arm: [road],
    },
    update({ phase, demo, data }) {
      const bump =
        demo === null ? 0 : 0.085 * Math.exp(-1.5 * demo) * Math.sin(8 * demo);
      const up = 0.008 * Math.sin(phase * 2.2) + bump;
      low.position.y = up;
      coil.scale.y = TOP - SEAT - up;
      wire.updateMatrix();
      arm.rotation.z = Math.asin(up / ARM);
      road.rotation.z = -phase * 2;
      data.travel = up.toFixed(3);
    },
  };
}
