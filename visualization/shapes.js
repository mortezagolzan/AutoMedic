// Simple shapes shared by every assembly. Each helper adds what it makes to `parent`.
import * as T from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";

export const V = (...a) => new T.Vector3(...a);
export const pi = Math.PI;
export const tau = 2 * pi;
/** Without a parent, this is the top of an assembly. */
export function group(parent, x = 0, y = 0, z = 0) {
  const o = new T.Group();
  parent?.add(o);
  o.position.set(x, y, z);
  return o;
}
export function mesh(p, g, m, x = 0, y = 0, z = 0) {
  let q = new T.Mesh(g, m);
  q.position.set(x, y, z);
  p.add(q);
  return q;
}
export function box(p, m, x, y, z, w, h, d, rad = 0) {
  return mesh(
    p,
    rad ? new RoundedBoxGeometry(w, h, d, 2, rad) : new T.BoxGeometry(w, h, d),
    m,
    x,
    y,
    z,
  );
}
export function cylinder(p, m, x, y, z, rad, d, n = 64) {
  let q = mesh(p, new T.CylinderGeometry(rad, rad, d, n), m, x, y, z);
  q.rotation.x = pi / 2;
  return q;
}
export function tor(p, m, x, y, z, rad, t, sc = 1) {
  let q = mesh(p, new T.TorusGeometry(rad, t, 8, 80), m, x, y, z);
  q.scale.y = sc;
  return q;
}
export function line(p, m, pts, w = 0.004, sm = true) {
  const v = pts.map((a) => V(...a));
  let c = sm ? new T.CatmullRomCurve3(v) : new T.CurvePath();
  if (!sm)
    for (let j = 1; j < v.length; j++) c.add(new T.LineCurve3(v[j - 1], v[j]));
  return mesh(
    p,
    new T.TubeGeometry(c, Math.max(18, pts.length * 3), w, 6, false),
    m,
  );
}
export function grid(p, m, n, k, pos) {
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
export function ringGeo(p, m, inner, outer, z, d) {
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
export function circle(p, n, fn) {
  for (let j = 0; j < n; j++) {
    let g = group(p);
    g.rotation.z = (tau * j) / n;
    fn(g, j);
  }
}
export function sector(g, m, r1, r2, a, z, d) {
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
export function cyl(p, m, x, y, z, rad, h, n = 36) {
  return mesh(p, new T.CylinderGeometry(rad, rad, h, n), m, x, y, z);
}
/** A straight bar between two points. */
export function rod(p, m, from, to, rad, n = 28) {
  const a = V(...from),
    b = V(...to);
  const q = mesh(p, new T.CylinderGeometry(rad, rad, a.distanceTo(b), n), m);
  q.position.copy(a).lerp(b, 0.5);
  q.quaternion.setFromUnitVectors(V(0, 1, 0), b.sub(a).normalize());
  return q;
}
/** A coil spring that hangs from y = 0 to y = -1. Scale y to set its length. */
export function spring(p, m, rad, wire, turns) {
  const pts = Array.from({ length: turns * 20 + 1 }, (_, i) => {
    const a = (tau * i) / 20;
    return V(rad * Math.cos(a), -i / (turns * 20), rad * Math.sin(a));
  });
  return mesh(
    p,
    new T.TubeGeometry(new T.CatmullRomCurve3(pts), turns * 24, wire, 8),
    m,
  );
}
/** A flat plate cut to an outline, `d` thick and centred on z = 0. */
export function plate(p, m, outline, d, holes = [], bevel = 0.004) {
  const path = (Kind, pts) => new Kind(pts.map((a) => new T.Vector2(...a)));
  const shape = path(T.Shape, outline);
  shape.holes = holes.map((h) => path(T.Path, h));
  return mesh(
    p,
    new T.ExtrudeGeometry(shape, {
      depth: d,
      bevelEnabled: bevel > 0,
      bevelThickness: bevel,
      bevelSize: bevel,
      bevelSegments: 2,
      curveSegments: 24,
    }),
    m,
    0,
    0,
    -d / 2,
  );
}
/** A turned shape: [radius, height] pairs spun around the y axis. */
export function lathe(p, m, rows, x = 0, y = 0, z = 0) {
  const g = new T.LatheGeometry(
    rows.map((v) => new T.Vector2(...v)),
    56,
  );
  return mesh(p, g, m, x, y, z);
}
/** A soft shadow on the ground. */
export function shade(p, x, y, z, w, d) {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const sh = c.getContext("2d"),
    sg = sh.createRadialGradient(64, 64, 0, 64, 64, 64);
  sg.addColorStop(0, "rgba(12,26,41,.6)");
  sg.addColorStop(1, "rgba(12,26,41,0)");
  sh.fillStyle = sg;
  sh.fillRect(0, 0, 128, 128);
  const a = mesh(
    p,
    new T.PlaneGeometry(w, d),
    new T.MeshBasicMaterial({
      map: new T.CanvasTexture(c),
      transparent: true,
      depthWrite: false,
    }),
    x,
    y,
    z,
  );
  a.rotation.x = -pi / 2;
}
