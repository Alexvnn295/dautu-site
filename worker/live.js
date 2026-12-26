// /api/live: số liệu trong phiên cho trang đang mở. Gộp các API công khai, lưu đệm ở biên nên mọi người xem dùng chung một lượt gọi.
// Chỉ trả số thật vừa lấy được; nguồn nào lỗi thì bỏ mục đó. Hỏng hết thì trả bản tốt gần nhất kèm đúng giờ của bản đó.
const FINFO = "https://api-finfo.vndirect.com.vn/v4";
const GIAVANG = "https://api2.giavang.net/v1/gold/last-price?codes[]=SJL1L10";
const XAU = "https://api.gold-api.com/price/XAU";
const INDICES = ["VNINDEX", "VN30", "UPCOM", "HNX"];
export const TTL_OPEN = 60, TTL_CLOSED = 600;

// Giờ Việt Nam (UTC+7, không đổi giờ mùa).
export function vnClock(ms) {
  const d = new Date(ms + 7 * 3600e3), min = d.getUTCHours() * 60 + d.getUTCMinutes(), wd = d.getUTCDay();
  const weekday = wd >= 1 && wd <= 5;
  return { date: d.toISOString().slice(0, 10), time: d.toISOString().slice(11, 16), weekday,
    open: weekday && min >= 9 * 60 && min < 15 * 60 + 15, started: weekday && min >= 9 * 60 };
}

const n = (x) => (typeof x === "number" && Number.isFinite(x) ? x : typeof x === "string" && x.trim() && Number.isFinite(+x.replace(/,/g, "")) ? +x.replace(/,/g, "") : null);
const r2 = (x) => Math.round(x * 100) / 100;

export function parseIndices(payload, today) {
  const out = {};
  for (const r of (payload && payload.data) || []) {
    const last = n(r.close), chg = n(r.change), vol = n(r.accumulatedVol), val = n(r.nmValue);
    if (r.date !== today || !INDICES.includes(r.code) || !last || !vol || chg == null) continue;      // khối lượng 0 = dòng giữ chỗ
    const prev = last - chg;
    if (prev <= 0 || Math.abs(chg / prev) > 0.15) continue;
    out[r.code] = { last: r2(last), pts: r2(chg), chg: chg / prev };
    if (r.code === "VNINDEX") Object.assign(out[r.code], { value: val ? r2(val / 1e9) : null, adv: n(r.advances), dec: n(r.declines), unch: n(r.noChange) });
  }
  return out;
}

// {mã: [giá đồng, thay đổi so với tham chiếu, giá trị khớp lệnh tỷ đồng, 1 = trần, -1 = sàn, 0 = khác]}
export function parseStocks(payload, today) {
  const out = {};
  for (const r of (payload && payload.data) || []) {
    const px = n(r.close), ref = n(r.basicPrice), vol = n(r.nmVolume);
    if (r.date !== today || !r.code || !px || !ref || !vol || Math.abs(px / ref - 1) > 0.41) continue;
    out[r.code] = [Math.round(px * 1000), Math.round((px / ref - 1) * 1e6) / 1e6, r2((n(r.nmValue) || 0) / 1e9), n(r.ceilingPrice) && px >= n(r.ceilingPrice) - 1e-6 ? 1 : n(r.floorPrice) && px <= n(r.floorPrice) + 1e-6 ? -1 : 0];
  }
  return out;
}

export function parseSjc(payload) {
  for (const r of (payload && payload.data) || []) {
    if (String(r.type_code || r.type || r.code || "") !== "SJL1L10") continue;
    const f = (x) => (!x ? null : x >= 2e7 ? x : x >= 2e6 ? x * 10 : x >= 2e3 ? x * 10000 : null);
    const buy = f(n(r.buy)), sell = f(n(r.sell));
    if (buy && sell && buy < sell && buy > 5e7 && sell < 4e8) return { buy, sell };
  }
  return null;
}
export function parseXau(payload) { const p = n(payload && payload.price); return p && p > 1000 && p < 10000 ? r2(p) : null; }

async function getJson(url) {
  const r = await fetch(url, { headers: { accept: "application/json", "user-agent": "Mozilla/5.0 (compatible; dautu.dulieuphantich.com)" }, signal: AbortSignal.timeout(8000) });
  if (!r.ok) throw new Error(`${new URL(url).host} HTTP ${r.status}`);
  return r.json();
}

export async function build(now, codes, get = getJson) {
  const c = vnClock(now), errors = [], out = { at: new Date(now).toISOString(), date: c.date, time: c.time, open: c.open, indices: {}, stocks: {} };
  const job = (p, fn) => p.then(fn).catch((e) => { errors.push(String(e && e.message || e)); });
  const jobs = [job(get(XAU), (j) => { const p = parseXau(j); if (p) out.xau = p; }), job(get(GIAVANG), (j) => { const g = parseSjc(j); if (g) out.sjc = g; })];
  if (c.started) {
    jobs.push(job(get(`${FINFO}/vnmarket_prices?q=code:${INDICES.join(",")}~date:gte:${c.date}&sort=date:desc&size=10`), (j) => { out.indices = parseIndices(j, c.date); }));
    for (let i = 0; i < codes.length; i += 60) {
      jobs.push(job(get(`${FINFO}/stock_prices?q=code:${codes.slice(i, i + 60).join(",")}~date:gte:${c.date}&sort=date:desc&size=60`), (j) => Object.assign(out.stocks, parseStocks(j, c.date))));
    }
  }
  await Promise.all(jobs);
  out.next = c.open ? TTL_OPEN : TTL_CLOSED;
  return { out, errors, ok: !!(out.xau || out.sjc || Object.keys(out.indices).length) && !(c.open && !Object.keys(out.indices).length && errors.length) };
}

const reply = (body, ttl) => new Response(typeof body === "string" ? body : JSON.stringify(body), { headers: {
  "content-type": "application/json; charset=utf-8", "cache-control": `public, max-age=${ttl}`, "x-content-type-options": "nosniff" } });

export async function handleLive(request, env, ctx) {
  if (request.method !== "GET" && request.method !== "HEAD") return new Response("Method Not Allowed", { status: 405, headers: { allow: "GET, HEAD" } });
  const base = new URL(request.url).origin, cache = caches.default;
  const fresh = new Request(`${base}/api/live?v=fresh`), good = new Request(`${base}/api/live?v=good`);      // bỏ tham số của người gọi: không ai làm loãng bộ đệm được
  const hit = await cache.match(fresh);
  if (hit) return hit;
  let codes = [];
  try {
    const st = await (await env.ASSETS.fetch(new Request(`${base}/data/stocks.json`))).json();
    codes = st.rows.map((r) => r.symbol).filter((s) => /^[A-Z0-9]{3}$/.test(s)).slice(0, 240);
  } catch { /* chưa có danh mục: chỉ trả chỉ số và vàng */ }
  const { out, errors, ok } = await build(Date.now(), codes);
  if (errors.length) console.log("live:", errors.join("; "));
  if (!ok) {
    const old = await cache.match(good);
    const res = old ? reply(await old.text(), 30) : new Response(JSON.stringify({ error: "Chưa lấy được số liệu trong phiên" }), { status: 503, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });
    if (old) ctx.waitUntil(cache.put(fresh, res.clone()));
    return res;
  }
  const res = reply(out, out.open ? TTL_OPEN : 300);
  ctx.waitUntil(Promise.all([cache.put(fresh, res.clone()), cache.put(good, reply(out, 3600))]));
  return res;
}
