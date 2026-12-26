// The shared colours, and the soft reflections that make metal look like metal.
import * as T from "three";

export function mat(color, metalness = 0.1, roughness = 0.4, opacity = 1) {
  return new T.MeshStandardMaterial({
    color,
    metalness,
    roughness,
    side: T.DoubleSide,
    opacity,
    transparent: opacity < 1,
    depthWrite: opacity === 1,
  });
}
/** A plain bright colour, for things that flow. */
export const light = (color, opacity = 1) =>
  new T.MeshBasicMaterial({
    color,
    opacity,
    transparent: opacity < 1,
    depthWrite: opacity === 1,
  });

export const palette = () => ({
  paint: mat(0x377593, 0.52, 0.28),
  black: mat(0x10191e, 0.25),
  chrome: mat(0xacb7bb, 0.65, 0.27),
  tire: mat(0x1a1e21, 0, 0.85),
  dark: mat(0x323942, 0.45),
  alloy: mat(0xa4afb8, 0.67, 0.25),
  disc: mat(0x899199, 0.74, 0.35),
  iron: mat(0x464f56, 0.6, 0.38),
  red: mat(0xbb1822, 0.3),
  blue: mat(0x2f6fb0, 0.25),
  orange: mat(0xff5b16, 0.23, 0.33),
  brown: mat(0x963311, 0.35),
  amber: mat(0xf8b942, 0.32),
  copper: mat(0xc47136, 0.7, 0.3),
  gold: mat(0xc39643, 0.69, 0.24),
  green: mat(0x2f9c74, 0.25),
  ceramic: mat(0xfffcf1, 0.05, 0.16),
  rubber: mat(0x1e252a, 0.01, 0.57),
  head: mat(0x62717a, 0.49, 0.46),
  cover: mat(0x263840, 0.3, 0.42),
  // Outer shells that you look through.
  shell: mat(0x8fa9b5, 0.2, 0.3, 0.2),
  clear: mat(0x9cc3cf, 0.1, 0.2, 0.28),
});

/** Light the scene. Returns the reflection image so it can be freed. */
export function lights(scene) {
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
  const env = new T.CanvasTexture(cvs);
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
  return env;
}
