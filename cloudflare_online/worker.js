import { DurableObject } from "cloudflare:workers";

const J = (obj, st = 200) => new Response(JSON.stringify(obj), { status: st, headers: { "Content-Type": "application/json" } });

export class LobbyDO extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.players = new Map();
    this.invites = new Map();
    this.outcomes = new Map();
  }
  _prune(now) {
    for (const [k, v] of this.players) if (now - v.ts > 15000) this.players.delete(k);
    for (const [k, v] of this.invites) if (now > v.exp) this.invites.delete(k);
    for (const [k, v] of this.outcomes) if (now > v.exp) this.outcomes.delete(k);
  }
  async fetch(req) {
    const u = new URL(req.url), now = Date.now();
    this._prune(now);
    let body = {};
    if (req.method === "POST") { try { body = await req.json(); } catch { body = {}; } }

    if (u.pathname.endsWith("/ping")) {
      const dev = String(body.dev || "").trim();
      if (!dev) return J({ ok: false, err: "no_dev" }, 400);
      this.players.set(dev, {
        dev, name: String(body.name || "PILOT").slice(0, 12),
        ship: String(body.ship || "ship_first.png"), rank: String(body.rank || "BRONZE"),
        rp: Number(body.rp || 0), status: String(body.status || "IDLE"), ts: now
      });
      const list = Array.from(this.players.values()).sort((a, b) => b.ts - a.ts).slice(0, 40);
      const out = this.outcomes.get(dev) || null;
      if (out) this.outcomes.delete(dev);
      return J({ ok: true, count: this.players.size, players: list, incoming: this.invites.get(dev) || null, outcome: out });
    }
    if (u.pathname.endsWith("/invite")) {
      const from = String(body.from_dev || ""), to = String(body.to_dev || "");
      if (!from || !to || from === to) return J({ ok: false, err: "bad_target" });
      if (!this.players.has(to)) return J({ ok: false, err: "PLAYER OFFLINE" });
      if (this.invites.has(to)) return J({ ok: false, err: "PLAYER BUSY (PENDING INVITE)" });
      const id = crypto.randomUUID().slice(0, 8);
      this.invites.set(to, {
        id, from_dev: from, from_name: String(body.from_name || "PILOT").slice(0, 12),
        from_rank: String(body.from_rank || "BRONZE"), to_dev: to,
        mode: String(body.mode || "ARCADE"), arena: String(body.arena || "walls"),
        meta: body.meta || {}, exp: now + 18000
      });
      return J({ ok: true, id });
    }
    if (u.pathname.endsWith("/respond")) {
      const dev = String(body.dev || ""), iid = String(body.invite_id || ""), act = String(body.action || "DECLINE").toUpperCase();
      const inv = this.invites.get(dev);
      if (!inv || inv.id !== iid) return J({ ok: false, err: "INVITE EXPIRED" });
      this.invites.delete(dev);
      if (act === "ACCEPT") {
        const room_id = "r_" + inv.id + "_" + (now % 10000);
        this.outcomes.set(inv.from_dev, {
          id: inv.id, state: "ACCEPTED", room_id, mode: inv.mode, arena: inv.arena,
          peer_name: String(body.meta?.name || "ACE"), peer_meta: body.meta || {}, exp: now + 16000
        });
        return J({ ok: true, state: "ACCEPTED", room_id, mode: inv.mode, arena: inv.arena, host_meta: inv.meta });
      }
      this.outcomes.set(inv.from_dev, { id: inv.id, state: "DECLINED", peer_name: String(body.meta?.name || "PILOT"), exp: now + 10000 });
      return J({ ok: true, state: "DECLINED" });
    }
    return J({ ok: true, online: this.players.size });
  }
}

export class RoomDO extends DurableObject {
  async fetch(req) {
    if (req.headers.get("Upgrade") !== "websocket") return new Response("Expected WebSocket", { status: 426 });
    const u = new URL(req.url);
    const slot = String(u.searchParams.get("slot") || "1");
    const pair = new WebSocketPair();
    const [client, server] = Object.values(pair);
    this.ctx.acceptWebSocket(server, [slot]);
    const peers = [];
    for (const ws of this.ctx.getWebSockets()) {
      if (ws !== server) {
        const tags = this.ctx.getTags(ws);
        if (tags[0]) peers.push(Number(tags[0]));
        try { ws.send(JSON.stringify({ type: "joined", slot: Number(slot) })); } catch {}
      }
    }
    try { server.send(JSON.stringify({ type: "peers", slots: peers })); } catch {}
    return new Response(null, { status: 101, webSocket: client });
  }
  async webSocketMessage(ws, msg) {
    for (const peer of this.ctx.getWebSockets()) {
      if (peer !== ws) { try { peer.send(msg); } catch {} }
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
    if (u.pathname.startsWith("/lobby/")) {
      const stub = env.LOBBY.get(env.LOBBY.idFromName("global"));
      return stub.fetch(req);
    }
    if (u.pathname.startsWith("/room/")) {
      const rid = u.pathname.split("/")[2] || "default";
      const stub = env.ROOM.get(env.ROOM.idFromName(rid));
      return stub.fetch(req);
    }
    return J({ ok: true, service: "stellar-online" });
  }
};
