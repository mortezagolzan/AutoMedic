import type { Shops } from "../../packages/contracts";

/** Real repair shops from public map data. AutoMedic does not rate or check them. */
export function ShopCard({ found }: { found: Shops }) {
  const near = found.measuredFrom === "driver";
  return (
    <section className="prices shops" aria-label="Repair shops">
      <p className="sample">
        <b>
          {found.shops.length ? "Not rated or checked by us" : "No list yet"}
        </b>
        {found.shops.length
          ? `These are real shops from a public map, dated ${found.dataDate}. Details can be old, so call before you go.`
          : `AutoMedic has no shop list for ${found.city}. The map search can help.`}
      </p>
      <div className="quote">
        {found.shops.length > 0 && (
          <table>
            <caption>
              <b>Repair shops {near ? "near you" : `in ${found.city}`}</b>{" "}
              {near
                ? "closest to you first"
                : "closest to the city centre first"}
            </caption>
            <thead>
              <tr>
                <th scope="col">Shop</th>
                <th scope="col">Phone</th>
                <th scope="col">{near ? "From you" : "From centre"}</th>
              </tr>
            </thead>
            <tbody>
              {found.shops.map((s) => (
                <tr key={s.id}>
                  <th scope="row">
                    {s.website ? (
                      <a href={s.website} target="_blank" rel="noreferrer">
                        {s.name} ↗
                      </a>
                    ) : (
                      s.name
                    )}
                    {s.address && <span>{s.address}</span>}
                  </th>
                  <td>
                    {s.phone ? (
                      <a href={"tel:+1" + s.phone.replaceAll("-", "")}>
                        {s.phone}
                      </a>
                    ) : (
                      "See website"
                    )}
                  </td>
                  <td>{s.km} km</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <p className="stores">
          <a href={found.search} target="_blank" rel="noreferrer">
            Search the map ↗
          </a>
        </p>
        {found.shops.length > 0 && (
          <p className="credit">
            Shop data{" "}
            <a
              href="https://www.openstreetmap.org/copyright"
              target="_blank"
              rel="noreferrer"
            >
              © OpenStreetMap contributors
            </a>
          </p>
        )}
      </div>
    </section>
  );
}
