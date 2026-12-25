import { createRoot } from "react-dom/client";
import { useEffect, useRef, useState } from "react";
import { answer, type Answer } from "../../packages/contracts";
import { urgent, emergency } from "../../packages/policy";
import "./style.css";

const example =
  "I’m parked. My 2017 Hyundai Elantra 2.0 L shakes at idle. Steady light, P0302.";
const base = import.meta.env.VITE_API_BASE_URL;
const api = base === "/" ? window.location.origin : base?.replace(/\/$/, "");
type Entry = { question: string; reply?: Answer };
function Chat() {
  const token = useRef("");
  const input = useRef<HTMLTextAreaElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const [history, setHistory] = useState<Entry[]>([]);
  const [draft, setDraft] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [history, status]);
  async function reset() {
    const old = token.current;
    token.current = "";
    setDraft("");
    setHistory([]);
    setStatus("");
    if (old)
      try {
        const r = await fetch(api + "/v1/session", {
          method: "DELETE",
          headers: { Authorization: "Bearer " + old },
          signal: AbortSignal.timeout(6000),
        });
        if (!r.ok && r.status !== 401) throw Error();
      } catch {
        setStatus("Chat cleared here. Server cleanup could not be confirmed.");
      }
    input.current?.focus();
  }
  async function send() {
    const question = draft.trim();
    if (busy || !question || !api) return;
    const turnId = crypto.randomUUID();
    setBusy(true);
    setDraft("");
    setHistory([...history, { question }]);
    setStatus(
      urgent(question)
        ? emergency
        : "Checking the vehicle details and bulletin…",
    );
    try {
      if (!token.current) {
        const r = await fetch(api + "/v1/sessions", {
          method: "POST",
          signal: AbortSignal.timeout(7000),
        });
        if (!r.ok) throw Error();
        token.current = (await r.json()).token;
      }
      const r = await fetch(api + "/v1/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: "Bearer " + token.current,
        },
        body: JSON.stringify({ turnId, text: question, locale: "en-CA" }),
        signal: AbortSignal.timeout(10000),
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
      const reply = answer.parse(await r.json());
      if (reply.turnId !== turnId) throw Error();
      setHistory([...history, { question, reply }]);
      setStatus("");
    } catch {
      setStatus(
        urgent(question)
          ? emergency
          : "Connection interrupted. Please try again.",
      );
      setDraft(question);
    } finally {
      setBusy(false);
      input.current?.focus();
    }
  }
  return (
    <>
      <header>
        <div className="bar">
          <strong>
            <svg aria-hidden="true" viewBox="0 0 40 40">
              <rect width="40" height="40" rx="12" fill="#08604e" />
              <path
                d="M6 22h7l4-11 6 18 4-10 2 3h5"
                stroke="white"
                strokeWidth="3"
                fill="none"
                strokeLinejoin="round"
              />
            </svg>
            AutoMedic
          </strong>
          <button className="reset" disabled={busy} onClick={reset}>
            Reset chat
          </button>
        </div>
      </header>
      <main>
        <div className="mode">
          Deterministic demo <span>·</span> One US bulletin
        </div>
        {!api ? (
          <section>
            <h1>Static walkthrough</h1>
            <p>{example}</p>
            <p>
              With the coordinator connected, this example checks a conditional
              US bulletin and suggests a question for your technician. Chat is
              offline.
            </p>
          </section>
        ) : (
          <>
            {!history.length && (
              <section className="intro">
                <h1>What’s happening with your car?</h1>
                <p>
                  Describe what you noticed while parked. Include your vehicle
                  and any code you already have. Leave out personal details and
                  your VIN.
                </p>
                <button
                  className="example"
                  onClick={() => {
                    setDraft(example);
                    input.current?.focus();
                  }}
                >
                  <b>Try an example ↗</b>
                  {example}
                </button>
              </section>
            )}
            <div role="log" aria-label="Chat history">
              {history.map(({ question, reply }, i) => (
                <article key={i}>
                  <p className="driver">{question}</p>
                  {reply && (
                    <section
                      className={reply.urgency === "urgent" ? "urgent" : ""}
                    >
                      <b>
                        {reply.urgency === "urgent"
                          ? "Immediate safety"
                          : "AutoMedic"}
                      </b>
                      {reply.blocks.map((b, j) =>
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
                        ) : (
                          <p key={j}>{b.text}</p>
                        ),
                      )}
                    </section>
                  )}
                </article>
              ))}
            </div>
            <div role="status" ref={end}>
              {status}
            </div>
            <footer>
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
                  rows={2}
                  placeholder="Describe a symptom or reply…"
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
                <button type="submit" disabled={busy || !draft.trim()}>
                  Send ↑
                </button>
              </form>
              <small>
                Use only while parked. This demo can’t confirm a fault or
                roadworthiness.
              </small>
            </footer>
          </>
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<Chat />);
