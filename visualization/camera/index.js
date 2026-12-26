// Travels the camera from where it is to a part.
import * as T from "three";
import { V } from "../shapes.js";
import { ease } from "../animations/index.js";

/** `pose` is where to look, from which direction and how far away. */
export function plan(cam, target, pose, scale) {
  const [x, y, z, dx, dy, dz, dist] = pose,
    v = cam.position.clone().sub(target);
  return {
    t0: target.clone(),
    t1: V(x, y, z),
    v0: v.clone().normalize(),
    v1: V(dx, dy, dz).normalize(),
    d0: v.length(),
    d1: dist * scale,
  };
}
/** Put the camera at `f` of the way, from 0 to 1. Returns the eased progress. */
export function follow(a, f, cam, target) {
  const u = ease(f);
  target.copy(a.t0).lerp(a.t1, u);
  const whole = new T.Quaternion().setFromUnitVectors(a.v0, a.v1);
  const v = a.v0.clone().applyQuaternion(new T.Quaternion().slerp(whole, u));
  cam.position.copy(target).addScaledVector(v, a.d0 + (a.d1 - a.d0) * u);
  return u;
}
