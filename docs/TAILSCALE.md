# Clash Verge 与 Tailscale

外出时用 Clash 处理公网分流，私网和 MagicDNS 走 Tailscale，不启用出口节点。
新电脑使用自建 Trojan 时，先看[两项输入初始化](CLASH-TRAVEL.md)。新电脑可参考 [Mihomo 内置节点文档](https://wiki.metacubex.one/config/proxies/tailscale/)。本页介绍 macOS 上已有独立客户端时的迁移与回退。
两种方式不要同时接管相同路由。请在本机终端操作，切换会短暂重建 TUN。

## 本机专用参数

[示例](../config/tailscale/example.json) 只含文档示例地址。脚本从仓库外的
`~/.config/dotfiles/tailscale.json` 读取实际值。首次安装时在仓库根目录执行以下命令，
已存在的配置会保留。

```sh
mkdir -p ~/.config/dotfiles
(umask 077 && cp -n config/tailscale/example.json ~/.config/dotfiles/tailscale.json)
chmod 600 ~/.config/dotfiles/tailscale.json
```

用本机编辑器填写参数。此文件不需要订阅、密码或授权密钥。

| 参数 | 含义 |
|---|---|
| device、state | 唯一设备名与内核状态目录名。沿用已授权节点时保持两者不变 |
| networks、targets | 已批准的 IPv4 子网和逐一对应的验证地址。第一项指向可用的内网 HTTPS 服务 |
| domain、dns、host | 内网域名后缀、子网内的 DNS 地址和上述 HTTPS 服务的完整域名 |
| peer、peer_ip | 用于验证 MagicDNS 的节点短名及 Tailnet IPv4 地址 |

脚本自动从独立客户端取得 MagicDNS 后缀。替换网络时先恢复原始全局脚本，
避免残留旧策略。不要复制设备状态目录、生成配置、日志和备份到仓库。

## 安装和迁移

1. 从[官方发布页](https://github.com/clash-verge-rev/clash-verge-rev/releases/latest)安装 Clash Verge Rev 并导入订阅。
   以下命令额外需要 Homebrew Tailscale、Python 3、系统 Ruby 和 Node.js。
2. 如需独立服务，执行 `brew install tailscale` 和 `sudo brew services start tailscale`。
   本地代理可用后，按需运行 `sudo python3 config/tailscale/configure-proxy.py --apply`。
   该命令会备份服务配置并设置后台代理。默认依赖本地 7897 端口。
3. 执行 `sudo tailscale up --accept-routes=true --accept-dns=true --timeout=30s`，在本机完成登录。
   由 setup 的 config-tools 链接 [travel.py](../config/tailscale/travel.py) 到
   `~/.local/bin/tailscale-travel`。不运行整套安装时，也可使用 `python3 config/tailscale/travel.py`。
4. 在外部网络启动 Clash，启用规则模式、系统代理和 TUN，运行 `tailscale-travel --legacy`。
   确认独立模式正常后执行下方迁移命令。在 Clash 日志中打开官方登录页面，
   用原账号授权新节点。首次验证如因等待登录超时而回退，完成授权后重试。

```sh
python3 ~/.dotfiles/config/tailscale/embedded.py --apply
python3 ~/.dotfiles/config/tailscale/embedded.py --check
```

## 在家／外出切换

- 内置模式下，外出打开 Clash，回家从菜单栏退出，Wi-Fi DNS 保持自动。独立服务显示 Stopped 属正常。
- 独立模式下，外出先启动 Clash 再运行 `tailscale-travel`。回家先在本机运行
  `sudo tailscale down`，再退出 Clash。保留独立客户端的登录便于回退。
- 家里若需保持独立客户端在线，可关闭 TUN 和系统代理并保留内核，运行
  `sudo tailscale set --exit-node= --accept-routes=false`。外出再恢复子网路由。
- 需要入站 SSH 时使用独立客户端。只有需要全网出口时才单独配置 Exit Node。

## 验证和回退

内置模式的 --check 验证内核类型、子网路由、内网 DNS、MagicDNS 和两条 HTTPS 路径。
独立模式的 --check 只检查路由与网卡绑定。完整回退执行以下命令。

```sh
tailscale-travel --legacy
tailscale-travel --check
```

两套工具在修改前备份全局脚本和生成配置到 `~/.local/state/dotfiles-backups/`。
热加载失败时会尝试恢复。手工恢复前退出 Clash，将同一份备份的 Script.js 放回
应用数据目录的 profiles 子目录，clash-verge.yaml 放回应用数据目录，再启动 Clash。
若 TUN 重建导致独立路由丢失，重新执行 --legacy。内核尚未就绪时稍后重试。
如果子网不可达，检查路由批准、访问策略和本地网段冲突。
本机检查输出可能含地址，分享前请脱敏。

[Clash 扩展](https://www.clashverge.dev/guide/extend.html) ·
[Mihomo Tailscale](https://wiki.metacubex.one/config/proxies/tailscale/) ·
[Tailscale CLI](https://tailscale.com/docs/reference/tailscale-cli) ·
[子网路由](https://tailscale.com/docs/features/subnet-routers) ·
[Exit Node](https://tailscale.com/docs/features/exit-nodes)
