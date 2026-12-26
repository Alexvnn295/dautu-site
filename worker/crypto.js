// /api/crypto: giá đang chạy của các đồng trong mục Crypto (thị trường mở 24/7). Lưu đệm ở biên nên mọi người xem dùng chung một lượt gọi.
// Binance trước; máy chủ đó từ chối thì chuyển sang Coinbase. Giá lệch quá xa giá đóng cửa của bản dựng thì bỏ (trùng mã, nguồn lỗi).
const BINANCE = "https://data-api.binance.vision/api/v3/ticker/24hr?type=MINI&symbols=";
const COINBASE = "https://api.exchange.coinbase.com/products/stats";
export const TTL = 25;

const n = (x) => (x !== null && x !== "" && Number.isFinite(+x) && +x > 0 ? +x : null);
const row = (last, open) => (last && open ? [Number(last.toPrecision(7)), Math.round((last / open - 1) * 1e5) / 1e5] : null);

export function parseBinance(list) {
  const out = {};
  for (const r of Array.isArray(list) ? list : []) {
    const m = /^([A-Z0-9]+)USDT$/.exec(r.symbol || ""), v = row(n(r.lastPrice), n(r.openPrice));
    if (m && v) out[m[1]] = v;
  }
  return out;
}
export function parseCoinbase(obj, codes) {
  const out = {};
  for (const s of codes) {
    const x = obj && obj[`${s}-USD`] && obj[`${s}-USD`].stats_24hour, v = x && row(n(x.last), n(x.open));
    if (v) out[s] = v;
  }
  return out;
}
// close: {mã: giá đóng cửa của bản dựng}
export function guard(px, close) {
  return Object.fromEntries(Object.entries(px).filter(([s, v]) => close[s] && v[0] / close[s] > 0.4 && v[0] / close[s] < 2.5 && Math.abs(v[1]) < 1.5));
}

async function getJson(url) {
  const r = await fetch(url, { headers: { accept: "application/json", "user-agent": "Mozilla/5.0 (compatible; dautu.dulieuphantich.com)" }, signal: AbortSignal.timeout(8000) });
  if (!r.ok) throw new Error(`${new URL(url).host} HTTP ${r.status}`);
  return r.json();
}

export async function build(now, close, get = getJson) {
  const codes = Object.keys(close), errors = [];
  const tries = [["Binance", async () => parseBinance(await get(BINANCE + encodeURIComponent(JSON.stringify(codes.map((s) => `${s}USDT`)))))], ["Coinbase", async () => parseCoinbase(await get(COINBASE), codes)]];
  for (const [source, fn] of tries) {
    try {
      const px = guard(await fn(), close);
      if (px.BTC) return { out: { at: new Date(now).toISOString(), source, px, next: 30 }, errors };
      errors.push(`${source}: không có giá hợp lệ`);
    } catch (e) { errors.push(String((e && e.message) || e)); }
  }
  return { out: null, errors };
}

const reply = (body, ttl, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json; charset=utf-8", "cache-control": ttl ? `public, max-age=${ttl}` : "no-store", "x-content-type-options": "nosniff" } });

export async function handleCrypto(request, env, ctx) {
  if (request.method !== "GET" && request.method !== "HEAD") return new Response("Method Not Allowed", { status: 405, headers: { allow: "GET, HEAD" } });
  const base = new URL(request.url).origin, cache = caches.default, key = new Request(`${base}/api/crypto?v=fresh`);      // bỏ tham số của người gọi
  const hit = await cache.match(key);
  if (hit) return hit;
  let close = {};
  try {
    const d = await (await env.ASSETS.fetch(new Request(`${base}/data/crypto.json`))).json();
    close = Object.fromEntries(d.rows.filter((r) => /^[A-Z0-9]{2,10}$/.test(r.symbol)).slice(0, 60).map((r) => [r.symbol, r.price]));
  } catch { return reply({ error: "Chưa có mục Crypto" }, 0, 503); }
  const { out, errors } = await build(Date.now(), close);
  if (errors.length) console.log("crypto:", errors.join("; "));
  if (!out) return reply({ error: "Chưa lấy được giá" }, 0, 503);
  const res = reply(out, TTL);
  ctx.waitUntil(cache.put(key, res.clone()));
  return res;
}
