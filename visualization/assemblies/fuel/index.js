import * as T from "three";
import {
  V,
  box,
  cyl,
  cylinder,
  group,
  lathe,
  mesh,
  pi,
  rod,
  shade,
  tor,
} from "../../shapes.js";
import { flow } from "../../animations/index.js";
import { light, mat } from "../../materials/index.js";

export function build(m) {
  const { black, chrome, iron, alloy, dark, orange, blue, disc, head, green } =
    m;
  const root = group();
  const x = (i) => -0.86 + i * 0.17;

  // The engine's intake side, clear enough to see the spray.
  const intake = group(root);
  box(intake, m.shell, x(1.5), -0.14, 0, 0.74, 0.24, 0.3, 0.02);
  box(root, head, x(1.5), -0.31, 0, 0.78, 0.1, 0.34, 0.02);
  for (let i = 0; i < 4; i++) {
    const port = mesh(
      intake,
      new T.CylinderGeometry(0.058, 0.058, 0.23, 40, 1, true),
      m.clear,
      x(i),
      -0.14,
      0,
    );
    port.renderOrder = 2;
    cyl(root, iron, x(i), -0.015, 0, 0.036, 0.02);
  }

  const rail = group(root);
  rod(rail, disc, [x(0) - 0.09, 0.2, 0], [x(3) + 0.09, 0.2, 0], 0.036);
  for (const at of [x(0) - 0.1, x(3) + 0.1])
    rod(rail, dark, [at - 0.015, 0.2, 0], [at + 0.015, 0.2, 0], 0.04, 6);
  for (const i of [0.5, 2.5]) {
    box(rail, disc, x(i), 0.165, -0.06, 0.05, 0.014, 0.13, 0.004);
    cyl(rail, chrome, x(i), 0.178, -0.1, 0.014, 0.018, 6);
  }
  cylinder(rail, dark, x(1.5), 0.2, 0.045, 0.02, 0.05, 6);

  const injectors = group(root);
  const mist = new T.MeshBasicMaterial({
    color: 0xffb52e,
    transparent: true,
    depthWrite: false,
    side: T.DoubleSide,
  });
  const jets = Array.from({ length: 4 }, (_, i) => {
    const g = group(injectors, x(i), 0, 0);
    cyl(g, black, 0, 0.158, 0, 0.022, 0.02);
    cyl(g, chrome, 0, 0.138, 0, 0.018, 0.03);
    cyl(g, orange, 0, 0.082, 0, 0.032, 0.09);
    cyl(g, chrome, 0, 0.022, 0, 0.02, 0.04);
    cyl(g, black, 0, 0.003, 0, 0.0225, 0.011);
    cyl(g, chrome, 0, -0.032, 0, 0.0125, 0.05);
    const plug = box(g, dark, 0, 0.105, 0.045, 0.036, 0.034, 0.05, 0.006);
    plug.rotation.x = -0.35;
    const cone = mesh(
      root,
      new T.ConeGeometry(0.046, 0.17, 32, 1, true),
      mist.clone(),
      x(i),
      -0.145,
      0,
    );
    const drops = Array.from({ length: 12 }, (_, k) => {
      const d = mesh(root, new T.SphereGeometry(0.0055, 8, 6), light(0xffa51f));
      const a = k * 2.4;
      d.userData = {
        a,
        r: 0.012 + 0.034 * ((k * 0.37) % 1),
        k: k / 12,
        x: x(i),
      };
      return d;
    });
    return { cone, drops };
  });

  // The tank, with the pump standing in the fuel.
  const tank = group(root, 0.45, -0.06, 0);
  const walls = group(tank);
  box(walls, m.clear, 0, 0, 0, 0.66, 0.42, 0.42, 0.06).renderOrder = 3;
  box(
    tank,
    mat(0xe9a93a, 0.05, 0.2, 0.3),
    0,
    -0.085,
    0,
    0.62,
    0.21,
    0.38,
    0.03,
  ).renderOrder = 1;
  const pump = group(tank, -0.08, 0, 0);
  cyl(pump, blue, 0, -0.035, 0, 0.056, 0.2);
  cyl(pump, dark, 0, 0.072, 0, 0.047, 0.02);
  cyl(pump, dark, 0, -0.142, 0, 0.047, 0.018);
  box(pump, black, 0.045, -0.17, 0, 0.17, 0.02, 0.1, 0.008);
  for (const s of [-1, 1])
    rod(pump, chrome, [0.07 * s, -0.16, -0.04], [0.07 * s, 0.2, -0.04], 0.0065);
  cyl(pump, chrome, 0, 0.13, 0, 0.012, 0.11);
  cyl(pump, dark, 0, 0.216, 0, 0.125, 0.018);
  tor(pump, black, 0, 0.226, 0, 0.115, 0.008).rotation.x = pi / 2;
  for (let i = 0; i < 8; i++)
    cyl(
      pump,
      chrome,
      0.102 * Math.cos((i * pi) / 4),
      0.23,
      0.102 * Math.sin((i * pi) / 4),
      0.008,
      0.01,
      6,
    );
  box(pump, green, 0.045, 0.24, 0.035, 0.05, 0.035, 0.035, 0.006);
  const filler = rod(
    tank,
    dark,
    [0.27, 0.13, -0.05],
    [0.42, 0.36, -0.1],
    0.034,
  );
  filler.renderOrder = 1;
  rod(tank, black, [0.415, 0.352, -0.098], [0.432, 0.378, -0.104], 0.046);

  // Fuel travels from the pump to the rail.
  const line = new T.CatmullRomCurve3(
    [
      [0.37, 0.16, 0],
      [0.37, 0.27, 0],
      [0.28, 0.34, 0.02],
      [0.05, 0.35, 0.03],
      [-0.12, 0.28, 0.02],
      [-0.25, 0.2, 0],
    ].map((p) => V(...p)),
  );
  mesh(
    root,
    new T.TubeGeometry(line, 80, 0.018, 16),
    mat(0x26343c, 0.05, 0.5, 0.4),
  );
  const fuel = Array.from({ length: 13 }, () =>
    mesh(root, new T.SphereGeometry(0.0095, 12, 8), light(0xffb52e)),
  );
  shade(root, -0.15, -0.37, 0, 2, 0.9);

  return {
    root,
    spread: 1.85,
    farthest: 2.9,
    start: [-0.13, 0, 0, 0.25, 0.3, 1, 1.85],
    playing: true,
    parts: {
      fuel_injector: {
        pose: [x(1.5), 0, 0, 0.3, 0.18, 1, 1.2],
        pin: [x(2), 0.09, 0.035],
        meshes: [injectors],
      },
      fuel_pump: {
        pose: [0.4, 0, 0, 0.12, 0.3, 1, 1.3],
        pin: [0.39, -0.06, 0.06],
        meshes: [pump],
      },
      fuel_rail: {
        pose: [x(1.5), 0.13, 0, 0.35, 0.5, 1, 1.25],
        pin: [x(2.4), 0.215, 0.03],
        meshes: [rail],
      },
    },
    through: { fuel_pump: [walls] },
    update({ phase }) {
      flow(fuel, line, phase * 0.28);
      // Bursts in firing order: 1, 3, 4, 2.
      jets.forEach(({ cone, drops }, i) => {
        const at = (phase * 0.8 - [0, 0.75, 0.25, 0.5][i] + 4) % 1;
        const burst = at < 0.3 ? Math.sin((at / 0.3) * pi) : 0;
        cone.material.opacity = 0.34 * burst;
        cone.visible = burst > 0.01;
        for (const d of drops) {
          const { a, r, k } = d.userData,
            f = (at / 0.36) * 1.25 - k * 0.25;
          d.visible = f > 0 && f < 1;
          d.position.set(
            d.userData.x + r * f * Math.cos(a),
            -0.06 - 0.17 * f,
            r * f * Math.sin(a),
          );
        }
      });
    },
  };
}
