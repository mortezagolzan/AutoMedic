// CI prepends QUERIES from services/queries.py. No caller can supply SQL.
const encoder = new TextEncoder();
async function authorized(request, secret, role) {
  if (!secret || secret.length < 32) return false;
  const match = /^Bearer ([a-f0-9]{64})$/.exec(
    request.headers.get("Authorization") || "",
  );
  if (!match) return false;
  const key = await crypto.subtle.importKey(
    "raw",
    encoder.encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["verify"],
  );
  const signature = Uint8Array.from(match[1].match(/../g), (v) =>
    parseInt(v, 16),
  );
  return crypto.subtle.verify("HMAC", key, signature, encoder.encode(role));
}

export default {
  async fetch(request, env) {
    if (
      request.method !== "POST" ||
      new URL(request.url).pathname !== "/" ||
      request.headers.has("Origin")
    )
      return new Response(null, { status: 403 });
    const size = Number(request.headers.get("Content-Length"));
    if (!size || size > 131072) return new Response(null, { status: 413 });
    try {
      const { role, operation, params } = await request.json();
      if (
        typeof role !== "string" ||
        !Object.hasOwn(QUERIES, role) ||
        !(await authorized(request, env.D1_GATEWAY_KEY, role)) ||
        !Object.hasOwn(QUERIES[role], operation) ||
        !Array.isArray(params)
      )
        return new Response(null, { status: 403 });
      const query = env.DB.prepare(QUERIES[role][operation]).bind(...params);
      const { results } = await query.run();
      return Response.json(
        { row: results[0] ?? null },
        { headers: { "Cache-Control": "no-store" } },
      );
    } catch {
      return new Response(null, { status: 503 });
    }
  },
  async scheduled(event, env) {
    await env.DB.batch([
      env.DB.prepare("DELETE FROM m1_sessions WHERE expires <= unixepoch()"),
      env.DB.prepare("DELETE FROM m1_tasks WHERE expires <= unixepoch()"),
      env.DB.prepare(
        "DELETE FROM demo_bookings WHERE starts <= unixepoch() - 86400",
      ),
    ]);
  },
};
