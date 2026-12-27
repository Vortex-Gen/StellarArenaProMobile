export default {
  async fetch(request, env = {}) {
    const url = new URL(request.url);
    const dev = (url.searchParams.get("dev") || "").toUpperCase();
    const transport = (url.searchParams.get("t") || "").toLowerCase();
    const ip = request.headers.get("CF-Connecting-IP") || "";
    const ipv6Prefix = ip.includes(":") ? ip.split(":").slice(0, 4).join(":") + ":" : "";

    if (url.pathname === "/whoami") {
      return Response.json({ ip, ipv6_prefix: ipv6Prefix });
    }
    if (url.pathname === "/version") {
      return getVersionInfo(request, env);
    }

    const HOME_WIFI_IPS = [];
    const HOME_WIFI_PREFIXES = [];
    const OWNER_DEVICES = ["YOUR_16_CHAR_DEV_ID"];

    if (OWNER_DEVICES.includes(dev)) {
      return Response.json({ ads: false, mode: transport === "mobile" ? "owner_4g5g" : "owner_wifi" });
    }
    const isHomeWifi = HOME_WIFI_IPS.includes(ip) || (ipv6Prefix && HOME_WIFI_PREFIXES.includes(ipv6Prefix));
    if (transport !== "mobile" && isHomeWifi) {
      return Response.json({ ads: false, mode: "home_wifi" });
    }
    return Response.json({ ads: true, mode: transport === "mobile" ? "mobile_live" : "public_live" });
  }
};

async function getVersionInfo(req, env) {
  const cache = caches.default, ck = new Request(new URL("/version", req.url));
  const hit = await cache.match(ck);
  if (hit) return hit;
  let meta = { latest_version: env.LATEST_VERSION || "1.0.0", latest_code: Number(env.LATEST_CODE || 0), force: false, sha256: env.APK_SHA256 || "", changelog: "Bug fixes & performance!", download_url: "https://github.com/Vortex-Gen/StellarArenaProMobile/releases/latest/download/stellararena-release-signed.apk" };
  try {
    const r = await fetch("https://api.github.com/repos/Vortex-Gen/StellarArenaProMobile/releases/latest", { headers: { "User-Agent": "StellarGuard/1.0" } });
    if (r.ok) {
      const rel = await r.json(), assets = rel.assets || [];
      const vj = assets.find(a => a.name === "version.json");
      if (vj) { const vr = await fetch(vj.browser_download_url); if (vr.ok) Object.assign(meta, await vr.json()); }
      const apk = assets.find(a => a.name.endsWith(".apk"));
      if (apk) {
        meta.download_url = apk.browser_download_url;
        if (!meta.sha256 && typeof apk.digest === "string" && apk.digest.startsWith("sha256:")) meta.sha256 = apk.digest.slice(7);
      }
      if (rel.body && !vj) meta.changelog = String(rel.body).slice(0, 180);
    }
  } catch {}
  const res = new Response(JSON.stringify(meta), { headers: { "Content-Type": "application/json", "Cache-Control": "max-age=300" } });
  await cache.put(ck, res.clone()); return res;
}
