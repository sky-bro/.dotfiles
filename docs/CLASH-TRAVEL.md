# 新电脑的 Clash Verge 分流

## macOS 自建 Trojan 初始化

用 [setup.sh](../setup.sh) 直接在 Clash Verge Rev 注册包含 Trojan 和内置 Tailscale 的本地配置 **Travel**。无需订阅、
独立 Tailscale 或额外的全局脚本。仅在 macOS 上使用此入口。默认关闭。

如果已经安装 Clash Verge Rev，先从菜单栏彻底退出，关闭窗口仍会在后台运行。进入 dotfiles 仓库根目录执行以下命令。
第一条仅预览，不读入链接、不创建文件。第二条打开勾选界面，按 Enter 审核并确认。

```sh
./setup.sh --check --without software --without configuration --with config-clash-travel
./setup.sh --apply --without software --without configuration --with config-clash-travel
```

新电脑还需要安装应用时，在第二条末尾追加 `--with clash-verge-rev`，
或在清单里同时勾选应用和 `config-clash-travel`。其他软件和配置按需选择。

### 两项输入

1. 粘贴 `trojan://` 链接。密码含特殊字符时按 URL 百分号编码。仅支持 TCP/TLS，
   默认端口 443，UDP 开启，ALPN 默认 h2 和 http/1.1。支持 sni 或 peer、
   alpn、fp、udp、allowInsecure。默认验证证书。链接明确设置 allowInsecure=1
   会关闭验证并给出警告，建议使用正确的证书和 SNI。未知参数或其他传输类型会被拒绝。
2. 输入家庭域名后缀，如 `home.example`。无需输入协议或具体主机名。
   两项输入都不回显。不要把真实值写入脚本、命令行、Git 或问题报告。

### 注册与验证

[生成器](../config/clash-travel/setup.py) 直接写入 macOS 原生数据目录
`~/Library/Application Support/io.github.clash-verge-rev.clash-verge-rev/`。

- `profiles/<UID>.yaml` 保存配置和明文节点密码，权限为 0600。原始链接和备注不保存。
  脚本还创建独立的扩展文件。真实参数仅保存在本机，不要同步应用数据或备份。
- 注册前检查应用进程，使用系统 Ruby 读取 YAML。已有 `profiles.yaml` 会先备份为同目录的
  `profiles.yaml.<时间>-<随机值>.bak`，再原子更新。原有条目、全局脚本和当前选择保留。
  全新目录会初始化索引并选中 Travel。
- 已有同名本地配置时直接保留，不再询问。非交互模式只复用已注册的 Travel。
  同名远端订阅、缺失配置文件、无法识别的索引都会中止注册。
  旧版生成的 `~/.config/dotfiles/clash-travel.yaml` 不再使用，也不会删除。

1. 启动 Clash Verge，在「订阅」选择 **Travel**，无需手动导入。确认规则模式、系统代理和 TUN 已开启。
   已有的全局扩展仍会生效，检查是否重复添加 Tailscale 规则。独立客户端不要同时接管相同路由。
   Chrome 如使用 SmartProxy，选择 System Proxy。
2. 连接外部网络，访问一台家庭设备，查看 info 日志中的 Tailscale 官方授权链接。
   用自己的账号完成首次设备授权。启动可能需要几秒，授权后重试。
3. 验证内网主机名解析到真实地址，连接页命中 TAILSCALE-LAN。验证公网访问，
   完全退出再打开，确认无需再次授权。回家从菜单栏退出即可。

家庭 DNS 默认为 `192.168.31.2`，按 /24 推导主网。设备名由本机主机名生成并附加
`-clash`，重名时在本地文件中调整 hostname。家庭域名、主网和 Tailnet 走
Tailscale，其余常用私网与国内 IP 直连，剩余流量走 Trojan。需在 Tailnet
允许对应子网路由及 DNS 访问。额外子网和 MagicDNS 后缀不会自动发现。
需要这些功能时，把额外的 IP-CIDR 规则放在私网直连之前，或使用下方手动模板。
只在本地修改 DNS 地址时，同步调整主网的 IP-CIDR 规则。

### 更新、故障排查和回退

更新节点时在 Clash Verge 内编辑 Travel。需要回退时，先切回原来的配置，再从应用中移除 Travel。
如索引损坏，退出应用，保留当前索引的副本，确认备份时间后再恢复对应的 `profiles.yaml`。
若注册后还新增过其他配置，优先在应用内回退，避免恢复旧索引时遗漏新条目。

如提示进程未退出，确认已从菜单栏退出并在本机终端重试。若应用升级后索引格式变化，
请先核对原生格式，不要手动清空索引。若链接格式报错，检查是否包含不支持的 WebSocket、
gRPC 或其他参数。若内核不识别 tailscale，更新支持该协议的 Clash Verge Rev。
setup 不会自动重启应用或切换系统代理。

```sh
python3 -B config/clash-travel/test_setup.py
```

[Clash Verge 本地导入](https://www.clashverge.dev/guide/profile.html) ·
[Mihomo Trojan](https://wiki.metacubex.one/config/proxies/trojan/) ·
[Mihomo Tailscale](https://wiki.metacubex.one/config/proxies/tailscale/)

## 已有订阅或 Windows 电脑的手动模板

复制 [通用配置目录](../config/clash-travel/) 中的
[安装说明](../config/clash-travel/README.md) 和 [全局脚本](../config/clash-travel/Script.js)。
安装、按设备授权、验证、排错、撤销以及官方参考链接都收在说明中。
独立客户端的旧版迁移脚本和个人网络手册不随模板分发。

在仓库根目录运行以下命令可生成仅含这两个文件的压缩包。每次使用新目录，避免旧压缩包残留文件。

```sh
out=$(mktemp -d) && git archive --format=zip -o "$out/Clash-Travel.zip" HEAD:config/clash-travel README.md Script.js && echo "$out/Clash-Travel.zip"
```

维护模板时运行 `node config/clash-travel/test.cjs`。测试只使用文档示例网段。
请在客户端编辑器里填写真实参数。Git 忽略规则无法保护对已跟踪模板的直接修改。
