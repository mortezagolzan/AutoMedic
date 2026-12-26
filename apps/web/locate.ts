import cities from "../../data/cities.json";

const FARTHEST = 40;
export type Spot = { city: string; near: { lat: number; lon: number } };

/** The closest city we have shops for, or undefined if none is within 40 km. */
function nearest(lat: number, lon: number) {
  const rad = Math.PI / 180;
  const [best] = cities
    .map((c) => {
      const x = (c.lon - lon) * rad * Math.cos(((c.lat + lat) / 2) * rad);
      return { name: c.name, km: 6371 * Math.hypot(x, (c.lat - lat) * rad) };
    })
    .sort((a, b) => a.km - b.km);
  return best.km <= FARTHEST ? best.name : undefined;
}

/** The browser asks the driver first. The position is rounded to about 100 m. */
export function findSpot(): Promise<Spot | undefined> {
  const round = (degrees: number) => Math.round(degrees * 1000) / 1000;
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) return reject(new Error("Not supported"));
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        const near = {
          lat: round(coords.latitude),
          lon: round(coords.longitude),
        };
        const city = nearest(near.lat, near.lon);
        resolve(city ? { city, near } : undefined);
      },
      reject,
      { enableHighAccuracy: true, timeout: 15_000, maximumAge: 600_000 },
    );
  });
}
