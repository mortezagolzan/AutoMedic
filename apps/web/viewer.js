// Generic brake and ignition assemblies, drawn from simple shapes. Not a real vehicle.
// Ported from the project's own viewer reference. Three.js is MIT licensed.
import * as T from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";

const V = (...a) => new T.Vector3(...a),
  pi = Math.PI,
  tau = 2 * pi;
const ease = (x) => {
  const f = Math.min(1, Math.max(0, x));
  return f * f * (3 - 2 * f);
};
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));

/** Draw one assembly into `stage`. Throws if WebGL is unavailable. */
export function createViewer(
  stage,
  { parts, highlight, reduced, onPart, onPause, onLabel, onLost },
) {
  const scene = new T.Scene(),
    cam = new T.PerspectiveCamera(34, 1, 0.006, 60);
  const r = new T.WebGLRenderer({ antialias: true, alpha: true });
  const canvas = r.domElement;
  stage.prepend(canvas);
  r.setPixelRatio(Math.min(devicePixelRatio, 2));
  r.outputColorSpace = T.SRGBColorSpace;
  cam.position.set(-3, 2, 5);
  const ctrl = new OrbitControls(cam, canvas);
  ctrl.enablePan = false;
  ctrl.zoomSpeed = 0.8;
  // A finger can still scroll the chat up and down. Sideways drags turn the model.
  canvas.style.touchAction = "pan-y";
  function group(parent, x = 0, y = 0, z = 0) {
    let o = new T.Group();
    parent.add(o);
    o.position.set(x, y, z);
    return o;
  }
  const car = group(scene),
    body = group(car),
    wheel = group(car),
    brake = group(car, 0, 0, 0.027),
    caliper = group(brake),
    pads = group(brake),
    rotor = group(brake),
    engine = group(scene);
  function mat(color, metalness = 0.1, roughness = 0.4) {
    return new T.MeshStandardMaterial({
      color,
      metalness,
      roughness,
      side: T.DoubleSide,
    });
  }
  const paint = mat(0x377593, 0.52, 0.28),
    glass = mat(0x142532, 0.55, 0.2),
    black = mat(0x10191e, 0.25),
    chrome = mat(0xacb7bb, 0.65, 0.27),
    tire = mat(0x1a1e21, 0, 0.85),
    dark = mat(0x323942, 0.45),
    alloy = mat(0xa4afb8, 0.67, 0.25),
    disc = mat(0x899199, 0.74, 0.35),
    iron = mat(0x464f56, 0.6, 0.38),
    red = mat(0xbb1822, 0.3),
    lens = mat(0xcaf4ff, 0.35),
    orange = mat(0xff5b16, 0.23, 0.33),
    brown = mat(0x963311, 0.35),
    amber = mat(0xf8b942, 0.32);
  const cvs = document.createElement("canvas");
  cvs.width = 512;
  cvs.height = 256;
  const ctx = cvs.getContext("2d");
  let grad = ctx.createLinearGradient(0, 0, 0, 256);
  for (let [v, col] of [
    [0, "#a4b7c4"],
    [0.23, "#fbffff"],
    [0.33, "#dce6ee"],
    [0.445, "#788990"],
    [0.46, "#f5fbff"],
    [0.49, "#ffffff"],
    [0.51, "#243440"],
    [0.65, "#676d71"],
    [1, "#c9d4db"],
  ])
    grad.addColorStop(v, col);
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 512, 256);
  ctx.fillStyle = "#ffffff";
  for (let a of [31, 172, 232, 388]) ctx.fillRect(a, 44, 33, 74);
  let env = new T.CanvasTexture(cvs);
  env.mapping = T.EquirectangularReflectionMapping;
  env.colorSpace = T.SRGBColorSpace;
  scene.environment = env;
  scene.add(new T.HemisphereLight(0xf4faff, 0xb5ccda, 1.1));
  for (let [x, y, z, k] of [
    [-4, 6, 4, 1.65],
    [2, 3, -4, 1.3],
    [3, 1, 4, 0.45],
  ]) {
    let l = new T.DirectionalLight(0xfffaf2, k);
    l.position.set(x, y, z);
    scene.add(l);
  }
  function mesh(p, g, m, x = 0, y = 0, z = 0) {
    let q = new T.Mesh(g, m);
    q.position.set(x, y, z);
    p.add(q);
    return q;
  }
  function box(p, m, x, y, z, w, h, d, rad = 0) {
    return mesh(
      p,
      rad
        ? new RoundedBoxGeometry(w, h, d, 2, rad)
        : new T.BoxGeometry(w, h, d),
      m,
      x,
      y,
      z,
    );
  }
  function cylinder(p, m, x, y, z, rad, d, n = 64) {
    let q = mesh(p, new T.CylinderGeometry(rad, rad, d, n), m, x, y, z);
    q.rotation.x = pi / 2;
    return q;
  }
  function tor(p, m, x, y, z, rad, t, sc = 1) {
    let q = mesh(p, new T.TorusGeometry(rad, t, 8, 80), m, x, y, z);
    q.scale.y = sc;
    return q;
  }
  function line(p, m, pts, w = 0.004, sm = true) {
    const v = pts.map((a) => V(...a));
    let c = sm ? new T.CatmullRomCurve3(v) : new T.CurvePath();
    if (!sm)
      for (let j = 1; j < v.length; j++)
        c.add(new T.LineCurve3(v[j - 1], v[j]));
    return mesh(
      p,
      new T.TubeGeometry(c, Math.max(18, pts.length * 3), w, 6, false),
      m,
    );
  }
  function grid(p, m, n, k, pos) {
    let a = [],
      ii = [];
    for (let i = 0; i <= n; i++)
      for (let j = 0; j <= k; j++) {
        a.push(...pos(i / n, j / k));
        let u = i * (k + 1) + j;
        if (i * j) ii.push(u - k - 2, u - k - 1, u, u - k - 2, u, u - 1);
      }
    let g = new T.BufferGeometry();
    g.setAttribute("position", new T.Float32BufferAttribute(a, 3));
    g.setIndex(ii);
    g.computeVertexNormals();
    return mesh(p, g, m);
  }
  function poly(p, m, pts) {
    let g = new T.BufferGeometry();
    g.setAttribute("position", new T.Float32BufferAttribute(pts.flat(), 3));
    let ix = [];
    for (let i = 2; i < pts.length; i++) ix.push(0, i - 1, i);
    g.setIndex(ix);
    g.computeVertexNormals();
    return mesh(p, g, m);
  }
  function lerp(rows, x, col = 1) {
    let i = 1;
    while (i < rows.length - 1 && x > rows[i][0]) i++;
    let a = rows[i - 1],
      b = rows[i],
      v = Math.min(1, Math.max(0, (x - a[0]) / (b[0] - a[0])));
    return a[col] * (1 - v) + b[col] * v;
  }
  for (let s of [-1, 1]) {
    const q = group(caliper);
    q.rotation.z = 0.43 * s;
    cylinder(q, iron, 0.117, 0, -0.062, 0.015, 0.055, 18);
    for (let z of [-0.04, -0.048, -0.056, -0.064, -0.072])
      tor(q, black, 0.117, 0, z, 0.015, 0.002);
    cylinder(q, alloy, 0.117, 0, -0.093, 0.012, 0.016, 6);
  }
  tor(caliper, orange, 0.115, 0, -0.085, 0.029, 0.002);
  cylinder(caliper, iron, 0.115, 0, -0.088, 0.009, 0.008, 6);
  line(
    caliper,
    black,
    [
      [0.115, 0, -0.09],
      [0.102, 0.016, -0.115],
      [0.067, 0.019, -0.129],
      [0.028, 0.046, -0.145],
    ],
    0.004,
  );
  function ringGeo(p, m, inner, outer, z, d) {
    const a = new T.Shape();
    a.absarc(0, 0, outer, 0, tau, false);
    let hole = new T.Path();
    hole.absarc(0, 0, inner, 0, tau, true);
    a.holes.push(hole);
    return mesh(
      p,
      new T.ExtrudeGeometry(a, {
        depth: d,
        bevelEnabled: false,
        curveSegments: 56,
      }),
      m,
      0,
      0,
      z - d / 2,
    );
  }
  function circle(p, n, fn) {
    for (let j = 0; j < n; j++) {
      let g = group(p);
      g.rotation.z = (tau * j) / n;
      fn(g, j);
    }
  }
  function buildWheel(p) {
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
    ).rotation.x = pi / 2;
    for (let z of [-0.058, -0.021, 0.021, 0.058])
      tor(p, black, 0, 0, z, 0.313, 0.0025);
    for (let rad of [0.228, 0.237, 0.285])
      tor(p, black, 0, 0, 0.101, rad, 0.002);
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
  buildWheel(wheel);
  for (let z of [-0.009, 0.009]) ringGeo(rotor, disc, 0.066, 0.142, z, 0.007);
  circle(rotor, 54, (g) => box(g, iron, 0, 0.106, 0, 0.004, 0.07, 0.012));
  for (let rad of [0.082, 0.087, 0.137, 0.14])
    tor(rotor, iron, 0, 0, 0.0126, rad, 0.00036);
  cylinder(rotor, iron, 0, 0, 0.012, 0.081, 0.037, 96);
  cylinder(rotor, chrome, 0, 0, 0.032, 0.073, 0.006, 96);
  cylinder(rotor, dark, 0, 0, 0.037, 0.039, 0.014);
  tor(rotor, alloy, 0, 0, 0.044, 0.035, 0.003);
  cylinder(rotor, iron, 0, 0, 0.044, 0.028, 0.011);
  cylinder(rotor, dark, 0, 0, 0.052, 0.019, 0.016, 6);
  circle(rotor, 5, (g) => {
    cylinder(g, iron, 0, 0.056, 0.036, 0.011, 0.004);
    cylinder(g, chrome, 0, 0.056, 0.049, 0.007, 0.032, 24);
    for (let z of [0.045, 0.049, 0.053, 0.057, 0.061])
      tor(g, iron, 0, 0.056, z, 0.007, 0.00055);
  });
  function sector(g, m, r1, r2, a, z, d) {
    let sh = new T.Shape();
    sh.absarc(0, 0, r2, -a, a, false);
    sh.absarc(0, 0, r1, a, -a, true);
    sh.closePath();
    return mesh(
      g,
      new T.ExtrudeGeometry(sh, {
        depth: d,
        bevelEnabled: true,
        bevelThickness: 0.0018,
        bevelSize: 0.0016,
        bevelSegments: 3,
        curveSegments: 32,
      }),
      m,
      0,
      0,
      z - d / 2,
    );
  }
  for (let s of [-1, 1]) {
    sector(pads, dark, 0.093, 0.136, 0.45, 0.02 * s, 0.011);
    sector(pads, amber, 0.091, 0.138, 0.49, 0.029 * s, 0.005);
  }
  sector(caliper, brown, 0.09, 0.162, 0.56, -0.043, 0.023);
  sector(caliper, orange, 0.143, 0.169, 0.43, 0, 0.094);
  for (let s of [-1, 1]) {
    let g = group(caliper);
    g.rotation.z = 0.412 * s;
    box(g, orange, 0.128, 0, 0, 0.064, 0.04, 0.101, 0.009);
    box(g, brown, 0.118, 0, 0.045, 0.049, 0.026, 0.017, 0.006);
    cylinder(g, iron, 0.108, 0, 0.056, 0.009, 0.008, 6);
    cylinder(g, chrome, 0.108, 0, 0.061, 0.005, 0.003, 6);
  }
  sector(caliper, orange, 0.099, 0.16, 0.395, 0.047, 0.023);
  box(caliper, orange, 0.126, 0, 0.055, 0.065, 0.076, 0.018, 0.009);
  for (let a of [-0.016, 0, 0.016])
    box(caliper, brown, 0.129, a, 0.064, 0.034, 0.003, 0.002, 0.001);
  cylinder(caliper, brown, 0.115, 0, -0.067, 0.032, 0.036);
  caliper.rotation.z = pads.rotation.z = 0.18;
  for (const q of pads.children) q.userData.z = q.position.z;
  // Wheel arch, the edge of the front door and a small section of the sill.
  grid(body, paint, 360, 22, (u, v) => {
    let x = (u - 0.5) * 3.16,
      d = Math.abs(x),
      low =
        d < 0.366
          ? Math.sqrt(0.366 ** 2 - x * x)
          : Math.max(-0.162, -(d - 0.366) * 17);
    let h = low + (0.557 + x * 0.08 - low) * v;
    return [
      x,
      h,
      0.089 -
        0.035 * Math.abs(x) ** 1.3 -
        0.018 * Math.cos((h + 0.22) * 8) -
        0.021 * Math.exp(-(((h - 0.414 - 0.054 * x) * 41) ** 2)),
    ];
  });
  const arc = Array.from({ length: 69 }, (_, i) => [
    0.367 * Math.cos((pi * i) / 68),
    0.367 * Math.sin((pi * i) / 68),
    0.103,
  ]);
  line(body, paint, arc, 0.013);
  grid(body, black, 64, 4, (u, t) => [
    0.36 * Math.cos(pi * u),
    0.36 * Math.sin(pi * u),
    -0.21 + 0.311 * t,
  ]);
  line(
    body,
    black,
    [
      [0.472, -0.142, 0.068],
      [0.508, 0.17, 0.1],
      [0.492, 0.463, 0.085],
      [0.513, 0.58, 0.06],
    ],
    0.004,
  );
  box(body, paint, 1, -0.153, 0.055, 1.2, 0.055, 0.083, 0.018);
  box(body, paint, -1, -0.147, 0.045, 1.2, 0.054, 0.082, 0.018);
  cylinder(body, black, 0, 0, -0.175, 0.358, 0.025);
  const back = group(car);
  cylinder(back, iron, 0, 0, -0.048, 0.08, 0.068);
  cylinder(back, black, 0, 0, -0.107, 0.046, 0.073);
  box(back, dark, 0, 0.096, -0.111, 0.071, 0.212, 0.07, 0.026);
  const shadowTex = document.createElement("canvas");
  shadowTex.width = shadowTex.height = 128;
  const sh = shadowTex.getContext("2d"),
    sg = sh.createRadialGradient(64, 64, 0, 64, 64, 64);
  sg.addColorStop(0, "rgba(12,26,41,.6)");
  sg.addColorStop(1, "rgba(12,26,41,0)");
  sh.fillStyle = sg;
  sh.fillRect(0, 0, 128, 128);
  function shade(p, x, y, z, w, d) {
    const a = mesh(
      p,
      new T.PlaneGeometry(w, d),
      new T.MeshBasicMaterial({
        map: new T.CanvasTexture(shadowTex),
        transparent: true,
        depthWrite: false,
      }),
      x,
      y,
      z,
    );
    a.rotation.x = -pi / 2;
  }
  shade(body, 0, -0.318, -0.032, 1.4, 0.61);
  for (let j = 0; j < 5; j++) {
    const a = (tau * j) / 5 + 0.4;
    let g = group(wheel);
    g.rotation.z = a;
    box(g, iron, 0, 0.203, 0.09, 0.009, 0.031, 0.009, 0.003);
  }
  // An asymmetric engraved mark on the moving disc helps the eye follow its motion.
  for (let n = 0; n < 3; n++) {
    let g = group(rotor);
    g.rotation.z = 0.1 * n;
    box(g, iron, 0, 0.111, 0.0128, 0.0018, 0.043, 0.0003).rotation.z = -0.21;
  }
  let fadeMeshes = [];
  for (let p of [wheel, body])
    p.traverse((a) => {
      if (a.isMesh) {
        a.material = a.material.clone();
        a.userData.factor = a.material.opacity;
        fadeMeshes.push(a);
      }
    });
  const coilMat = mat(0xe96528, 0.23, 0.36),
    ceramic = mat(0xfffcf1, 0.05, 0.16),
    rubber = mat(0x1e252a, 0.01, 0.57),
    head = mat(0x62717a, 0.49, 0.46),
    gold = mat(0xc39643, 0.69, 0.24),
    cover = mat(0x263840, 0.3, 0.42),
    cyan = mat(0x5af3cf, 0.35, 0.27);
  function cyl(p, m, x, y, z, rad, h, n = 36) {
    return mesh(p, new T.CylinderGeometry(rad, rad, h, n), m, x, y, z);
  }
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

  // The caliper covers the pads, so it turns see-through when they are shown.
  const casing = [];
  caliper.traverse((m) => {
    if (!m.isMesh) return;
    m.material = m.material.clone();
    casing.push(m);
  });

  // Each part's meshes, so the ones worth a look can glow.
  const glowing = {
    wheel: [wheel],
    rotor: [rotor],
    pads: [pads],
    caliper: [caliper],
    engine: [],
    coil: [lift],
    spark_plug: [plug],
  };
  const glow = [];
  for (const name of highlight)
    for (const g of glowing[name])
      g.traverse((m) => {
        if (!m.isMesh || !m.material.emissive) return;
        m.material = m.material.clone();
        m.material.emissive.set(0xff3b1f);
        m.material.emissiveIntensity = 0;
        glow.push(m.material);
      });

  const ignition = parts[0] === "engine";
  // Where the camera looks, from which side and how far away, for each part.
  const poses = {
    wheel: [0, 0.025, 0, -0.23, 0.126, 1, 1.43],
    rotor: [0, 0, 0.027, -0.4, 0.21, 1, 0.675],
    pads: [0.11, 0.02, 0.03, 0.9, 0.55, 0.75, 0.42],
    caliper: [0.06, 0.012, 0.048, 0.33, 0.27, 1, 0.52],
    engine: [0, -0.093, 0.055, 0.45, 0.88, 1, 1.64],
    coil: [port, 0.204, 0, 0.6, 0.36, 1, 1.08],
    spark_plug: [port, 0.27, 0, 0.35, 0.085, 1, 0.737],
  };
  const raised = { engine: 0, coil: 1, spark_plug: 2 };
  car.visible = !ignition;
  engine.visible = ignition;
  let part = parts[0],
    spin = 0,
    speed = 1,
    braking = 0,
    paused = reduced,
    anim = null,
    lifted = 0,
    ghost = 0,
    dirty = true;
  let previous = 0,
    frame = 0,
    onScreen = true,
    gone = false,
    waiting = null;

  function applyLift(x) {
    lifted = x;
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
  function fade(f) {
    for (const q of fadeMeshes) {
      q.visible = f > 0.003;
      if (!q.visible) continue;
      const clear = f < 0.999 || !!q.material.map;
      if (q.material.transparent !== clear) {
        q.material.transparent = clear;
        q.material.needsUpdate = true;
      }
      q.material.opacity = f * q.userData.factor;
      q.material.depthWrite = f > 0.96 && !q.material.map;
    }
  }
  const scale = () => Math.max(1, (ignition ? 1.35 : 1.08) / cam.aspect);
  function setPart(name) {
    if (name !== part) {
      part = name;
      onPart(name);
    }
  }
  function draw(t) {
    const d = cam.position.distanceTo(ctrl.target) / scale();
    let near = 0;
    if (!ignition) {
      near = ease((1.35 - d) / 0.37);
      fade(1 - near);
      const far = near < 0.2;
      ctrl.minPolarAngle = far ? 0.76 : 0.1;
      ctrl.maxPolarAngle = far ? 1.77 : pi - 0.08;
      ctrl.minAzimuthAngle = far ? -1.22 : -Infinity;
      ctrl.maxAzimuthAngle = far ? 1.22 : Infinity;
      // Zooming by hand moves between the wheel and what is behind it.
      if (!anim && d < 1.12 && part === "wheel") setPart("rotor");
      if (!anim && d > 1.22 && part !== "wheel") setPart("wheel");
    } else {
      ctrl.minPolarAngle = 0.01;
      ctrl.maxPolarAngle = 1.84;
    }
    const clearer = part === "pads" ? 1 : 0;
    ghost = reduced ? clearer : ghost + clamp(clearer - ghost, -0.05, 0.05);
    for (const { material } of casing) {
      const clear = ghost > 0;
      if (material.transparent !== clear) {
        material.transparent = clear;
        material.depthWrite = !clear;
        material.needsUpdate = true;
      }
      material.opacity = 1 - 0.84 * ghost;
    }
    wheel.rotation.z = rotor.rotation.z = spin;
    // The pads close on the disc by a hair. Enough to see, not to scale.
    pads.children.forEach((q) => {
      q.position.z = q.userData.z - Math.sign(q.userData.z) * 0.006 * braking;
    });
    const pulse = reduced ? 0.35 : 0.28 + 0.22 * Math.sin(t / 420);
    for (const m of glow) m.emissiveIntensity = pulse * (ignition ? 1 : near);
    r.render(scene, cam);
    const h = {
      wheel: [0.158, 0.122, 0.105],
      rotor: [-0.104, 0.056, 0.042],
      pads: [0.112, 0.06, 0.03],
      caliper: [0.124, 0.025, 0.092],
      engine: [port, lift.position.y + 0.09, 0.036],
      coil: [port, lift.position.y + 0.09, 0.036],
      spark_plug: [port, plug.position.y, 0.017],
    }[part];
    const p = V(...h).project(cam),
      x = ((p.x + 1) * stage.clientWidth) / 2,
      y = ((1 - p.y) * stage.clientHeight) / 2;
    onLabel(
      !anim &&
        Math.abs(p.z) <= 1 &&
        x > 9 &&
        y > 18 &&
        x < stage.clientWidth - 9 &&
        y < stage.clientHeight - 18
        ? { x, y }
        : null,
    );
    // Read by the browser tests.
    canvas.dataset.wheel = wheel.rotation.z.toFixed(3);
    canvas.dataset.rotor = rotor.rotation.z.toFixed(3);
    canvas.dataset.caliper = caliper.rotation.z.toFixed(3);
    canvas.dataset.braking = braking.toFixed(2);
    canvas.dataset.distance = d.toFixed(3);
    canvas.dataset.lifted = lifted.toFixed(2);
    canvas.dataset.ghost = ghost.toFixed(2);
    dirty = (glow.length > 0 && !reduced) || ghost !== clearer;
  }
  function setPose(a, f) {
    const u = ease(f);
    ctrl.target.copy(a.t0).lerp(a.t1, u);
    const whole = new T.Quaternion().setFromUnitVectors(a.v0, a.v1);
    const v = a.v0.clone().applyQuaternion(new T.Quaternion().slerp(whole, u));
    cam.position.copy(ctrl.target).addScaledVector(v, a.d0 + (a.d1 - a.d0) * u);
    if (ignition) applyLift(a.before + (a.after - a.before) * u);
    if (f === 1) {
      anim = null;
      ctrl.enabled = true;
      a.then?.();
    }
    ctrl.update();
    dirty = true;
  }
  function move(name, { instant = false, then } = {}) {
    setPart(name);
    ctrl.enabled = false;
    const [x, y, z, dx, dy, dz, dist] = poses[name],
      v = cam.position.clone().sub(ctrl.target);
    anim = {
      t0: ctrl.target.clone(),
      t1: V(x, y, z),
      v0: v.clone().normalize(),
      v1: V(dx, dy, dz).normalize(),
      d0: v.length(),
      d1: dist * scale(),
      before: lifted,
      after: raised[name] ?? 0,
      start: performance.now(),
      ms: 1200,
      then,
    };
    ctrl.minAzimuthAngle = -Infinity;
    ctrl.maxAzimuthAngle = Infinity;
    ctrl.minPolarAngle = 0.02;
    ctrl.maxPolarAngle = pi - 0.04;
    if (instant || reduced) {
      setPose(anim, 1);
      draw(performance.now());
    }
  }
  /** Close the pads, slow the disc to a stop, then let go. */
  let demo = null;
  function brakeNow() {
    if (ignition) return;
    if (paused) {
      paused = false;
      onPause(false);
    }
    demo = performance.now();
  }
  function resize() {
    const w = stage.clientWidth,
      h = stage.clientHeight;
    if (!w || !h) return;
    r.setSize(w, h);
    cam.aspect = w / h;
    cam.updateProjectionMatrix();
    ctrl.minDistance = 0.31;
    ctrl.maxDistance = (ignition ? 2.1 : 1.74) * scale();
    move(part, { instant: true });
  }
  function tick(t) {
    frame = 0;
    if (gone) return;
    const delta = Math.min(0.18, (t - previous) / 1000);
    previous = t;
    if (anim)
      setPose(anim, Math.min(1, Math.max(0, (t - anim.start) / anim.ms)));
    if (demo !== null) {
      const s = (t - demo) / 1000;
      braking =
        s < 0.5 ? ease(s / 0.5) : s < 2.6 ? 1 : 1 - ease((s - 2.6) / 0.5);
      speed =
        s < 0.4 ? 1 : s < 2.6 ? 1 - ease((s - 0.4) / 1.5) : ease((s - 2.6) / 1);
      if (s > 3.7) {
        demo = null;
        braking = 0;
        speed = 1;
      }
      dirty = true;
    }
    if (!ignition && !paused) {
      spin += 1.9 * speed * delta;
      dirty = true;
    }
    if (dirty) draw(t);
    run();
  }
  // Nothing is drawn while the view is off screen or the tab is hidden.
  function run() {
    if (!frame && !gone && onScreen && !document.hidden)
      frame = requestAnimationFrame(tick);
  }
  const seen = new IntersectionObserver(([e]) => {
    onScreen = e.isIntersecting;
    previous = performance.now();
    run();
  });
  const sized = new ResizeObserver(resize);
  const changed = () => {
    dirty = true;
  };
  // The page keeps scrolling unless the model has focus.
  const wheelGuard = (e) => {
    if (document.activeElement !== canvas) e.stopImmediatePropagation();
  };
  const lost = (e) => {
    e.preventDefault();
    if (!gone) onLost();
  };
  function zoom(k) {
    anim = null;
    ctrl.enabled = true;
    const v = cam.position.clone().sub(ctrl.target);
    v.setLength(clamp(v.length() * k, ctrl.minDistance, ctrl.maxDistance));
    cam.position.copy(ctrl.target).add(v);
    ctrl.update();
    dirty = true;
    run();
  }
  function turn(across, up) {
    anim = null;
    ctrl.enabled = true;
    const s = new T.Spherical().setFromVector3(
      cam.position.clone().sub(ctrl.target),
    );
    s.theta += across;
    s.phi = clamp(s.phi + up, 0.1, pi - 0.1);
    cam.position.copy(ctrl.target).add(V().setFromSpherical(s));
    ctrl.update();
    dirty = true;
    run();
  }
  const keys = {
    ArrowLeft: () => turn(-0.15, 0),
    ArrowRight: () => turn(0.15, 0),
    ArrowUp: () => turn(0, -0.12),
    ArrowDown: () => turn(0, 0.12),
    "+": () => zoom(0.85),
    "=": () => zoom(0.85),
    "-": () => zoom(1.18),
  };
  const key = (e) => {
    if (keys[e.key]) {
      e.preventDefault();
      keys[e.key]();
    }
  };
  const focusCanvas = () => canvas.focus({ preventScroll: true });
  canvas.tabIndex = 0;
  canvas.setAttribute("role", "img");
  canvas.setAttribute(
    "aria-label",
    "3D illustration. Arrow keys turn it, plus and minus zoom.",
  );
  canvas.addEventListener("wheel", wheelGuard, { capture: true });
  canvas.addEventListener("webglcontextlost", lost);
  canvas.addEventListener("keydown", key);
  canvas.addEventListener("pointerdown", focusCanvas);
  document.addEventListener("visibilitychange", run);
  ctrl.addEventListener("change", changed);
  if (ignition) applyLift(0);
  resize();
  seen.observe(stage);
  sized.observe(stage);
  run();
  return {
    /** Start from the outside, then travel in to the part. */
    open(name) {
      move(parts[0], { instant: true });
      if (name === parts[0]) return;
      const working = name === "caliper" || name === "pads";
      const go = () =>
        move(name, {
          then: () => working && !reduced && !paused && brakeNow(),
        });
      if (reduced) go();
      else waiting = setTimeout(go, 1000);
    },
    show(name) {
      clearTimeout(waiting);
      demo = null;
      braking = 0;
      speed = 1;
      move(name);
      run();
    },
    brake() {
      brakeNow();
      run();
    },
    toggle() {
      paused = !paused;
      onPause(paused);
      previous = performance.now();
      run();
    },
    zoom,
    dispose() {
      gone = true;
      clearTimeout(waiting);
      cancelAnimationFrame(frame);
      seen.disconnect();
      sized.disconnect();
      ctrl.dispose();
      document.removeEventListener("visibilitychange", run);
      canvas.removeEventListener("wheel", wheelGuard, { capture: true });
      canvas.removeEventListener("webglcontextlost", lost);
      canvas.removeEventListener("keydown", key);
      canvas.removeEventListener("pointerdown", focusCanvas);
      scene.traverse((o) => {
        o.geometry?.dispose();
        for (const m of [o.material].flat())
          if (m) {
            m.map?.dispose();
            m.dispose();
          }
      });
      env.dispose();
      r.dispose();
      r.forceContextLoss();
      canvas.remove();
    },
  };
}
