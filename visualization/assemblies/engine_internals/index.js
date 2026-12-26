import * as T from "three";
import {
  box,
  cyl,
  cylinder,
  group,
  mesh,
  pi,
  plate,
  ringGeo,
  shade,
  tau,
  tor,
} from "../../shapes.js";
import { mat } from "../../materials/index.js";

const DEG = pi / 180,
  THROW = 0.075,
  ROD = 0.235,
  LOW = -0.26,
  GAP = 0.215;
// Where each cylinder is in the four strokes. Cylinders fire in the order 1, 3, 4, 2.
const LAG = [0, 540, 180, 360];
/** How far a valve is open at `at` degrees, when its stroke starts at `from`. */
const lift = (at, from) => {
  const x = (at - from + 720) % 720;
  return x < 180 ? Math.sin(x * DEG) ** 2 : 0;
};

export function build(m) {
  const { chrome, iron, alloy, dark, orange, gold, blue, black, disc } = m;
  const root = group();
  const x = (i) => (i - 1.5) * GAP;

  // A clear block, so that everything inside can be seen.
  const block = group(root);
  for (let i = 0; i < 4; i++) {
    const wall = mesh(
      block,
      new T.CylinderGeometry(0.094, 0.094, 0.3, 48, 1, true),
      m.clear,
      x(i),
      0.045,
      0,
    );
    wall.renderOrder = 2;
    ringGeo(
      group(block, x(i), 0.196, 0),
      alloy,
      0.09,
      0.1,
      0,
      0.006,
    ).parent.rotation.x = pi / 2;
  }
  box(block, m.shell, 0, -0.02, 0, 0.92, 0.42, 0.31, 0.02).renderOrder = 3;
  box(block, m.shell, 0, -0.35, 0, 0.92, 0.2, 0.31, 0.03).renderOrder = 3;

  // Crankshaft along x. Each crank pin sits at its cylinder's own angle.
  const crank = group(root, 0, LOW, 0);
  const along = (p, mt, at, y, z, rad, d, n) => {
    const q = cyl(p, mt, at, y, z, rad, d, n);
    q.rotation.z = pi / 2;
    return q;
  };
  for (let i = 0; i < 5; i++)
    along(crank, chrome, (i - 2) * GAP, 0, 0, 0.036, 0.055);
  for (let i = 0; i < 4; i++) {
    const g = group(crank);
    g.rotation.x = -LAG[i] * DEG;
    along(g, chrome, x(i), THROW, 0, 0.03, 0.07);
    for (const s of [-1, 1]) {
      const web = group(g, x(i) + s * 0.052, 0, 0);
      web.rotation.y = pi / 2;
      plate(
        web,
        blue,
        [
          [-0.036, 0.1],
          [0.036, 0.1],
          [0.05, 0.02],
          [0.092, -0.02],
          [0.085, -0.075],
          [0.045, -0.108],
          [-0.045, -0.108],
          [-0.085, -0.075],
          [-0.092, -0.02],
          [-0.05, 0.02],
        ],
        0.022,
        [],
        0.005,
      );
    }
  }
  along(crank, blue, -0.52, 0, 0, 0.1, 0.045);
  along(crank, dark, -0.546, 0, 0, 0.04, 0.02, 6);
  along(crank, iron, 0.51, 0, 0, 0.15, 0.03, 72);
  along(crank, dark, 0.53, 0, 0, 0.05, 0.02);

  const pistons = LAG.map((_, i) => {
    const p = group(root, x(i), 0, 0);
    cyl(p, orange, 0, 0.012, 0, 0.088, 0.085);
    for (const y of [0.04, 0.025, 0.01])
      tor(p, black, 0, y, 0, 0.0885, 0.0028).rotation.x = pi / 2;
    along(p, chrome, 0, -0.008, 0, 0.02, 0.12);
    const rod = group(p, 0, -0.008, 0);
    box(rod, alloy, 0, -ROD / 2, 0, 0.026, ROD - 0.05, 0.034, 0.006);
    const ring = (y, rad) => {
      const g = group(rod, 0, y, 0);
      g.rotation.y = pi / 2;
      ringGeo(g, alloy, rad * 0.65, rad, 0, 0.04);
    };
    ring(0, 0.032);
    ring(-ROD, 0.048);
    const fire = mesh(
      root,
      new T.CylinderGeometry(0.084, 0.084, 1, 32),
      new T.MeshBasicMaterial({
        color: 0xff8a1f,
        transparent: true,
        opacity: 0,
        depthWrite: false,
      }),
      x(i),
      0,
      0,
    );
    return { p, rod, fire };
  });

  // Two valves for each cylinder, pushed down by lobes on two camshafts.
  const valves = group(root),
    cams = [];
  for (const [z, from] of [
    [-0.046, 180],
    [0.046, 360],
  ]) {
    const cam = group(root, 0, 0.44, z);
    along(cam, disc, 0, 0, 0, 0.014, 0.9);
    for (let i = 0; i < 4; i++) {
      const v = group(valves, x(i), 0.2, z);
      cyl(v, gold, 0, 0, 0, 0.038, 0.009);
      cyl(v, gold, 0, 0.012, 0, 0.018, 0.018);
      cyl(v, gold, 0, 0.1, 0, 0.0075, 0.2);
      cyl(v, chrome, 0, 0.202, 0, 0.024, 0.012);
      const coil = group(root, x(i), 0.3, z);
      for (let k = 0; k < 5; k++)
        tor(coil, iron, 0, (k + 0.5) / 5, 0, 0.02, 0.0028).rotation.x = pi / 2;
      const lobe = group(cam, x(i), 0, 0);
      // The lobe points down when its valve is fully open, at half the crank's speed.
      lobe.rotation.x = pi - ((from + 90 + LAG[i]) * DEG) / 2;
      along(lobe, disc, 0, 0, 0, 0.023, 0.04);
      along(lobe, disc, 0, 0.018, 0, 0.0145, 0.04);
      cams.push({ v, coil, i, from });
    }
    cams.push({ cam });
    along(cam, dark, -0.5, 0, 0, 0.044, 0.022, 28);
  }
  const loop = [
    [-0.5, 0.485],
    [-0.5, LOW - 0.07],
  ];
  box(root, black, loop[0][0], 0.1, 0.082, 0.02, 0.7, 0.008);
  box(root, black, loop[0][0], 0.1, -0.082, 0.02, 0.7, 0.008);
  box(root, black, loop[0][0], 0.485, 0, 0.02, 0.008, 0.12, 0.003);
  shade(root, 0, -0.47, 0, 1.4, 0.7);

  return {
    root,
    spread: 1.3,
    farthest: 2.6,
    start: [0, 0.02, 0, 0.55, 0.28, 1, 1.85],
    playing: true,
    parts: {
      piston: {
        pose: [0, -0.02, 0, 0.42, 0.2, 1, 1.35],
        pin: () => [x(2), pistons[2].p.position.y, 0.09],
        meshes: pistons.map((q) => q.p),
      },
      crankshaft: {
        pose: [0, LOW + 0.06, 0, 0.5, 0.18, 1, 1.45],
        pin: [x(1), LOW - 0.02, 0.09],
        meshes: [crank],
      },
      valves: {
        pose: [0, 0.27, 0, 0.45, 0.24, 1, 1.05],
        pin: [x(2), 0.25, 0.09],
        meshes: [valves],
      },
    },
    through: { piston: [block], crankshaft: [block], valves: [block] },
    update({ phase, data }) {
      // Slow motion. A real engine idles about ten times a second.
      const turn = (phase * 150) % 720;
      crank.rotation.x = turn * DEG;
      pistons.forEach(({ p, rod, fire }, i) => {
        const at = (turn - LAG[i] + 720) % 720,
          a = at * DEG;
        const side = THROW * Math.sin(a);
        const pin = LOW + THROW * Math.cos(a) + Math.sqrt(ROD ** 2 - side ** 2);
        p.position.y = pin + 0.008;
        rod.rotation.x = -Math.asin(side / ROD);
        const burn = at < 180 ? 1 - at / 180 : 0;
        const crown = p.position.y + 0.055;
        fire.material.opacity = 0.75 * burn;
        fire.visible = burn > 0;
        fire.scale.y = Math.max(0.004, 0.196 - crown);
        fire.position.y = (0.196 + crown) / 2;
      });
      for (const c of cams) {
        if (c.cam) {
          c.cam.rotation.x = (turn * DEG) / 2;
          continue;
        }
        const open = lift((turn - LAG[c.i] + 720) % 720, c.from);
        c.v.position.y = 0.2 - 0.022 * open;
        c.coil.position.y = 0.3;
        c.coil.scale.y = 0.1 - 0.022 * open;
      }
      data.piston = pistons[0].p.position.y.toFixed(3);
    },
  };
}
