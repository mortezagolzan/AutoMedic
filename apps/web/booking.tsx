import { useEffect, useRef, useState } from "react";
import {
  services,
  type Booking,
  type Outcome,
  type Times,
} from "../../packages/contracts";

const PROBLEMS = {
  taken: "Someone else just took that time. Please choose another one.",
  expired: "That took too long, so nothing changed. Please check it again.",
  limit:
    "The demo limit is reached. Cancel one of your bookings, or try again tomorrow.",
  unknown: "That booking is no longer there.",
};
type Ask = (action: string, fields: object) => Promise<Outcome>;

/** Real shops with invented times. Each change is reviewed first and needs its own click. */
export function BookingCard({ first, ask }: { first: Times; ask: Ask }) {
  const [garages, setGarages] = useState(first.garages);
  const [yours, setYours] = useState(first.yours);
  const [shop, setShop] = useState(first.garages[0].id);
  const [day, setDay] = useState(first.day);
  const [starts, setStarts] = useState<number>();
  const [service, setService] = useState(first.service ?? "");
  const [review, setReview] = useState<Outcome["review"]>();
  const [receipt, setReceipt] = useState<Outcome["receipt"]>();
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const title = useRef<HTMLHeadingElement>(null);
  // Tell a screen reader about the new step, without moving the page.
  useEffect(() => {
    if (review || receipt) title.current?.focus({ preventScroll: true });
  }, [review, receipt]);

  const show = (
    at: number,
    options: Intl.DateTimeFormatOptions,
    timeZone: string = first.zone,
  ) =>
    new Intl.DateTimeFormat("en-CA", {
      timeZone,
      ...options,
    }).format(at * 1000);
  const date = (at: number) =>
    show(at, { year: "numeric", month: "2-digit", day: "2-digit" });
  const hour = (at: number, zone?: string) =>
    show(at, { hour: "numeric", minute: "2-digit", hour12: true }, zone);
  const full = (b: Booking) =>
    `${show(b.starts, { weekday: "long", month: "long", day: "numeric", year: "numeric" }, b.zone)} at ${hour(b.starts, b.zone)}`;

  const chosen = garages.find((g) => g.id === shop)!;
  const free = chosen.times;
  const days = [...new Map(free.map((t) => [date(t), t]))];
  const open = days.find(([d]) => d === day)?.[0] ?? days[0]?.[0];
  const missed = first.day !== "any" && day === first.day && open !== day;

  async function step(action: string, fields: object) {
    setBusy(true);
    setNote("");
    try {
      const found = await ask(action, fields);
      if (found.review) setReview(found.review);
      if (found.receipt) {
        setReceipt(found.receipt);
        setReview(undefined);
        setStarts(undefined);
      }
      if (found.problem) {
        setNote(PROBLEMS[found.problem]);
        setReview(undefined);
        setStarts(undefined);
      }
      if (found.receipt || found.problem) {
        const now = await ask("refresh", {
          shops: garages.map((g) => g.id),
        }).catch(() => undefined);
        if (now?.fresh) {
          const { times, yours } = now.fresh;
          setGarages(garages.map((g) => ({ ...g, times: times[g.id] ?? [] })));
          setYours(yours);
        }
      }
    } catch (error) {
      setNote(
        error instanceof Error && error.message === "expired"
          ? "This chat has ended. Start a new chat to try again."
          : "The calendar did not answer. Please press the button again.",
      );
    } finally {
      setBusy(false);
    }
  }
  const details = (b: Booking) => (
    <dl>
      <dt>Shop</dt>
      <dd>{b.name}</dd>
      <dt>When</dt>
      <dd>
        {full(b)}, {b.city} time
      </dd>
      <dt>Service</dt>
      <dd>{b.service}</dd>
      {receipt && !review && (
        <>
          <dt>Reference</dt>
          <dd>{b.id.slice(0, 8).toUpperCase()}</dd>
        </>
      )}
    </dl>
  );
  return (
    <section className="prices booking" aria-label="Practice booking">
      <p className="sample">
        <b>Practice only, not a real appointment</b>
        The shops are real, but these times are invented and no shop is
        contacted. To book for real, call the shop.
      </p>
      {review ? (
        <div className="part">
          <h3 ref={title} tabIndex={-1}>
            {review.action === "confirm"
              ? "Check your practice booking"
              : "Cancel this practice booking?"}
          </h3>
          {details(review.booking)}
          <div className="choices">
            <button
              type="button"
              className="main"
              disabled={busy}
              onClick={() => void step(review.action, { review: review.token })}
            >
              {review.action === "cancel"
                ? "Yes, cancel it"
                : "Confirm practice booking"}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => setReview(undefined)}
            >
              {review.action === "confirm" ? "Go back" : "Keep it"}
            </button>
          </div>
        </div>
      ) : receipt ? (
        <div className="part">
          <h3 ref={title} tabIndex={-1}>
            {receipt.action === "confirm"
              ? "✓ Practice booking confirmed"
              : "Practice booking cancelled"}
          </h3>
          {details(receipt.booking)}
          <p className="hint">
            {receipt.action === "confirm"
              ? "This time is now taken for everyone in this demo. The shop does not know about it, so please do not go there. You can cancel it here until you start a new chat."
              : "The time is free again."}
          </p>
          <div className="choices">
            {receipt.action === "confirm" && (
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  void step("review-cancel", { booking: receipt.booking.id })
                }
              >
                Cancel booking
              </button>
            )}
            <button
              type="button"
              disabled={busy}
              onClick={() => setReceipt(undefined)}
            >
              See other times
            </button>
          </div>
        </div>
      ) : (
        <>
          {yours.length > 0 && (
            <div className="part">
              <h3>Your practice bookings</h3>
              {yours.map((b) => (
                <div className="mine" key={b.id}>
                  <div>
                    {full(b)}
                    <span>
                      {b.name} · {b.service}
                    </span>
                  </div>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      void step("review-cancel", { booking: b.id })
                    }
                  >
                    Cancel booking
                  </button>
                </div>
              ))}
            </div>
          )}
          <form
            className="part"
            onSubmit={(e) => {
              e.preventDefault();
              void step("review", { shop, service, starts });
            }}
          >
            <fieldset>
              <legend>
                Shops{" "}
                {first.measuredFrom === "driver"
                  ? "near you"
                  : `in ${first.city}`}
                , closest first
              </legend>
              {first.unlisted && (
                <p className="hint">
                  “{first.unlisted}” is not in our shop list, so here are the
                  closest ones.
                </p>
              )}
              <div className="choices">
                {garages.map((g) => (
                  <button
                    key={g.id}
                    type="button"
                    aria-pressed={g.id === shop}
                    onClick={() => {
                      setShop(g.id);
                      setStarts(undefined);
                    }}
                  >
                    {g.name} <small>{g.km} km</small>
                  </button>
                ))}
              </div>
            </fieldset>
            <fieldset>
              <legend>Day</legend>
              {missed && (
                <p className="hint">
                  {chosen.name} has no free time on the day you asked for. These
                  are its open days.
                </p>
              )}
              <div className="choices days">
                {days.map(([d, t]) => (
                  <button
                    key={d}
                    type="button"
                    aria-pressed={d === open}
                    onClick={() => {
                      setDay(d);
                      setStarts(undefined);
                    }}
                  >
                    <b>{show(t, { weekday: "short" })}</b>
                    {show(t, { month: "short", day: "numeric" })}
                  </button>
                ))}
              </div>
            </fieldset>
            <fieldset>
              <legend>Free times, {first.city.split(",")[0]} time</legend>
              <div className="choices times">
                {free
                  .filter((t) => date(t) === open)
                  .map((t) => (
                    <button
                      key={t}
                      type="button"
                      aria-pressed={t === starts}
                      onClick={() => setStarts(t)}
                    >
                      {hour(t)}
                    </button>
                  ))}
              </div>
            </fieldset>
            <label className="field">
              <span>
                {first.service
                  ? "Service, chosen from what you told AutoMedic"
                  : "Service"}
              </span>
              <select
                value={service}
                onChange={(e) => setService(e.target.value)}
              >
                {!first.service && (
                  <option value="" disabled>
                    Choose a service
                  </option>
                )}
                {services.map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
            <button
              type="submit"
              className="main"
              disabled={busy || starts === undefined || !service}
            >
              {starts === undefined
                ? "Choose a time"
                : service
                  ? "Book"
                  : "Choose a service"}
            </button>
          </form>
        </>
      )}
      <div role="status">{note}</div>
    </section>
  );
}
