// Copy into Clash Verge's global extension editor. Edit only the local copy.
function main(config) {
  const deviceName = "";     // Required. Unique device name, e.g. travel-laptop
  const subnets = [];        // Approved routes, e.g. ["192.0.2.0/24"]
  const magicDomain = "";    // Optional. Your tailnet's MagicDNS suffix
  const privateDomain = "";  // Optional. Set together with dnsIPv4
  const dnsIPv4 = "";        // IPv4 address of a resolver reachable via Tailscale

  const name = "TAILSCALE-LAN";
  const label = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;
  const domain = value => value.length <= 253 && value.includes(".") &&
    value.split(".").every(part => label.test(part));
  const ipv4 = value => value.split(".").length === 4 &&
    value.split(".").every(n => /^(0|[1-9][0-9]{0,2})$/.test(n) && Number(n) <= 255);
  if (!label.test(deviceName)) throw new Error("Set deviceName to a unique lowercase DNS label.");
  if ((magicDomain && !domain(magicDomain)) ||
      ((privateDomain || dnsIPv4) && (!domain(privateDomain) || !ipv4(dnsIPv4))) ||
      (privateDomain && privateDomain === magicDomain)) {
    throw new Error("Check domain suffixes and the private DNS IPv4 address.");
  }
  for (const cidr of subnets) {
    const [ip, prefix, extra] = cidr.split("/");
    if (extra !== undefined || !ipv4(ip) || !/^([1-9]|[12][0-9]|3[0-2])$/.test(prefix)) {
      throw new Error("Use IPv4 subnet routes with prefix lengths 1–32.");
    }
  }
  const proxies = config.proxies || [];
  if (proxies.some(p => p.name === name && p.type !== "tailscale") ||
      (config["proxy-groups"] || []).some(p => p.name === name)) {
    throw new Error("TAILSCALE-LAN name conflict. Check previous extensions.");
  }
  const dns = config.dns || {};
  if ((dns["fake-ip-filter-mode"] || "blacklist") !== "blacklist") {
    throw new Error("Check fake-ip-filter-mode before merging this extension.");
  }
  config.proxies = [...proxies.filter(p => p.name !== name), {
    name, type: "tailscale", hostname: deviceName, "state-dir": "./travel-tailnet",
    "accept-routes": true, udp: true, "ip-version": "ipv4-prefer"
  }];
  const routes = [...new Set(["100.64.0.0/10", "fd7a:115c:a1e0::/48", ...subnets])];
  const tun = config.tun || {};
  tun["route-exclude-address"] = (tun["route-exclude-address"] || [])
    .filter(net => !routes.includes(net));
  config.tun = tun;
  const domains = [privateDomain, magicDomain].filter(Boolean);
  dns.enable = true;
  if (domains.length) {
    dns["fake-ip-filter"] = [...new Set([
      ...(dns["fake-ip-filter"] || ["*.lan", "*.local", "*.arpa"]),
      ...domains.map(d => "+." + d)
    ])];
    const policy = dns["nameserver-policy"] || {};
    if (privateDomain) policy["+." + privateDomain] = "udp://" + dnsIPv4 + ":53#" + name;
    if (magicDomain) policy["+." + magicDomain] = "tailscale://" + name;
    dns["nameserver-policy"] = policy;
  }
  config.dns = dns;
  const first = [
    ...domains.map(d => "DOMAIN-SUFFIX," + d + "," + name),
    ...routes.map(net => (net.includes(":") ? "IP-CIDR6," : "IP-CIDR,") + net + "," + name + ",no-resolve")
  ];
  config.rules = [...first, ...(config.rules || []).filter(rule => !first.includes(rule))];
  return config;
}
