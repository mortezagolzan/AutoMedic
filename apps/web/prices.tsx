import type { CSSProperties } from "react";
import type { Quotes } from "../../packages/contracts";

const money = new Intl.NumberFormat("en-CA", {
  style: "currency",
  currency: "CAD",
});
const shipping = (cents?: number) =>
  cents === undefined ? "Unknown" : cents ? money.format(cents / 100) : "Free";

/** Made-up offers in a table, then real store searches. The two are never mixed. */
export function PriceCard({ offers }: { offers: Quotes }) {
  const listed = offers.quotes.some((q) => q.offers.length);
  return (
    <section
      className="prices"
      aria-label="Part prices"
      style={{ "--tables": offers.quotes.length } as CSSProperties}
    >
      {listed && (
        <p className="sample">
          <b>Demo prices, not real offers</b>
          These stores and prices are made up for this demo and are the same for
          every car. Do not rely on them. Check the real price and fit with a
          store.
        </p>
      )}
      {offers.quotes.map((q) => (
        <div key={q.part} className="quote">
          {q.offers.length ? (
            <table>
              <caption>
                <b>{q.part}</b> {q.unit}, cheapest first
              </caption>
              <thead>
                <tr>
                  <th scope="col">Store</th>
                  <th scope="col">Quality</th>
                  <th scope="col">Price (CAD)</th>
                  <th scope="col">Shipping</th>
                </tr>
              </thead>
              <tbody>
                {q.offers.map((o) => (
                  <tr key={o.sku}>
                    <th scope="row">{o.seller}</th>
                    <td>{o.grade}</td>
                    <td>{money.format(o.priceCents / 100)}</td>
                    <td>{shipping(o.shippingCents)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p>
              <b>{q.part}</b> No demo prices for this part. Try the stores
              below.
            </p>
          )}
          <p className="stores">
            <span>
              Real stores{offers.car ? ` for your ${offers.car}` : ""}:
            </span>
            {q.links.map((l) => (
              <a key={l.store} href={l.url} target="_blank" rel="noreferrer">
                {l.store} ↗
              </a>
            ))}
          </p>
        </div>
      ))}
    </section>
  );
}
