import * as T from "three";
import { box, circle, cylinder, mesh, ringGeo, tor } from "../shapes.js";

/** A road wheel around the z axis, 0.314 in radius. */
export function wheel(p, { tire, black, dark, alloy, chrome }) {
  let prof = [
    [0.205, -0.079],
    [0.216, -0.101],
    [0.266, -0.104],
    [0.292, -0.095],
    [0.307, -0.079],
    [0.314, -0.069],
    [0.314, 0.069],
    [0.307, 0.079],
    [0.292, 0.095],
    [0.266, 0.104],
    [0.216, 0.101],
    [0.205, 0.079],
    [0.205, -0.079],
  ];
  mesh(
    p,
    new T.LatheGeometry(
      prof.map((v) => new T.Vector2(...v)),
      88,
    ),
    tire,
  ).rotation.x = Math.PI / 2;
  for (let z of [-0.058, -0.021, 0.021, 0.058])
    tor(p, black, 0, 0, z, 0.313, 0.0025);
  for (let rad of [0.228, 0.237, 0.285]) tor(p, black, 0, 0, 0.101, rad, 0.002);
  ringGeo(p, dark, 0.196, 0.209, 0, 0.18);
  tor(p, alloy, 0, 0, 0.093, 0.208, 0.008);
  circle(p, 5, (g) => {
    for (let s of [-1, 1]) {
      let spoke = box(
        g,
        alloy,
        0.023 * s,
        0.123,
        0.095,
        0.022,
        0.165,
        0.027,
        0.006,
      );
      spoke.rotation.z = -s * 0.24;
      spoke.rotation.x = -0.045;
    }
    box(g, dark, 0, 0.112, 0.084, 0.028, 0.173, 0.014, 0.003);
  });
  cylinder(p, alloy, 0, 0, 0.093, 0.063, 0.038);
  cylinder(p, black, 0, 0, 0.115, 0.03, 0.008);
  circle(p, 5, (g) => {
    cylinder(g, dark, 0, 0.045, 0.113, 0.011, 0.004);
    cylinder(g, chrome, 0, 0.045, 0.116, 0.007, 0.006, 6);
  });
}
