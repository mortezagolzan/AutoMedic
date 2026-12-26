import type registry from "./component-registry.json";

export type Part = keyof typeof registry;
export type Assembly = (typeof registry)[Part]["assembly"];
export type Stage = {
  /** It moves on its own, so it can be paused. */
  playing: boolean;
  /** The label for its short demonstration, if it has one. */
  demo?: string;
  open(part: Part): void;
  stay(part: Part): void;
  picture(): string;
  show(part: Part): void;
  act(): void;
  toggle(): void;
  zoom(factor: number): void;
  dispose(): void;
};
type Build = (materials: unknown) => unknown;
export function load(assembly: Assembly): Promise<Build>;
export function createStage(
  stage: HTMLElement,
  build: Build,
  options: {
    highlight: Part[];
    reduced: boolean;
    paused?: boolean;
    onPart(part: Part): void;
    onPause(paused: boolean): void;
    onLabel(at: { x: number; y: number } | null): void;
    onLost(): void;
  },
): Stage;
