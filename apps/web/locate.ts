import cities from "../../data/cities.json";

const FARTHEST = 40;

/** The closest city we have shops for, or undefined if none is within 40 km. */
export function nearest(lat: number, lon: number) {
  const rad = Math.PI / 180;
  const [best] = cities
    .map((c) => {
      const x = (c.lon - lon) * rad * Math.cos(((c.lat + lat) / 2) * rad);
      return { name: c.name, km: 6371 * Math.hypot(x, (c.lat - lat) * rad) };
    })
    .sort((a, b) => a.km - b.km);
  return best.km <= FARTHEST ? best.name : undefined;
}

/**
 * The browser asks the driver first. The position never leaves this page: only the name
 * of the city is used.
 */
export function findCity(): Promise<string | undefined> {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) return reject(new Error("Not supported"));
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => resolve(nearest(coords.latitude, coords.longitude)),
      reject,
      { enableHighAccuracy: false, timeout: 15_000, maximumAge: 600_000 },
    );
  });
}
