import { DurableObject } from "cloudflare:workers";

const _sha = async (s) => { const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(String(s))); return Array.from(new Uint8Array(b)).map(x => x.toString(16).padStart(2, "0")).join(""); };
const _randKey = () => crypto.randomUUID().replace(/-/g, "");
const ROOM_RE = /^[A-Za-z0-9_-]{1,36}$/;
const J = (obj, st = 200) => new Response(JSON.stringify(obj), { status: st, headers: { "Content-Type": "application/json" } });

export class LobbyDO extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.env = env;
    this.players = new Map();
    this.invites = new Map();
    this.outcomes = new Map();
    this.rooms = new Map();
    this.mmQueue = new Map();
    this.rl = new Map();
    this.doneResp = new Map();
    this.tokens = new Map();
    this.secrets = new Map();
    this.top20 = null;
    this._topSave = 0;
  }
  _prune(now) {
    for (const [k, v] of this.players) if (now - v.ts > 22000) this.players.delete(k);
    for (const [k, v] of this.invites) if (now > v.exp) this.invites.delete(k);
    for (const [k, v] of this.outcomes) if (now > v.exp) this.outcomes.delete(k);
    for (const [k, v] of this.rooms) if (now > v.exp) this.rooms.delete(k);
    for (const [k, v] of this.mmQueue) if (now - v.ts > 15000) this.mmQueue.delete(k);
    for (const [k, v] of this.rl) if (now - v.t > 15000) this.rl.delete(k);
    for (const [k, v] of this.doneResp) if (now > v.exp) this.doneResp.delete(k);
  }
  async _checkTok(rk, tok) {
    if (!rk || !tok) return false;
    let cur = this.tokens.get(rk);
    if (!cur) { cur = await this.ctx.storage.get("tok:" + rk); if (cur) this.tokens.set(rk, cur); }
    return Boolean(cur && cur === tok);
  }
  async _initRoom(rid, hk, jk = "") {
    try {
      const q = "hk=" + encodeURIComponent(hk) + (jk ? "&jk=" + encodeURIComponent(jk) : "");
      await this.env.ROOM.get(this.env.ROOM.idFromName(rid)).fetch("https://do/init?" + q);
    } catch {}
  }
  async fetch(req) {
    const u = new URL(req.url), now = Date.now();
    this._prune(now);
    let body = {};
    if (req.method === "POST") { try { body = await req.json(); } catch { body = {}; } }
    const ip = req.headers.get("CF-Connecting-IP") || "";
    if (ip && req.method === "POST") {
      const q = this.rl.get("ip:" + ip) || { n: 0, t: now };
      if (now - q.t > 15000) { q.n = 0; q.t = now; }
      this.rl.set("ip:" + ip, q);
      if (++q.n > 240) return J({ ok: false, err: "RATE LIMIT: SLOW DOWN" }, 429);
    }
    if (body.from_dev && body.dev && String(body.from_dev) !== String(body.dev)) return J({ ok: false, err: "BAD_ID" }, 403);
    const rk = String((u.pathname.endsWith("/respond") || u.pathname.endsWith("/matchmake")) ? (body.dev || "") : (body.from_dev || body.dev || ""));
    if (u.pathname.endsWith("/invite") || u.pathname.endsWith("/respond") || u.pathname.endsWith("/matchmake") || u.pathname.endsWith("/room_open")) {
      if (!(await this._checkTok(rk, body.tok))) return J({ ok: false, err: "UNAUTHORIZED" }, 403);
    }
    if (rk && (u.pathname.endsWith("/ping") || u.pathname.endsWith("/invite") || u.pathname.endsWith("/matchmake") || u.pathname.endsWith("/room_open"))) {
      const r = this.rl.get(rk) || { n: 0, t: now };
      if (now - r.t > 15000) { r.n = 0; r.t = now; }
      if (++r.n > (u.pathname.endsWith("/ping") ? 28 : 14)) return J({ ok: false, err: "RATE LIMIT: SLOW DOWN" }, 429);
      this.rl.set(rk, r);
    }
    if (u.pathname.endsWith("/ping")) {
      const dev = String(body.dev || "").trim();
      if (!dev) return J({ ok: false, err: "no_dev" }, 400);
      if (!/^[A-Za-z0-9_-]{4,32}$/.test(dev)) return J({ ok: false, err: "bad_dev" }, 400);
      const rpVal = Math.max(0, Math.min(99999, Number(body.rp || 0) || 0));
      const secH = body.sec ? await _sha(body.sec) : "";
      if (!secH) return J({ ok: false, err: "NO_SECRET" }, 403);
      let rec = this.secrets.get(dev) || await this.ctx.storage.get("sec:" + dev);
      if (rec && typeof rec === "string") rec = { h: rec, ts: now };
      if (rec && rec.h !== secH) return J({ ok: false, err: "UNAUTHORIZED" }, 403);
      if (!rec || (now - rec.ts) > 180000) {
        rec = { h: secH, ts: now };
        if (this.secrets.size > 500) this.secrets.delete(this.secrets.keys().next().value);
        if (this.tokens.size > 500) this.tokens.delete(this.tokens.keys().next().value);
        this.secrets.set(dev, rec);
        await this.ctx.storage.put("sec:" + dev, rec);
      }
      let tok = this.tokens.get(dev) || await this.ctx.storage.get("tok:" + dev);
      if (!tok) { tok = _randKey(); await this.ctx.storage.put("tok:" + dev, tok); }
      this.tokens.set(dev, tok);
      this.players.set(dev, {
        dev, name: String(body.name || "PILOT").replace(/[^\w .-]/g, "").slice(0, 12) || "PILOT",
        ship: String(body.ship || "ship_first.png").slice(0, 40), rank: String(body.rank || "BRONZE").slice(0, 14),
        rp: rpVal, status: String(body.status || "IDLE").slice(0, 12), ts: now
      });
      const list = Array.from(this.players.values()).sort((a, b) => b.ts - a.ts).slice(0, 40);
      const out = this.outcomes.get(dev) || null;
      if (out) this.outcomes.delete(dev);
      const openRooms = Array.from(this.rooms.values()).map(({ owner, ...pub }) => pub).slice(0, 12);
      if (!this.top20) this.top20 = (await this.ctx.storage.get('top20')) || [];
      const meP = this.players.get(dev);
      const recT = { dev, name: meP.name, rank: meP.rank, rp: rpVal, ship: meP.ship };
      const ti = this.top20.findIndex(x => x.dev === dev);
      const prevRp = ti >= 0 ? Number(this.top20[ti].rp || 0) : 0;
      recT.rp = ti >= 0 ? Math.min(rpVal, prevRp + 120) : Math.min(rpVal, 5000);
      if (ti >= 0) this.top20[ti] = recT; else this.top20.push(recT);
      this.top20.sort((a, b) => b.rp - a.rp); this.top20 = this.top20.slice(0, 20);
      if (now - this._topSave > 10000) { this._topSave = now; await this.ctx.storage.put('top20', this.top20); }
      const mmRec = this.mmQueue.get(dev); if (mmRec) mmRec.ts = now;
      return J({ ok: true, tok, mm_active: Boolean(mmRec), count: Math.max(0, this.players.size - 1), total: this.players.size, players: list, rooms: openRooms, incoming: this.invites.get(dev) || null, outcome: out });
    }
    if (u.pathname.endsWith("/invite")) {
      const from = String(body.from_dev || ""), to = String(body.to_dev || "");
      if (!from || !to || from === to) return J({ ok: false, err: "bad_target" });
      if (!this.players.has(to)) return J({ ok: false, err: "PLAYER OFFLINE" });
      if (this.invites.has(to)) return J({ ok: false, err: "PLAYER BUSY" });
      const id = crypto.randomUUID().slice(0, 8);
      this.invites.set(to, {
        id, from_dev: from, from_name: String(body.from_name || "PILOT").slice(0, 12),
        from_rank: String(body.from_rank || "BRONZE"), to_dev: to,
        room_id: String(body.room_id || ""), mode: String(body.mode || "DUEL"),
        arena: String(body.arena || "walls"), meta: (JSON.stringify(body.meta || {}).length <= 2048 ? (body.meta || {}) : {}), exp: now + 18000
      });
      return J({ ok: true, id });
    }
    if (u.pathname.endsWith("/respond")) {
      const dev = String(body.dev || ""), iid = String(body.invite_id || ""), act = String(body.action || "DECLINE").toUpperCase();
      if (this.doneResp.has(iid)) return J(this.doneResp.get(iid).res);
      const inv = this.invites.get(dev);
      if (!inv || inv.id !== iid) return J({ ok: false, err: "INVITE EXPIRED" });
      this.invites.delete(dev);
      if (act === "ACCEPT") {
        const room_id = inv.room_id || ("r_" + crypto.randomUUID().replace(/-/g, "").slice(0, 12));
        const hk = _randKey();
        const jk = _randKey();
        await this._initRoom(room_id, hk, jk);
        this.outcomes.set(inv.from_dev, {
          id: inv.id, state: "ACCEPTED", room_id, hk, jk, mode: inv.mode, arena: inv.arena,
          peer_name: String(body.meta?.name || "ACE"), peer_meta: (JSON.stringify(body.meta || {}).length <= 2048 ? (body.meta || {}) : {}), exp: now + 16000
        });
        const rAcc = { ok: true, state: "ACCEPTED", room_id, jk, mode: inv.mode, arena: inv.arena, host_meta: inv.meta };
        this.doneResp.set(iid, { res: rAcc, exp: now + 15000 }); return J(rAcc);
      }
      this.outcomes.set(inv.from_dev, { id: inv.id, state: "DECLINED", peer_name: String(body.meta?.name || "PILOT"), exp: now + 10000 });
      return J({ ok: true, state: "DECLINED" });
    }
    if (u.pathname.endsWith("/matchmake")) {
      const dev = String(body.dev || ""), mode = String(body.mode || "DUEL"), arena = String(body.arena || "walls");
      if (!dev) return J({ ok: false, err: "no_dev" }, 400);
      if (body.cancel) { this.mmQueue.delete(dev); return J({ ok: true, state: "CANCELLED" }); }
      for (const [odeV, o] of this.mmQueue) {
        if (odeV !== dev && o.mode === mode && o.arena === arena) {
          this.mmQueue.delete(odeV);
          const room_id = "mm_" + crypto.randomUUID().replace(/-/g, "").slice(0, 12);
          const hk = _randKey();
          const jk = _randKey();
          await this._initRoom(room_id, hk, jk);
          this.outcomes.set(odeV, { state: "ACCEPTED", room_id, hk, jk, mode, arena, peer_meta: (JSON.stringify(body.meta || {}).length <= 2048 ? (body.meta || {}) : {}), exp: now + 16000 });
          return J({ ok: true, state: "MATCHED", room_id, jk, role: "client", slot: 2, mode, arena, host_meta: o.meta || {} });
        }
      }
      this.mmQueue.set(dev, { dev, mode, arena, meta: (JSON.stringify(body.meta || {}).length <= 2048 ? (body.meta || {}) : {}), ts: now });
      return J({ ok: true, state: "WAITING" });
    }
    if (u.pathname.endsWith("/room_open")) {
      const rid = String(body.room_id || "").slice(0, 24);
      if (!rid) return J({ ok: false }, 400);
      const ex = this.rooms.get(rid);
      if (ex && ex.owner !== rk) return J({ ok: false, err: "FORBIDDEN" }, 403);
      if (body.close) { this.rooms.delete(rid); return J({ ok: true }); }
      if (!ex && this.rooms.size >= 32) return J({ ok: false, err: "ROOMS FULL" }, 429);
      this.rooms.set(rid, {
        owner: rk, room_id: rid, host_name: String(body.host_name || "PILOT").slice(0, 12),
        mode: String(body.mode || "COOP_WAVE"), arena: String(body.arena || "walls"),
        cnt: Math.max(1, Math.min(4, Number(body.cnt || 1))), max: 4, exp: now + 30000
      });
      return J({ ok: true });
    }
    if (u.pathname.endsWith('/top')) {
      if (!this.top20) this.top20 = (await this.ctx.storage.get('top20')) || [];
      return J({ ok: true, top: this.top20 });
    }
    return J({ ok: true, online: this.players.size });
  }
}

export class RoomDO extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    if (typeof this.ctx.setWebSocketAutoResponse === "function" && typeof WebSocketRequestResponsePair === "function") {
      this.ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
    }
  }
  async fetch(req) {
    const u = new URL(req.url);
    if (u.pathname.endsWith("/init")) {
      const hk = u.searchParams.get("hk") || "";
      if (hk && !(await this.ctx.storage.get("hk"))) await this.ctx.storage.put("hk", hk);
      const jk = u.searchParams.get("jk") || "";
      if (jk && !(await this.ctx.storage.get("jk"))) await this.ctx.storage.put("jk", jk);
      return new Response("ok");
    }
    if ((req.headers.get("Upgrade") || "").toLowerCase() !== "websocket") return new Response("Expected WebSocket", { status: 426 });
    const used = new Set();
    for (const ws of this.ctx.getWebSockets()) { const t = this.ctx.getTags(ws)[0]; if (t) used.add(Number(t)); }
    let slot = Number(u.searchParams.get("slot") || "0");
    if (slot === 1) {
      if (used.has(1)) return new Response("Host Active", { status: 409 });
      const savedHk = await this.ctx.storage.get("hk");
      const reqHk = u.searchParams.get("hk") || "";
      if (savedHk && savedHk !== reqHk) return new Response("Forbidden", { status: 403 });
      if (!savedHk) {
        if (!reqHk) return new Response("Forbidden", { status: 403 });
        await this.ctx.storage.put("hk", reqHk);
      }
    } else {
      const savedJk = await this.ctx.storage.get("jk");
      const reqJk = u.searchParams.get("jk") || "";
      if (savedJk && savedJk !== reqJk) return new Response("Forbidden", { status: 403 });
      slot = [2, 3, 4].find(s => !used.has(s)) || 0;
    }
    if (!slot) return new Response("Room Full", { status: 409 });
    const pair = new WebSocketPair();
    const [client, server] = Object.values(pair);
    this.ctx.acceptWebSocket(server, [String(slot)]);
    const peers = [];
    for (const ws of this.ctx.getWebSockets()) {
      if (ws !== server) {
        const tg = Number(this.ctx.getTags(ws)[0] || 0);
        if (tg) peers.push(tg);
        try { ws.send(JSON.stringify({ type: "joined", slot })); } catch {}
      }
    }
    try { server.send(JSON.stringify({ type: "peers", slots: peers, you: slot })); } catch {}
    return new Response(null, { status: 101, webSocket: client });
  }
  async webSocketMessage(ws, msg) {
    const nowMs = Date.now(); this._rl = this._rl || new Map();
    const rl = this._rl.get(ws) || { n: 0, t: nowMs };
    if (nowMs - rl.t > 1000) { rl.n = 0; rl.t = nowMs; }
    if (++rl.n > 180) return;
    this._rl.set(ws, rl);
    const raw = String(msg || "");
    if (raw.length > 16384) return;
    const senderSlot = Number(this.ctx.getTags(ws)[0] || 0);
    let obj;
    try { obj = JSON.parse(raw); } catch { return; }
    if (!obj || typeof obj !== "object") return;
    if (obj.type === "aud" && raw.length > 2048) return;
    if (obj.type === "peers" || obj.type === "joined" || obj.type === "left") return;
    if (senderSlot !== 1 && obj.type === "rematch") delete obj.all;
      if (senderSlot !== 1 && (obj.type === "start" || obj.type === "over" || obj.type === "st" || obj.type === "lobby" || obj.type === "assign" || obj.type === "ev")) return;
    obj._slot = senderSlot;
    const out = JSON.stringify(obj);
    for (const peer of this.ctx.getWebSockets()) {
      if (peer !== ws) { try { peer.send(out); } catch {} }
    }
  }
  async webSocketError(ws) { await this.webSocketClose(ws); }
  async webSocketClose(ws, code = 1000, reason = "") {
    if (this._rl) this._rl.delete(ws);
    const slot = Number(this.ctx.getTags(ws)[0] || 0);
    try { ws.close(code || 1000, reason || ""); } catch {}
    for (const peer of this.ctx.getWebSockets()) {
      if (peer !== ws) { try { peer.send(JSON.stringify({ type: "left", slot })); } catch {} }
    }
  }
}

export default {
  async fetch(req, env) {
    const u = new URL(req.url);
    if (u.pathname.startsWith("/lobby/")) return env.LOBBY.get(env.LOBBY.idFromName("global")).fetch(req);
    if (u.pathname.endsWith("/init")) return J({ ok: false }, 403);
    if (u.pathname.startsWith("/room/")) {
      const rid = u.pathname.split("/")[2] || "";
      if (!ROOM_RE.test(rid)) return J({ ok: false, err: "BAD_ROOM_ID" }, 400);
      return env.ROOM.get(env.ROOM.idFromName(rid)).fetch(req);
    }
    return J({ ok: true, service: "stellar-online" });
  }
};
