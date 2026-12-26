import type { Facts } from "../contracts";

export const emergency =
  "Stop as safely as possible. Avoid further driving. If you are in immediate danger, call 911 in Canada as soon as it is safe to do so. Arrange roadside assistance or a tow.";
export function urgent(text: string) {
  const s = text.toLowerCase().replace(/[’']/g, "").replace(/\s+/g, " ");
  return /\b(?:cant|cannot|can barely|unable to|wont|hardly|barely|can not) (?:get (?:it|the car) to )?(?:stop|brake|slow down)\b|(?:brak(?:e|es|ing)|pedal).{0,48}(?:floor|sink|sank|soft|spongy|fail|gone|gave out|no pressure|lost pressure|not work|arent working|dont work|wont work|doesnt work|hard to stop)|(?:lost|losing|no|weak|failed|without|loss of) (?:my |the |all )?(?:brakes?|braking)|(?:engine|car|vehicle).{0,20}(?:on fire|smoking)|(?:flashing|blinking).{0,18}(?:light|engine)|(?:light|engine).{0,18}(?:flashing|blinking)/.test(
    s,
  );
}
export function extract(text: string, previous: Facts = {}): Facts {
  const s = text.toUpperCase();
  const year = s.match(/\b(?:19|20)\d\d\b/)?.[0];
  const engine = s.match(/\b(\d)[.,](\d)\s*(?:L(?:IT(?:ER|RE)S?)?)?\b/);
  const code = s.match(/\b[PBCU]\d{4}\b/)?.[0];
  const elantra = /\bELANTRA\b/.test(s);
  const other =
    /\b(?:KIA|FORD|HONDA|TOYOTA|MAZDA|NISSAN|CHEVROLET|BMW|SONATA|TUCSON|ACCENT|CIVIC|COROLLA|ELANTRA (?:GT|TOURING))\b/.test(
      s,
    );
  const platform = s.match(/\b(ADA|AD|MD|CN7|GD|PD)\b/)?.[0];
  return {
    ...previous,
    ...(year && { year: Number(year) }),
    ...(code && { code }),
    ...(other
      ? { make: "other" as const, model: "other" as const }
      : elantra
        ? { make: "Hyundai" as const, model: "Elantra" as const }
        : {}),
    ...(engine && { engine: engine[1] + "." + engine[2] + " L" }),
    ...(platform && {
      platform:
        platform === "AD" || platform === "ADA" ? platform : ("other" as const),
    }),
  };
}
