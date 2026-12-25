export default {
  async fetch(request) {
    const url = new URL(request.url);
    const dev = (url.searchParams.get("dev") || "").toUpperCase();
    const transport = (url.searchParams.get("t") || "").toLowerCase();
    const ip = request.headers.get("CF-Connecting-IP") || "";
    const ipv6Prefix = ip.includes(":") ? ip.split(":").slice(0, 4).join(":") + ":" : "";

    if (url.pathname === "/whoami") {
      return Response.json({ ip, ipv6_prefix: ipv6Prefix });
    }
    if (url.pathname === "/version") {
      return Response.json({ latest_version: "1.0.0", latest_code: 1, force: false, sha256: "", changelog: "Smooth 60FPS, 4P LAN Squad, Glow VFX & Test Flight!", download_url: "https://github.com/Vortex-Gen/StellarArenaProMobile/releases/latest/download/stellararena-release-signed.apk" });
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
