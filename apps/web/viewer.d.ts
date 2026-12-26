export type Part =
  | "wheel"
  | "rotor"
  | "pads"
  | "caliper"
  | "engine"
  | "coil"
  | "spark_plug";
export type Viewer = {
  open(part: Part): void;
  show(part: Part): void;
  brake(): void;
  toggle(): void;
  zoom(factor: number): void;
  dispose(): void;
};
export function createViewer(
  stage: HTMLElement,
  options: {
    parts: Part[];
    highlight: Part[];
    reduced: boolean;
    onPart(part: Part): void;
    onPause(paused: boolean): void;
    onLabel(at: { x: number; y: number } | null): void;
    onLost(): void;
  },
): Viewer;
