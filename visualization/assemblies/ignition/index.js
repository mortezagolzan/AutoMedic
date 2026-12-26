import * as T from "three";
import { V, box, cyl, group, line, mesh, shade } from "../../shapes.js";
import { ease } from "../../animations/index.js";
import { mat } from "../../materials/index.js";

export function build(m) {
  const {
    black,
    chrome,
    dark,
    alloy,
    iron,
    brown,
    amber,
    ceramic,
    rubber,
    head,
    gold,
    cover,
  } = m;
  const coilMat = mat(0xe96528, 0.23, 0.36);
  const engine = group();
  const base = group(engine);
  function gasket(y, w, d, m) {
    box(base, m, 0, y, 0, w, 0.012, d, 0.005);
  }
  box(base, head, 0, -0.136, 0, 0.744, 0.21, 0.371, 0.023);
  for (let i = 0; i < 4; i++) gasket(-0.212 + i * 0.037, 0.754, 0.386, iron);
  gasket(-0.043, 0.775, 0.404, black);
  gasket(-0.033, 0.778, 0.404, chrome);
  box(base, cover, 0, -0.003, 0, 0.744, 0.065, 0.38, 0.028);
  for (const s of [-1, 1]) {
    box(base, cover, 0, 0.026, s * 0.125, 0.744, 0.084, 0.093, 0.028);
    for (let j = 0; j < 4; j++)
      box(
        base,
        dark,
        0,
        0.066,
        s * (0.1 + 0.014 * j),
        0.672,
        0.012,
        0.008,
        0.003,
      );
    for (let i = 0; i <= 4; i++) {
      const x = -0.321 + i * 0.16;
      cyl(base, black, x, 0.034, 0.178 * s, 0.019, 0.018);
      cyl(base, chrome, x, 0.046, 0.178 * s, 0.011, 0.015, 6);
    }
  }
  for (let j = 0; j < 4; j++) {
    let x = -0.236 + 0.157 * j;
    line(
      base,
      iron,
      [
        [x, -0.124, 0.147],
        [x, -0.102, 0.238],
        [x, -0.091, 0.28],
        [x, -0.139, 0.343],
        [x, -0.24, 0.354],
      ],
      0.046,
    );
    for (let k = 0; k < 3; k++)
      box(
        base,
        alloy,
        x,
        -0.111,
        0.203 + 0.012 * k,
        0.097,
        0.099,
        0.006,
        0.002,
      );
  }
  box(base, dark, 0, -0.23, 0.34, 0.696, 0.089, 0.096, 0.03);
  box(base, black, 0, 0.073, -0.218, 0.736, 0.037, 0.034, 0.012);
  for (let i = 0; i < 2; i++)
    line(
      base,
      black,
      [
        [-0.36, -0.036 + i * 0.036, -0.11],
        [-0.436, 0.003 + i * 0.04, -0.133],
        [-0.45, 0.022 + i * 0.032, -0.19],
        [-0.365, 0.065 + i * 0.016, -0.22],
      ],
      0.013,
    );
  cyl(base, black, 0.304, 0.083, 0.122, 0.047, 0.032);
  box(base, black, 0.304, 0.104, 0.122, 0.079, 0.017, 0.021, 0.005);
  box(base, amber, 0.304, 0.114, 0.122, 0.035, 0.003, 0.009);
  let lift,
    plug,
    boot,
    wire,
    port = -0.079;
  for (let i = 0; i < 4; i++) {
    const x = port + 0.157 * (i - 1),
      chosen = i === 1;
    const socket = group(base, x, 0.034, 0);
    cyl(socket, iron, 0, 0, 0, 0.058, 0.024);
    cyl(socket, black, 0, 0.012, 0, 0.047, 0.003);
    const coil = group(base, x, 0.04, 0);
    if (chosen) lift = coil;
    let m = chosen ? coilMat : rubber;
    cyl(coil, rubber, 0, -0.049, 0, 0.022, 0.15);
    cyl(coil, black, 0, -0.114, 0, 0.026, 0.039);
    for (let k = 0; k < 3; k++)
      cyl(coil, dark, 0, -0.09 + k * 0.011, 0, 0.025, 0.005);
    cyl(coil, dark, 0, 0.014, 0, 0.042, 0.026);
    box(coil, m, 0, 0.058, 0, 0.102, 0.068, 0.099, 0.014);
    box(coil, black, 0, 0.093, 0, 0.076, 0.006, 0.068, 0.003);
    box(coil, m, 0, 0.097, 0, 0.064, 0.005, 0.055, 0.002);
    for (let k = 0; k < 3; k++)
      box(
        coil,
        chosen ? brown : dark,
        -0.018 + k * 0.018,
        0.101,
        0,
        0.005,
        0.006,
        0.033,
        0.002,
      );
    box(coil, m, 0.049, 0.049, 0.032, 0.05, 0.02, 0.029, 0.004);
    cyl(coil, alloy, 0.064, 0.065, 0.031, 0.011, 0.013, 6);
    box(coil, black, 0, 0.06, -0.066, 0.054, 0.042, 0.06, 0.008);
    const lead = group(base, x, 0, 0);
    if (chosen) wire = lead;
    box(lead, dark, 0, 0.1, -0.104, 0.042, 0.033, 0.046, 0.007);
    box(lead, chosen ? amber : iron, 0, 0.116, -0.102, 0.025, 0.006, 0.018);
    line(
      lead,
      rubber,
      [
        [0, 0.105, -0.114],
        [0, 0.109, -0.17],
        [0, 0.085, -0.21],
      ],
      0.011,
    );
  }
  plug = group(engine, port, -0.12, 0);
  cyl(plug, ceramic, 0, 0, 0, 0.017, 0.087);
  for (let j = 0; j < 6; j++)
    cyl(plug, ceramic, 0, 0.0005 + 0.006 * j, 0, 0.02, 0.0038);
  cyl(plug, alloy, 0, 0.051, 0, 0.009, 0.021);
  cyl(plug, chrome, 0, 0.061, 0, 0.011, 0.009);
  cyl(plug, alloy, 0, -0.039, 0, 0.023, 0.015);
  cyl(plug, chrome, 0, -0.052, 0, 0.027, 0.021, 6);
  cyl(plug, iron, 0, -0.066, 0, 0.023, 0.009);
  cyl(plug, gold, 0, -0.073, 0, 0.026, 0.005);
  cyl(plug, iron, 0, -0.098, 0, 0.016, 0.046);
  for (let j = 0; j < 11; j++)
    cyl(plug, chrome, 0, -0.078 - 0.0039 * j, 0, 0.018, 0.0021);
  cyl(plug, ceramic, 0, -0.12, 0, 0.009, 0.014);
  cyl(plug, alloy, 0, -0.13, 0, 0.003, 0.009);
  line(
    plug,
    iron,
    [
      [0.014, -0.114, 0],
      [0.014, -0.136, 0],
      [0.011, -0.141, 0],
      [0, -0.141, 0],
    ],
    0.0027,
  );
  const dash = mesh(
    engine,
    new T.BufferGeometry().setFromPoints([V(port, 0.052, 0), V(port, 0.61, 0)]),
    new T.LineDashedMaterial({
      color: 0x007d71,
      dashSize: 0.009,
      gapSize: 0.009,
    }),
  );
  engine.remove(dash);
  const guide = new T.Line(dash.geometry, dash.material);
  guide.computeLineDistances();
  engine.add(guide);
  shade(base, 0, -0.292, 0.03, 1.12, 0.8);
  function raise(x) {
    const f = ease(x),
      b = ease(x - 1);
    lift.position.y = 0.04 + 0.291 * f + 0.256 * b;
    plug.position.y = -0.12 + 0.414 * b;
    plug.visible = b > 0.012;
    guide.visible = x > 0.24;
    guide.geometry.attributes.position.setY(1, lift.position.y - 0.128);
    guide.geometry.attributes.position.needsUpdate = true;
    guide.computeLineDistances();
    wire.position.z = -f * 0.067;
  }
  return {
    root: engine,
    spread: 1.35,
    farthest: 2.1,
    start: "engine",
    parts: {
      engine: {
        pose: [0, -0.093, 0.055, 0.45, 0.88, 1, 1.64],
        pin: () => [port, lift.position.y + 0.09, 0.036],
        meshes: [base],
        opened: 0,
      },
      coil: {
        pose: [port, 0.204, 0, 0.6, 0.36, 1, 1.08],
        pin: () => [port, lift.position.y + 0.09, 0.036],
        meshes: [lift],
        opened: 1,
      },
      spark_plug: {
        pose: [port, 0.27, 0, 0.35, 0.085, 1, 0.737],
        pin: () => [port, plug.position.y, 0.017],
        meshes: [plug],
        opened: 2,
      },
    },
    limits: () => [0.01, 1.84, Infinity],
    update: ({ opened, data }) => {
      raise(opened);
      data.lifted = opened.toFixed(2);
    },
  };
}
