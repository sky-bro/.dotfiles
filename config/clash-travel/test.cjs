const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const source = fs.readFileSync(path.join(__dirname, "Script.js"), "utf8");
function render(values) {
  let js = source;
  for (const [key, value] of Object.entries(values)) {
    js = js.replace(new RegExp("const " + key + " = [^;]+;"), "const " + key + " = " + JSON.stringify(value) + ";");
  }
  return new Function(js + "\nreturn main;")();
}
const basic = {deviceName: "travel-laptop"};
const settings = {...basic, subnets: ["192.0.2.0/24", "198.51.100.0/24"],
  privateDomain: "home.example", dnsIPv4: "192.0.2.53", magicDomain: "demo.example"};
assert.throws(() => render({})({}), /deviceName/);
assert.throws(() => render({...basic, privateDomain: "home.example"})({}), /DNS/);
assert.throws(() => render({...basic, subnets: ["0.0.0.0/0"]})({}), /IPv4/);
assert.throws(() => render(basic)({proxies: [{name: "TAILSCALE-LAN", type: "direct"}]}), /conflict/);
assert.equal(render(basic)({}).rules.length, 2);
const apply = render(settings);
const config = apply({rules: ["MATCH,DIRECT"], tun: {"route-exclude-address": ["192.0.2.0/24", "203.0.113.0/24"]},
  dns: {"nameserver-policy": {"+.other.example": "203.0.113.53"}}});
assert.deepEqual(config.tun["route-exclude-address"], ["203.0.113.0/24"]);
assert.equal(config.rules.length, 7);
assert.equal(config.rules.at(-1), "MATCH,DIRECT");
assert.deepEqual(config.dns["nameserver-policy"], {"+.home.example": "udp://192.0.2.53:53#TAILSCALE-LAN",
  "+.demo.example": "tailscale://TAILSCALE-LAN", "+.other.example": "203.0.113.53"});
assert.deepEqual(apply(JSON.parse(JSON.stringify(config))), config);
if (process.argv.includes("--print")) process.stdout.write(JSON.stringify(config));
