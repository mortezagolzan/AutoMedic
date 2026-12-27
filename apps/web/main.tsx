import { createRoot } from "react-dom/client";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  answer,
  draft as part,
  outcome,
  type Answer,
} from "../../packages/contracts";
import { urgent, emergency } from "../../packages/policy";
import { Icon, SceneCard } from "../../visualization/viewer";
import { BookingCard } from "./booking";
import { findSpot, type Spot } from "./locate";
import { PriceCard } from "./prices";
import { ShopCard } from "./shops";
import "./style.css";

const examples = [
  "I hear a grinding noise when I brake",
  "My car is overheating",
  "What does a thermostat do?",
  "How much are brake pads for a 2017 Elantra?",
];
const base = import.meta.env.VITE_API_BASE_URL;
const api = base === "/" ? window.location.origin : base?.replace(/\/$/, "");
const starting = "Starting AutoMedic. This can take about a minute…";
let warming: Promise<void> | undefined;
// Browser extensions can block the readiness check. The chat must work without it.
let unchecked = false;
// Without a readiness check, the request itself may have to wait for a cold start.
const patience = (ms: number) =>
  AbortSignal.timeout(unchecked ? Math.max(ms, 100_000) : ms);
function ready() {
  if (unchecked) return Promise.resolve();
  if (warming) return warming;
  warming = (async () => {
    const deadline = Date.now() + 100_000;
    let refused = 0;
    while (Date.now() < deadline) {
      try {
        const response = await fetch(api + "/health", {
          // One stalled connection must not hold up the whole chat.
          signal: AbortSignal.timeout(8000),
          cache: "no-store",
        });
        refused = 0;
        if (response.ok && (await response.json()).status === "ready") return;
      } catch (error) {
        // During a cold start the platform may serve HTML or close the connection.
        // Repeated network errors mean the check is blocked, so send the message anyway.
        if (error instanceof TypeError && ++refused === 2) {
          unchecked = true;
          return;
        }
      }
      await new Promise((resolve) => setTimeout(resolve, 2000));
    }
    throw Error("Startup timed out");
  })().finally(() => {
    warming = undefined;
  });
  return warming;
}
// The checked text so far, then the full answer, which replaces it.
async function readStream(response: Response, show: (text: string) => void) {
  const reader = response
    .body!.pipeThrough(new TextDecoderStream())
    .getReader();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) throw Error("Stream ended early");
    buffer += value;
    const events = buffer.split("\n\n");
    buffer = events.pop()!;
    for (const event of events) {
      const [, name, data] = event.match(/^event: (\w+)\ndata: (.*)$/) ?? [];
      if (name === "draft") show(part.parse(JSON.parse(data)).text);
      else if (name === "answer") return answer.parse(JSON.parse(data));
      else throw Error("Reply failed");
    }
  }
}
// Groq finishes faster than anyone can read, so checked text appears word by word.
function typing(show: (text: string) => void) {
  let text = "";
  let shown = 0;
  let last = false;
  let done = () => {};
  const caughtUp = new Promise<void>((resolve) => (done = resolve));
  const atOnce = matchMedia("(prefers-reduced-motion: reduce)");
  const timer = setInterval(() => {
    if (shown < text.length) {
      const word = text.slice(shown).match(/^\s*\S+/)?.[0].length;
      // Browsers slow timers in a hidden tab.
      shown =
        word && !atOnce.matches && !document.hidden
          ? shown + word
          : text.length;
      // A safety warning appears at once.
      if (text.startsWith(emergency)) shown = Math.max(shown, emergency.length);
      show(text.slice(0, shown));
    } else if (last) stop();
  }, 35);
  function stop() {
    clearInterval(timer);
    done();
  }
  return {
    write: (next: string) => void (text = next),
    finish(next: string) {
      text = next;
      last = true;
      return caughtUp;
    },
    stop,
  };
}
/** Plain reply lines. Lines that start with a dash become a list. */
function Prose({ lines }: { lines: string[] }) {
  const groups: (string | string[])[] = [];
  for (const line of lines.map((l) => l.trim()).filter(Boolean)) {
    const item = line.match(/^[-•]\s+(.*)/)?.[1];
    const last = groups.at(-1);
    if (item === undefined) groups.push(line);
    else if (Array.isArray(last)) last.push(item);
    else groups.push([item]);
  }
  return groups.map((g, i) =>
    Array.isArray(g) ? (
      <ul key={i}>
        {g.map((item, j) => (
          <li key={j}>{item}</li>
        ))}
      </ul>
    ) : (
      <p key={i}>{g}</p>
    ),
  );
}
// The text blocks of a reply up to its first card, and what follows.
function split(reply: Answer) {
  const card = reply.blocks.findIndex((b) => !("text" in b));
  const words = reply.blocks.slice(0, card < 0 ? undefined : card);
  return {
    lines: words.flatMap((b) => ("text" in b ? b.text.split("\n") : [])),
    rest: reply.blocks.slice(words.length),
  };
}
/** What is happening now, or what went wrong. */
const Status = ({ busy, text }: { busy: boolean; text: string }) => (
  <div role="status" className={busy ? "busy" : ""}>
    {text}
  </div>
);
/** Dark by default. The choice is remembered in this browser. */
function ThemeButton() {
  const root = document.documentElement;
  const [dark, setDark] = useState(root.dataset.theme === "dark");
  function change() {
    const theme = dark ? "light" : "dark";
    root.dataset.theme = theme;
    setDark(!dark);
    try {
      localStorage.setItem("theme", theme);
    } catch {
      // Storage is blocked. The choice lasts until the page closes.
    }
  }
  const label = dark ? "Switch to light mode" : "Switch to dark mode";
  return (
    <button className="ghost" aria-label={label} title={label} onClick={change}>
      <Icon name={dark ? "sun" : "moon"} />
    </button>
  );
}
type Entry = { question: string; writing?: string; reply?: Answer };
function Chat() {
  const token = useRef("");
  const input = useRef<HTMLTextAreaElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const [history, setHistory] = useState<Entry[]>([]);
  const [draft, setDraft] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [below, setBelow] = useState(false);
  // A new message moves to the top once. After that the page never scrolls by itself,
  // so nothing moves while the driver reads.
  useLayoutEffect(() => {
    if (!history.length) return;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    document
      .querySelector("article:last-of-type")
      ?.scrollIntoView({ block: "start", behavior: still ? "auto" : "smooth" });
  }, [history.length]);
  // Offer a way down when the end of a long chat is out of sight.
  useEffect(() => {
    const seen = new IntersectionObserver(
      (changes) => {
        const e = changes.at(-1)!;
        setBelow(
          !e.isIntersecting && e.boundingClientRect.top > innerHeight / 2,
        );
      },
      { rootMargin: "0px 0px -60px 0px" },
    );
    if (end.current) seen.observe(end.current);
    return () => seen.disconnect();
  }, []);
  // The box grows with the message.
  useLayoutEffect(() => {
    const box = input.current;
    if (!box) return;
    box.style.height = "auto";
    box.style.height = Math.min(box.scrollHeight, 200) + "px";
  }, [draft]);
  // On a phone, focusing would open the keyboard over the reply.
  const refocus = () => {
    if (matchMedia("(pointer: fine)").matches)
      input.current?.focus({ preventScroll: true });
  };
  useEffect(() => {
    if (!api) return;
    const timer = setTimeout(() => setStatus((s) => s || starting), 1000);
    void ready()
      .then(
        () => setStatus((s) => (s === starting ? "" : s)),
        () =>
          setStatus((s) =>
            s === starting
              ? "Service unavailable. Send a message to retry."
              : s,
          ),
      )
      .finally(() => clearTimeout(timer));
  }, []);
  const retry = useRef<{ question: string; turnId: string } | null>(null);
  async function reset() {
    retry.current = null;
    const old = token.current;
    token.current = "";
    near.current = undefined;
    setDraft("");
    setHistory([]);
    setStatus("");
    if (old)
      try {
        await ready();
        const r = await fetch(api + "/v1/session", {
          method: "DELETE",
          headers: { Authorization: "Bearer " + old },
          signal: patience(15000),
        });
        if (!r.ok && r.status !== 401) throw Error();
      } catch {
        setStatus("Chat cleared here. Server cleanup could not be confirmed.");
      }
    refocus();
  }
  // When a reply asks for the city, the browser offers to share the location. The driver
  // can always type the city instead, and typing or a new chat wins over a late answer.
  const [place, setPlace] = useState("");
  const typedText = useRef("");
  // Kept only on this page, until a new chat. It sorts the shop list.
  const near = useRef<Spot["near"]>(undefined);
  typedText.current = draft;
  const latest = history.at(-1)?.reply;
  const current = useRef(latest);
  current.current = latest;
  async function locate() {
    const asked = latest;
    setPlace("Finding your city…");
    let note = "";
    let spot: Spot | undefined;
    try {
      spot = await findSpot();
      if (!spot) note = "You seem to be outside our cities. Please type yours.";
    } catch {
      note = "Location is not available. Please type your city.";
    }
    if (current.current !== asked) return;
    setPlace(note);
    if (spot && !typedText.current.trim()) {
      setPlace("");
      near.current = spot.near;
      void send(`I’m in ${spot.city}`);
    }
  }
  useEffect(() => {
    setPlace("");
    if (latest?.needs === "city") void locate();
  }, [latest]);
  async function send(text = draft) {
    const question = text.trim();
    if (busy || !question || !api) return;
    const repeat = retry.current?.question === question;
    const turnId = repeat ? retry.current!.turnId : crypto.randomUUID();
    retry.current = { question, turnId };
    const previous = repeat ? history.slice(0, -1) : history;
    setBusy(true);
    setDraft("");
    setHistory([...previous, { question }]);
    setStatus("Thinking…");
    const typed = typing((writing) =>
      setHistory([...previous, { question, writing }]),
    );
    const timer = setTimeout(() => {
      // Nobody can judge the message while the service starts, so check it here.
      setStatus(urgent(question) ? emergency : starting);
    }, 1000);
    try {
      await ready();
      clearTimeout(timer);
      setStatus("Thinking…");
      if (!token.current) {
        const r = await fetch(api + "/v1/sessions", {
          method: "POST",
          signal: patience(7000),
        });
        if (!r.ok) throw Error();
        token.current = (await r.json()).token;
      }
      const r = await fetch(api + "/v1/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "text/event-stream, application/json",
          Authorization: "Bearer " + token.current,
        },
        body: JSON.stringify({
          turnId,
          text: question,
          locale: "en-CA",
          near: near.current,
        }),
        signal: patience(45000),
      });
      if (!r.ok) {
        setStatus(
          urgent(question)
            ? emergency
            : r.status === 401
              ? "Session expired. Reset the chat."
              : r.status === 429
                ? "Request limit reached. Try again next minute."
                : "Chat unavailable. Please retry.",
        );
        setDraft(question);
        return;
      }
      const type = r.headers.get("content-type") ?? "";
      const reply = type.startsWith("text/event-stream")
        ? await readStream(r, typed.write)
        : answer.parse(await r.json());
      if (reply.turnId !== turnId) throw Error();
      retry.current = null;
      if (reply.model) {
        // Cards follow the words, so stop at the first one.
        await typed.finish(split(reply).lines.join("\n"));
      }
      typed.stop();
      setHistory([...previous, { question, reply }]);
      setStatus("");
    } catch {
      typed.stop();
      setHistory([...previous, { question }]);
      setStatus(
        urgent(question)
          ? emergency
          : "Connection interrupted. Please try again.",
      );
      setDraft(question);
    } finally {
      typed.stop();
      clearTimeout(timer);
      setBusy(false);
      refocus();
    }
  }
  /** One press of a button on the practice calendar. */
  async function appointment(action: string, fields: object) {
    const r = await fetch(`${api}/v1/appointments/${action}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer " + token.current,
      },
      body: JSON.stringify(fields),
      signal: patience(20000),
    });
    if (r.status === 401) throw Error("expired");
    // 409 explains why the step was refused.
    if (!r.ok && r.status !== 409) throw Error();
    return outcome.parse(await r.json());
  }
  return (
    <>
      <p className="notice" role="note">
        <span>
          <b>Demo website.</b> Advice, prices and booking times can be wrong or
          invented. Please don’t rely on them.
        </span>
      </p>
      <header>
        <div className="brand">
          <svg aria-hidden="true" viewBox="0 0 40 40">
            <rect width="40" height="40" rx="11" fill="#0b5f4c" />
            <path
              d="M6 22h7l4-11 6 18 4-10 2 3h5"
              stroke="white"
              strokeWidth="3"
              fill="none"
              strokeLinejoin="round"
            />
          </svg>
          AutoMedic
        </div>
        <div className="actions">
          <ThemeButton />
          <button
            className="ghost"
            aria-label="Reset chat"
            disabled={busy || !history.length}
            onClick={reset}
          >
            <Icon name="new" /> New chat
          </button>
        </div>
      </header>
      <main className={history.length ? "" : "empty"}>
        {!api ? (
          <section className="intro">
            <h1>Static walkthrough</h1>
            <p>
              With the coordinator connected, this page answers car questions,
              checks official recalls and shows parts in 3D. Chat is offline.
            </p>
          </section>
        ) : (
          <>
            {!history.length && (
              <section className="intro">
                <h1>What’s happening with your car?</h1>
                <p>
                  Describe a noise, smell, warning light or shake. AutoMedic
                  explains the likely causes, shows you the parts and compares
                  example prices.
                </p>
              </section>
            )}
            <div role="log" aria-label="Chat history">
              {history.map(({ question, writing, reply }, i) => {
                const { lines, rest } = reply
                  ? split(reply)
                  : { lines: writing?.split("\n") ?? [], rest: [] };
                const danger = reply
                  ? reply.urgency === "urgent"
                  : !!writing?.startsWith(emergency);
                return (
                  <article key={i}>
                    <p className="driver">{question}</p>
                    {(reply || writing) && (
                      <section aria-busy={!reply}>
                        {danger && (
                          <div className="urgent">
                            <b>Immediate safety</b>
                            <Prose lines={lines.slice(0, 1)} />
                          </div>
                        )}
                        <span className="hidden">AutoMedic says:</span>
                        <Prose lines={danger ? lines.slice(1) : lines} />
                        {rest.map((b, j) =>
                          b.type === "source" ? (
                            <a
                              key={j}
                              href={b.source.url + "#page=" + b.source.page}
                              target="_blank"
                              rel="noreferrer"
                              className="source"
                            >
                              <b>{b.source.title} ↗</b>
                              <span>
                                US technical bulletin · {b.source.issued} · page{" "}
                                {b.source.page}
                              </span>
                              <span>
                                {b.source.id} · {b.source.applicability}
                              </span>
                            </a>
                          ) : b.type === "scene" ? (
                            <SceneCard key={j} scene={b.scene} />
                          ) : b.type === "offers" ? (
                            <PriceCard key={j} offers={b.offers} />
                          ) : b.type === "shops" ? (
                            <ShopCard key={j} found={b.found} />
                          ) : b.type === "booking" ? (
                            <BookingCard
                              key={j}
                              first={b.times}
                              ask={appointment}
                            />
                          ) : b.type === "note" ? (
                            <div key={j} className="source note">
                              <b>{b.note.title}</b>
                              <span>General information, not a diagnosis</span>
                              <p>Possible causes:</p>
                              <ul>
                                {b.note.causes.map((cause) => (
                                  <li key={cause}>{cause}</li>
                                ))}
                              </ul>
                              <p>
                                <strong>Safety:</strong> {b.note.stop}
                              </p>
                            </div>
                          ) : b.type === "recall" ? (
                            <div key={j} className="source recall">
                              <a
                                href={b.recall.url}
                                target="_blank"
                                rel="noreferrer"
                              >
                                <b>
                                  Transport Canada recall {b.recall.number} ↗
                                </b>
                              </a>
                              <span>
                                {b.recall.component} · Issued {b.recall.issued}{" "}
                                · {b.recall.year} {b.recall.make}{" "}
                                {b.recall.model} · model and year match only
                              </span>
                              <details
                                open={
                                  rest.filter((x) => x.type === "recall")
                                    .length <= 3
                                }
                              >
                                <summary>What the recall says</summary>
                                <p>{b.recall.text}</p>
                              </details>
                              {rest[j + 1]?.type !== "recall" && (
                                <>
                                  {b.recall.vinCheckUrl ? (
                                    <a
                                      href={b.recall.vinCheckUrl}
                                      target="_blank"
                                      rel="noreferrer"
                                    >
                                      Check your VIN on the manufacturer’s site
                                      ↗
                                    </a>
                                  ) : (
                                    <span>
                                      A {b.recall.make} dealer can check your
                                      VIN.
                                    </span>
                                  )}
                                  <span>
                                    Contains information licensed under the Open
                                    Government Licence – Canada.
                                  </span>
                                </>
                              )}
                            </div>
                          ) : (
                            <p key={j}>{b.text}</p>
                          ),
                        )}
                        {reply?.needs === "city" &&
                          i === history.length - 1 && (
                            <div className="locate">
                              <button
                                type="button"
                                onClick={() => void locate()}
                              >
                                Use my location
                              </button>
                              <span role="status">
                                {place ||
                                  "Used only to find the shops closest to you. It is not saved or sent to the AI."}
                              </span>
                            </div>
                          )}
                        {reply && reply.steps.length > 0 && (
                          <details className="activity">
                            <summary>How this was answered</summary>
                            <ol>
                              {reply.steps.map((s, j) => (
                                <li key={j}>
                                  <span>{s.name}</span>
                                  <span>{s.result}</span>
                                  <span>{s.ms} ms</span>
                                </li>
                              ))}
                            </ol>
                          </details>
                        )}
                      </section>
                    )}
                    {i === history.length - 1 && !writing && !reply && (
                      <Status busy={busy} text={status} />
                    )}
                  </article>
                );
              })}
            </div>
            {!(history.length && !history.at(-1)!.reply) && (
              <Status busy={!history.length && !!status} text={status} />
            )}
            <div ref={end} />
            <footer>
              {below && (
                <button
                  type="button"
                  className="down"
                  aria-label="Go to the latest reply"
                  onClick={() =>
                    end.current?.scrollIntoView({
                      block: "end",
                      behavior: "smooth",
                    })
                  }
                >
                  <Icon name="down" />
                </button>
              )}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  void send();
                }}
              >
                <textarea
                  aria-label="Message"
                  ref={input}
                  maxLength={1000}
                  rows={1}
                  placeholder="Describe what your car is doing"
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (
                      e.key === "Enter" &&
                      !e.shiftKey &&
                      !e.nativeEvent.isComposing
                    ) {
                      e.preventDefault();
                      void send();
                    }
                  }}
                />
                <button
                  type="submit"
                  className="send"
                  aria-label="Send message"
                  disabled={busy || !draft.trim()}
                >
                  <Icon name="up" />
                </button>
              </form>
              {!history.length && (
                <div className="examples">
                  {examples.map((text) => (
                    <button
                      key={text}
                      type="button"
                      onClick={() => {
                        setDraft(text);
                        input.current?.focus();
                      }}
                    >
                      {text}
                    </button>
                  ))}
                </div>
              )}
              <small>
                Use only while parked. Replies are written by AI through Groq
                and can be wrong. Leave out personal details.
              </small>
            </footer>
          </>
        )}
      </main>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<Chat />);
