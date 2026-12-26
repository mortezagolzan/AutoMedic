export const emergency =
  "Stop as safely as possible. Avoid further driving. If you are in immediate danger, call 911 in Canada as soon as it is safe to do so. Arrange roadside assistance or a tow.";
export function urgent(text: string) {
  const s = text.toLowerCase().replace(/[’']/g, "").replace(/\s+/g, " ");
  return /\b(?:cant|cannot|can barely|unable to|wont|hardly|barely|can not) (?:get (?:it|the car) to )?(?:stop|brake|slow down)\b|(?:brak(?:e|es|ing)|pedal).{0,48}(?:floor|sink|sank|soft|spongy|fail|gone|gave out|no pressure|lost pressure|not work|arent working|dont work|wont work|doesnt work|hard to stop)|(?:lost|losing|no|weak|failed|without|loss of) (?:my |the |all )?(?:brakes?|braking)|(?:engine|car|vehicle).{0,20}(?:on fire|smoking)|(?:flashing|blinking).{0,18}(?:light|engine)|(?:light|engine).{0,18}(?:flashing|blinking)/.test(
    s,
  );
}
