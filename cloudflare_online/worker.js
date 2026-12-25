import { DurableObject } from "cloudflare:workers";

const _sha = async (s) => { const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(String(s))); return Array.from(new Uint8Array(b)).map(x => x.toString(16).padStart(2, "0")).join(""); };
const J = (obj, st = 200) => new Response(JSON.stringify(obj), { status: st, headers: { "Content-Type": "application/json" } });

export class LobbyDO extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.players = new Map();
    this.invites = new Map();
    this.outcomes = new Map();
    this.rooms = new Map();
    this.mmQueue = new Map();
    this.rl = new Map();
    this.doneResp = new Map();
    this.tokens = new Map();
    this.secrets = new Map();
  }
  _prune(now) {
    for (const [k, v] of this.players) if (now - v.ts > 16000) this.players.delete(k);
    for (const [k, v] of this.invites) if (now > v.exp) this.invites.delete(k);
    for (const [k, v] of this.outcomes) if (now > v.exp) this.outcomes.delete(k);
    for (const [k, v] of this.rooms) if (now > v.exp) this.rooms.delete(k);
    for (const [k, v] of this.mmQueue) if (now - v.ts > 15000) this.mmQueue.delete(k);
    for (const [k, v] of this.rl) if (now - v.t > 15000) this.rl.delete(k);
    for (const [k, v] of this.doneResp) if (now > v.exp) this.doneResp.delete(k);
  }
  async fetch(req) {
    const u = new URL(req.url), now = Date.now();
    this._prune(now);
    let body = {};
    if (req.method === "POST") { try { body = await req.json(); } catch { body = {}; } }

        const rk = (body.from_dev || body.dev || "");
    if (u.pathname.endsWith("/invite") || u.pathname.endsWith("/respond") || u.pathname.endsWith("/matchmake") || u.pathname.endsWith("/room_open")) {
      if (!rk || !this.tokens.has(rk) || !body.tok || body.tok !== this.tokens.get(rk)) return J({ ok: false, err: "UNAUTHORIZED" }, 403);
    }
    if (rk && (u.pathname.endsWith("/invite") || u.pathname.endsWith("/matchmake") || u.pathname.endsWith("/room_open"))) {
      const r = this.rl.get(rk) || { n: 0, t: now };
      if (now - r.t > 15000) { r.n = 0; r.t = now; }
      if (++r.n > 14) return J({ ok: false, err: "RATE LIMIT: SLOW DOWN" }, 429);
      this.rl.set(rk, r);
    }
    if (u.pathname.endsWith("/ping")) {
      const dev = String(body.dev || "").trim();
      if (!dev) return J({ ok: false, err: "no_dev" }, 400);
      if (!/^[A-Za-z0-9_-]{4,32}$/.test(dev)) return J({ ok: false, err: "bad_dev" }, 400);
      const rpVal = Math.max(0, Math.min(99999, Number(body.rp || 0) || 0));
      const secH = body.sec ? await _sha(body.sec) : "";
      if (!secH) return J({ ok: false, err: "NO_SECRET" }, 403);
      if (this.secrets.has(dev) && this.secrets.get(dev) !== secH) return J({ ok: false, err: "UNAUTHORIZED" }, 403);
      this.secrets.set(dev, secH);
      const tok = this.tokens.get(dev) || crypto.randomUUID().slice(0, 12);
      this.tokens.set(dev, tok);
      this.players.set(dev, {
        dev, name: String(body.name || "PILOT").replace(/[^\w .-]/g, "").slice(0, 12) || "PILOT",
        ship: String(body.ship || "ship_first.png").slice(0, 40), rank: String(body.rank || "BRONZE").slice(0, 14),
        rp: rpVal, status: String(body.status || "IDLE").slice(0, 12), ts: now
      });
      const list = Array.from(this.players.values()).sort((a, b) => b.ts - a.ts).slice(0, 40);
      const out = this.outcomes.get(dev) || null;
      if (out) this.outcomes.delete(dev);
      const openRooms = Array.from(this.rooms.values()).slice(0, 12);
      return J({ ok: true, tok, count: Math.max(0, this.players.size - 1), total: this.players.size, players: list, rooms: openRooms, incoming: this.invites.get(dev) || null, outcome: out });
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
        arena: String(body.arena || "walls"), meta: body.meta || {}, exp: now + 18000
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
        const room_id = inv.room_id || ("r_" + inv.id + "_" + (now % 10000));
        this.outcomes.set(inv.from_dev, {
          id: inv.id, state: "ACCEPTED", room_id, mode: inv.mode, arena: inv.arena,
          peer_name: String(body.meta?.name || "ACE"), peer_meta: body.meta || {}, exp: now + 16000
        });
        const rAcc = { ok: true, state: "ACCEPTED", room_id, mode: inv.mode, arena: inv.arena, host_meta: inv.meta };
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
        if (odeV !== dev && o.mode === mode) {
          this.mmQueue.delete(odeV);
          const room_id = "mm_" + crypto.randomUUID().slice(0, 8);
          this.outcomes.set(odeV, { state: "ACCEPTED", room_id, mode, arena, peer_meta: body.meta || {}, exp: now + 16000 });
          return J({ ok: true, state: "MATCHED", room_id, role: "client", slot: 2, mode, arena, host_meta: o.meta || {} });
        }
      }
      this.mmQueue.set(dev, { dev, mode, arena, meta: body.meta || {}, ts: now });
      return J({ ok: true, state: "WAITING" });
    }
    if (u.pathname.endsWith("/room_open")) {
      const rid = String(body.room_id || "").slice(0, 20);
      if (!rid) return J({ ok: false }, 400);
      if (body.close) { this.rooms.delete(rid); return J({ ok: true }); }
      if (!this.rooms.has(rid) && this.rooms.size >= 32) return J({ ok: false, err: "ROOMS FULL" }, 429);
      this.rooms.set(rid, {
        room_id: rid, host_name: String(body.host_name || "PILOT").slice(0, 12),
        mode: String(body.mode || "COOP_WAVE"), arena: String(body.arena || "walls"),
        cnt: Number(body.cnt || 1), max: 4, exp: now + 20000
      });
      return J({ ok: true });
    }
    return J({ ok: true, online: this.players.size });
  }
}

export class RoomDO extends DurableObject {
  async fetch(req) {
    if (req.headers.get("Upgrade") !== "websocket") return new Response("Expected WebSocket", { status: 426 });
    const u = new URL(req.url);
    const used = new Set();
    for (const ws of this.ctx.getWebSockets()) { const t = this.ctx.getTags(ws)[0]; if (t) used.add(Number(t)); }
    let slot = Number(u.searchParams.get("slot") || "0");
    if (slot === 1) { if (used.has(1)) slot = 0; } else { slot = [2, 3, 4].find(s => !used.has(s)) || 0; }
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
    const raw = String(msg || "");
    if (raw.length > 16384) return;
    const senderSlot = Number(this.ctx.getTags(ws)[0] || 0);
    let obj;
    try { obj = JSON.parse(raw); } catch { return; }
    if (!obj || typeof obj !== "object") return;
    if (senderSlot !== 1 && (obj.type === "start" || obj.type === "over" || obj.type === "st" || obj.type === "lobby" || obj.type === "assign" || obj.type === "ev")) return;
    obj._slot = senderSlot;
    const out = JSON.stringify(obj);
    for (const peer of this.ctx.getWebSockets()) {
      if (peer !== ws) { try { peer.send(out); } catch {} }
    }
  }
  async webSocketClose(ws) {
    const slot = Number(this.ctx.getTags(ws)[0] || 0);
    for (const peer of this.ctx.getWebSockets()) {
      if (peer !== ws) { try { peer.send(JSON.stringify({ type: "left", slot })); } catch {} }
    }
  }
}

export default {
  async fetch(req, env) {
    const u = new URL(req.url);
    if (u.pathname.startsWith("/lobby/")) return env.LOBBY.get(env.LOBBY.idFromName("global")).fetch(req);
    if (u.pathname.startsWith("/room/")) return env.ROOM.get(env.ROOM.idFromName(u.pathname.split("/")[2] || "default")).fetch(req);
    return J({ ok: true, service: "stellar-online" });
  }
};
