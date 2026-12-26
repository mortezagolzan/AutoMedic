import * as T from "three";
import {
  V,
  box,
  cyl,
  group,
  line,
  mesh,
  pi,
  ringGeo,
  rod,
  shade,
  tor,
} from "../../shapes.js";
import { flow } from "../../animations/index.js";
import { light, mat } from "../../materials/index.js";

const CAT = -0.32,
  MUF = 0.56;

export function build(m) {
  const { black, chrome, iron, alloy, dark, blue, disc, gold, head } = m;
  const root = group();
  const tube = (p, pts, rad, mt) =>
    mesh(
      p,
      new T.TubeGeometry(
        new T.CatmullRomCurve3(pts.map((a) => V(...a))),
        60,
        rad,
        24,
      ),
      mt,
    );
  // A turned shell lying along x.
  const shell = (p, mt, rows, squash = 1) => {
    const g = new T.LatheGeometry(
      rows.map(([x, y]) => new T.Vector2(y, x)),
      64,
    );
    const q = mesh(p, g, mt);
    q.rotation.z = -pi / 2;
    q.scale.z = squash;
    return q;
  };

  // Four pipes from the engine join into one.
  box(root, head, -1.02, 0.16, 0, 0.04, 0.13, 0.62, 0.01);
  for (let i = 0; i < 4; i++) {
    const z = -0.225 + i * 0.15;
    tube(
      root,
      [
        [-1, 0.16, z],
        [-0.92, 0.15, z],
        [-0.84, 0.06, z * 0.62],
        [-0.74, 0, z * 0.13],
      ],
      0.032,
      iron,
    );
    for (const dy of [-0.045, 0.045])
      rod(
        root,
        chrome,
        [-1, 0.16 + dy, z + 0.045],
        [-0.985, 0.16 + dy, z + 0.045],
        0.011,
        6,
      );
  }
  const pipe = (a, b) => rod(root, iron, [a, 0, 0], [b, 0, 0], 0.043);
  pipe(-0.77, CAT - 0.2);
  pipe(CAT + 0.2, MUF - 0.27);
  for (const x of [-0.7, 0.06]) {
    rod(root, dark, [x - 0.013, 0, 0], [x - 0.001, 0, 0], 0.074);
    rod(root, dark, [x + 0.001, 0, 0], [x + 0.013, 0, 0], 0.074);
    for (const s of [-1, 1])
      rod(
        root,
        chrome,
        [x - 0.028, 0, 0.06 * s],
        [x + 0.028, 0, 0.06 * s],
        0.0085,
        6,
      );
  }

  const cat = group(root, CAT, 0, 0),
    can = group(cat);
  shell(
    can,
    disc,
    [
      [-0.21, 0.044],
      [-0.135, 0.108],
      [-0.125, 0.112],
      [0.125, 0.112],
      [0.135, 0.108],
      [0.21, 0.044],
    ],
    0.8,
  );
  // The honeycomb is a round stack of thin tubes.
  const comb = group(cat);
  const cell = new T.CylinderGeometry(0.0088, 0.0088, 0.2, 6, 1, true);
  cell.rotateZ(pi / 2);
  const cells = [];
  for (let r = -7; r <= 7; r++)
    for (let c = -8; c <= 8; c++) {
      const z = (c + (r % 2 ? 0.5 : 0)) * 0.0158,
        y = r * 0.0137;
      if ((z / 0.8) ** 2 + y * y < 0.098 ** 2) cells.push([y, z]);
    }
  const honey = new T.InstancedMesh(cell, gold, cells.length);
  cells.forEach(([y, z], i) =>
    honey.setMatrixAt(i, new T.Matrix4().setPosition(0, y, z)),
  );
  comb.add(honey);

  const muffler = group(root, MUF, 0, 0),
    drum = group(muffler),
    inside = group(muffler);
  shell(
    drum,
    alloy,
    [
      [-0.262, 0.044],
      [-0.255, 0.12],
      [-0.24, 0.142],
      [0.24, 0.142],
      [0.255, 0.12],
      [0.262, 0.044],
    ],
    0.72,
  );
  for (const x of [-0.24, 0.24]) {
    const seam = tor(drum, alloy, x, 0, 0, 0.142, 0.006);
    seam.rotation.y = pi / 2;
    seam.scale.x = 0.72;
  }
  for (const x of [-0.09, 0.09]) {
    const wall = rod(
      inside,
      disc,
      [x - 0.004, 0, 0],
      [x + 0.004, 0, 0],
      0.134,
      48,
    );
    wall.scale.z = 0.72;
  }
  // The pipes overlap, so the gas has to turn back on itself.
  for (const [a, b, y] of [
    [-0.27, 0.15, 0.03],
    [-0.16, 0.16, -0.07],
    [-0.15, 0.27, 0.03],
  ].map((q, i) => (i === 2 ? [-0.02, 0.27, 0.085] : q)))
    mesh(
      inside,
      new T.CylinderGeometry(0.025, 0.025, b - a, 24, 1, true),
      chrome,
      (a + b) / 2,
      y,
      0,
    ).rotation.z = pi / 2;
  tube(
    root,
    [
      [MUF + 0.26, 0.06, 0],
      [MUF + 0.34, 0.05, 0],
      [MUF + 0.42, 0.03, 0.01],
      [MUF + 0.52, 0.02, 0.02],
    ],
    0.036,
    chrome,
  );
  for (const x of [MUF - 0.15, MUF + 0.15]) {
    rod(root, black, [x, 0.13, 0], [x, 0.22, 0], 0.012);
    box(root, m.rubber, x, 0.24, 0, 0.05, 0.05, 0.028, 0.01);
  }

  const sensors = group(root);
  for (const x of [CAT - 0.27, CAT + 0.27]) {
    const g = group(sensors, x, 0.035, 0.01);
    g.rotation.x = 0.35;
    cyl(g, iron, 0, 0.012, 0, 0.026, 0.02);
    cyl(g, chrome, 0, 0.034, 0, 0.026, 0.024, 6);
    cyl(g, blue, 0, 0.082, 0, 0.0185, 0.075);
    cyl(g, black, 0, 0.13, 0, 0.014, 0.024);
    cyl(g, chrome, 0, -0.02, 0, 0.01, 0.05);
    line(
      g,
      black,
      [
        [0, 0.14, 0],
        [0, 0.19, -0.01],
        [0.05, 0.23, -0.05],
        [0.12, 0.23, -0.1],
      ],
      0.0065,
    );
  }

  // Gas is drawn on the near side of the pipes so that it can be followed.
  const path = new T.CatmullRomCurve3(
    [
      [-0.98, 0.17, 0.115],
      [-0.84, 0.06, 0.09],
      [-0.72, 0.01, 0.058],
      [CAT - 0.2, 0, 0.056],
      [CAT - 0.1, 0.01, 0.1],
      [CAT + 0.1, 0.01, 0.1],
      [CAT + 0.2, 0, 0.056],
      [MUF - 0.28, 0, 0.056],
      [MUF - 0.15, 0.03, 0.045],
      [MUF + 0.14, 0.03, 0.04],
      [MUF + 0.17, -0.03, 0.04],
      [MUF + 0.12, -0.07, 0.04],
      [MUF - 0.12, -0.07, 0.04],
      [MUF - 0.16, -0.02, 0.045],
      [MUF - 0.12, 0.08, 0.05],
      [MUF + 0.2, 0.085, 0.045],
      [MUF + 0.3, 0.06, 0.05],
      [MUF + 0.52, 0.02, 0.05],
      [MUF + 0.68, 0.04, 0.05],
    ].map((p) => V(...p)),
  );
  const puffs = Array.from({ length: 46 }, () =>
    mesh(root, new T.SphereGeometry(0.0125, 12, 8), light(0xffffff, 0.9)),
  );
  const before = new T.Color(0xc2410c),
    after = new T.Color(0x4aa98d);
  shade(root, 0, -0.2, 0, 2.5, 0.8);

  return {
    root,
    spread: 2,
    farthest: 3.3,
    start: [0.03, 0.03, 0, -0.25, 0.4, 1, 2.1],
    playing: true,
    parts: {
      catalytic_converter: {
        pose: [CAT, 0.02, 0, -0.35, 0.35, 1, 1.05],
        pin: [CAT, 0.07, 0.07],
        meshes: [can],
      },
      muffler: {
        pose: [MUF + 0.03, 0.02, 0, 0.3, 0.32, 1, 1.25],
        pin: [MUF + 0.12, 0.11, 0.05],
        meshes: [drum],
      },
      oxygen_sensor: {
        pose: [CAT - 0.1, 0.06, 0, -0.3, 0.32, 1, 1.05],
        pin: [CAT - 0.27, 0.12, 0.06],
        meshes: [sensors],
      },
    },
    through: {
      catalytic_converter: [can],
      oxygen_sensor: [can],
      muffler: [drum],
    },
    update({ phase }) {
      flow(puffs, path, phase * 0.075);
      // Harmful gases, in red, change inside the converter.
      for (const p of puffs)
        p.material.color.copy(p.position.x < CAT ? before : after);
    },
  };
}
