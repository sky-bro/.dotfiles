# 在新电脑上使用 Clash Verge Rev 和内置 Tailscale

只需复制本目录中的 [Script.js](Script.js) 和本文。适用于使用支持 Tailscale 出站的 Mihomo 内核的 macOS、Windows 客户端。无需运行 dotfiles 安装程序、Node.js 或独立 Tailscale 客户端。

外出时打开 Clash，公网沿用已有订阅规则，访问私网时内核按需连接 Tailscale。回家后从系统托盘或菜单栏退出 Clash。若需其他设备主动连入本机，请保留独立客户端方案。

## 安装和首次授权

1. 使用手机热点等外部网络，保持 DNS 自动获取。安装 [Clash Verge Rev 正式版](https://github.com/clash-verge-rev/clash-verge-rev/releases/latest)。Mac 也可运行 `brew install --cask clash-verge-rev`。
2. 在客户端自行导入可信订阅，选择可用节点和规则模式，先验证公网可用。如独立 Tailscale 正在接管相同网络，在本机断开它并保留登录。避免切断正在使用的远程连接。
3. 在「订阅 → 全局扩展脚本」备份原文。默认模板可以整体替换为 Script.js。已有自定义逻辑时，把新脚本的 main 改名为 applyTravel，在原 main 最终返回配置前调用 `return applyTravel(config)`。移除冲突的旧分流逻辑。
4. **只在 Clash 编辑器中填写下表参数**，保存并重新应用订阅。不要在仓库中填真实值。脚本是 JavaScript 文本，请勿双击执行。
5. 启用系统代理和 TUN，按提示安装服务或授权。浏览器如有 SmartProxy，切换为 System Proxy。
6. 打开 info 级别日志，访问一台有权限的 Tailscale 设备的 IP，触发首次登录。打开日志里的 Tailscale 官方登录链接，用自己的账号授权新设备。首次访问可能超时，登录后重试。每台电脑都要独立授权。

| 参数 | 在新电脑上填写的内容 |
|---|---|
| deviceName | 必填，每台设备唯一，例如 `"travel-laptop"`。用小写字母、数字和内部连字符 |
| subnets | 已发布并批准的 IPv4 子网数组，例如 `["192.0.2.0/24"]`。只访问 Tailnet 设备时保留空数组 |
| magicDomain | Tailscale 管理台 DNS 页的 MagicDNS 后缀，去掉通配符和末尾的点 |
| privateDomain | 内网域名后缀，例如 `"home.example"` |
| dnsIPv4 | 能通过 Tailscale 到达的内网 DNS，例如 `"192.0.2.53"`。和 privateDomain 一起填写或一起留空 |

示例地址仅用于说明。要复现家庭分流，请填写实际子网、私有域名和 DNS，并按需启用 MagicDNS。确认子网路由已批准且访问策略允许访问。脚本使用标准 Tailnet 地址段，不指定出口节点，不改变公网默认规则。

## 验证和排错

- 打开一个公网网站和一个内网服务。在 Clash 连接页检查内网请求命中 TAILSCALE-LAN，公网请求沿用订阅规则。
- 用 `nslookup` 加实际内网主机全名检查地址，再测试 MagicDNS 全名。内网域名应返回实际地址。退出并重开 Clash 后再次访问，确认无需重新授权。
- 无登录链接时，确认有流量命中规则，控制服务可达，且内核支持 tailscale 类型。检查订阅是否用更大的网段排除了 TUN 路由。脚本只移除完全匹配的排除项。
- 报名称冲突或 DNS 过滤模式不兼容时，先恢复原脚本，核对同名节点、策略组和 fake-ip-filter-mode。若当前局域网和远端子网重叠，请换热点测试。
- 撤销时恢复备份脚本并重新应用订阅，按需重连独立客户端。不要同步订阅、运行配置、授权链接、日志或 travel-tailnet 状态目录。只在本机保管备份。

[扩展脚本](https://www.clashverge.dev/guide/extend.html) · [Mihomo Tailscale](https://wiki.metacubex.one/config/proxies/tailscale/) · [子网路由](https://tailscale.com/docs/features/subnet-routers) · [MagicDNS](https://tailscale.com/docs/features/magicdns)
