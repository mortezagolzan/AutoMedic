import * as T from "three";
import {
  box,
  circle,
  cylinder,
  group,
  mesh,
  pi,
  ringGeo,
  shade,
  tau,
  tor,
} from "../../shapes.js";
import { ease } from "../../animations/index.js";
import { mat } from "../../materials/index.js";
import { wheel as roadWheel } from "../wheel.js";

const BALLS = 11;

// The wheel, hub and bearing share one axis (z) and slide apart to show each one.
export function build(m) {
  const { black, chrome, iron, dark, blue, orange, disc } = m;
  const root = group();
  const road = group(root);
  roadWheel(road, m);

  const hub = group(root);
  cylinder(hub, blue, 0, 0, 0.036, 0.083, 0.014);
  cylinder(hub, blue, 0, 0, 0.05, 0.036, 0.03);
  ringGeo(hub, dark, 0.018, 0.028, 0.066, 0.004);
  cylinder(hub, blue, 0, 0, 0, 0.034, 0.075);
  circle(hub, 5, (g) => {
    cylinder(g, chrome, 0, 0.056, 0.066, 0.0072, 0.055, 24);
    for (let i = 0; i < 6; i++)
      tor(g, iron, 0, 0.056, 0.058 + i * 0.006, 0.0072, 0.0006);
  });

  // The outer ring stays still. The balls travel at a little under half the hub's speed.
  const bearing = group(root, 0, 0, -0.03);
  const outer = group(bearing),
    inner = group(bearing),
    cage = group(bearing);
  for (const z of [-0.02, 0.02]) ringGeo(outer, disc, 0.074, 0.092, z, 0.022);
  ringGeo(outer, disc, 0.08, 0.092, 0, 0.02);
  ringGeo(outer, iron, 0.092, 0.094, 0, 0.05);
  ringGeo(inner, chrome, 0.036, 0.05, 0, 0.066);
  ringGeo(cage, orange, 0.0595, 0.0645, 0.0135, 0.003);
  ringGeo(cage, orange, 0.0595, 0.0645, -0.0135, 0.003);
  for (let i = 0; i < BALLS; i++) {
    const a = (i * tau) / BALLS;
    mesh(
      cage,
      new T.SphereGeometry(0.0122, 28, 18),
      chrome,
      0.062 * Math.cos(a),
      0.062 * Math.sin(a),
      0,
    );
  }
  // A mark on the inner ring makes its turning visible.
  box(inner, orange, 0, 0.043, 0.0335, 0.004, 0.012, 0.002);

  const knuckle = group(root, 0, 0, -0.05);
  ringGeo(knuckle, iron, 0.095, 0.118, 0, 0.055);
  for (const a of [0.5, 2.1, 3.7, 5.3]) {
    const g = group(knuckle);
    g.rotation.z = a;
    box(g, iron, 0, 0.135, -0.004, 0.05, 0.06, 0.04, 0.01);
    cylinder(g, chrome, 0, 0.145, 0.02, 0.012, 0.014, 6);
  }
  box(knuckle, iron, 0, -0.2, -0.02, 0.06, 0.15, 0.036, 0.012);
  box(knuckle, iron, 0, 0.21, -0.02, 0.06, 0.16, 0.036, 0.012);
  shade(root, 0, -0.32, 0.05, 1.2, 0.8);

  const at = (z) => () => [0.05, 0.06, z()];
  return {
    root,
    spread: 1.15,
    farthest: 2.3,
    start: "tire",
    playing: true,
    parts: {
      tire: {
        pose: [0, 0, 0, -0.45, 0.2, 1, 1.45],
        pin: () => [0.19, 0.19, road.position.z + 0.1],
        meshes: [road],
        opened: 0,
      },
      wheel_hub: {
        pose: [0, 0, 0.09, -0.95, 0.32, 0.6, 0.8],
        pin: at(() => hub.position.z + 0.05),
        meshes: [hub],
        opened: 1,
      },
      wheel_bearing: {
        pose: [0, 0, 0.06, -0.75, 0.3, 0.8, 0.72],
        pin: at(() => bearing.position.z + 0.03),
        meshes: [outer, inner],
        opened: 2,
      },
    },
    through: { wheel_hub: [road], wheel_bearing: [road, hub] },
    update({ phase, opened, data }) {
      const f = ease(opened),
        b = ease(opened - 1);
      road.position.z = -0.03 + 0.55 * f + 0.3 * b;
      hub.position.z = 0.1 * f + 0.14 * b;
      bearing.position.z = -0.03 + 0.05 * b;
      const turn = -phase * 1.6;
      road.rotation.z = hub.rotation.z = inner.rotation.z = turn;
      cage.rotation.z = turn * 0.4;
      data.wheel = turn.toFixed(3);
      data.opened = opened.toFixed(2);
    },
  };
}
