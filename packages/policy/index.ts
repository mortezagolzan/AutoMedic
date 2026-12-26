export const emergency =
  "Stop as safely as possible. Avoid further driving. If you are in immediate danger, call 911 in Canada as soon as it is safe to do so. Arrange roadside assistance or a tow.";
// Only for when the service cannot answer. Otherwise the model decides what is dangerous.
export function urgent(text: string) {
  const s = text.toLowerCase().replace(/[’']/g, "").replace(/\s+/g, " ");
  return /\b(?:cant|cannot|can barely|unable to|wont|hardly|barely|can not) (?:get (?:it|the car) to )?(?:stop|brake|slow down|break(?! (?:the|it|this|that|a)\b))\b|(?:brak(?:e|es|ing)|break(?:s|ing)?|pedal).{0,48}(?:floor|(?:go|goes|going|went|drops?|dropped|falls?|fell) (?:all the way|right|straight|way) (?:down|to the bottom)|sink|sank|soft(?!ly)|spongy|fail|gone|gave out|no pressure|lost pressure|not work|arent working|dont work|wont work|doesnt work|hard to stop)|(?:lost|losing|no|weak|failed|without|loss of) (?:my |the |all )?(?:brakes?|breaks|braking)|(?:engine|car|vehicle).{0,20}(?:on fire|smoking)|(?:flashing|blinking).{0,18}(?:light|engine)|(?:light|engine).{0,18}(?:flashing|blinking)/.test(
    s,
  );
}
