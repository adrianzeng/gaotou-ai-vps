# 糕头 AI VPS (`gaotou-ai-vps`)

**中文** · [English](./README.en.md) 

<!-- BRAND:HOT_TOOLS_ZH:START -->
专为 **CC (Claude Code) / AGY (Antigravity) / Codex / OpenCode / Cursor** 等海外 AI 编程与生产力工具打造的纯净自建节点方案（支持随时扩展最新 AI 工具分流）。
<!-- BRAND:HOT_TOOLS_ZH:END -->

用共享节点跑 **CC**、**AGY**、**Codex**、**OpenCode** 最常踩的三个坑：
1. **万人共用脏 IP**：风控库识别为高危代理，账号秒封或无限循环弹人机验证；
2. **漏分流与锁区报错**：部分子域名漏走本地网络或本地 DNS 抢答，导致 `Region Not Supported`；
3. **终端与桌面客户端不走系统代理**：浏览器能打开网页，但命令行里的 CC / Codex 或桌面版 AGY 依然超时报错，且浏览器 WebRTC 暴露国内真实 IP。

**这套方案的解法非常简单**：自己租一台干净的海外服务器（推荐双 ISP 住宅属性原生 IP），**不用懂 Linux、也不用自己登服务器敲命令**——直接把本仓库地址丢给你电脑上的 AI Agent，10 分钟全自动远程配好并完成全量安全验收，手机和电脑导入订阅就能稳稳用上。

---

## 配好之后你将拥有

- **一条只属于你自己的纯净独享线路**：主节点 `Reality (TCP 443)` + 备用节点 `VLESS-TLS (TCP 2443)` 自动故障切换；电脑、命令行终端、手机、软路由全平台通用。
- **全栈海外 AI 工具零泄露分流**：内置 **CC、AGY、Codex、OpenCode、Cursor、Windsurf、OpenRouter、Copilot、Grok、Perplexity** 等全量域名置顶分流 + 海外加密 DoH 解析 + 全局 `no-resolve` 防 DNS 泄露；同时淘宝、B 站、微信（含海外 ASN 节点）保持直连不减速。
- **正规受信任 HTTPS 证书（无需买域名）**：自动签发并每 6 小时巡检续期 Let's Encrypt 正规 IP 证书，客户端全程严格校验，绝不用自签名证书凑合。
- **按需扩展的高阶能力**：
  - `--with-hy2`：一键开启复用正规 IP 证书的 **Hysteria2** 抗丢包加速节点（适合跨国弱网或晚高峰提速）；
  - `forward`：内置无损独立的 `nftables` 端口转发命令（适合手里有中转机的进阶玩家做「中转机 → 双 ISP 落地机」串联）；
  - `--with-ai`：可选部署自动空闲热更新的 `CLIProxyAPI` 接口中台。
- **零日常维护负担**：服务器自动关闭 SSH 密码登录（仅认你电脑上的密钥），分流规则每日自动刷新，配置每日加密备份。

---

## 四步快速通关

### 第 1 步：准备一台干净的海外 VPS

<!-- BRAND:PROVIDERS_ZH:START -->
### 糕头自用主力 · 双ISP原生住宅IP：YIN-NET（荫云）

- **核心优势**：双ISP住宅属性原生IP · 风控极低不易弹验证 · 跑 CC / AGY / Codex 信任评分表现优异
- **直达链接**：[**前往 YIN-NET（荫云） 官网选购**](https://www.yin-net.com/aff.php?aff=1150)
- **选购提示**：糕头自己日常跑 AI 工具在用的服务商。下单建议选美国等海外 AI 全量支持地区，系统选 Ubuntu 24.04（或 Debian 12+）。买完不用手动登服务器，直接交给本地 AI 自动配好。具体套餐配置、实时价格与库存以官网显示为准。

> 透明说明：以上为糕头实测自用与筛选的邀请链接，通过链接购买你不会多花钱，糕头可能会获得平台返佣用于持续维护本开源项目。套餐库存与价格以官网实时显示为准。
<!-- BRAND:PROVIDERS_ZH:END -->

买完后在商家后台确认系统是 **Ubuntu 24.04**（或 Debian 12+），记下三样信息即可：**服务器公网 IP、root 初始密码（或密钥文件）、SSH 端口（默认 22）**。**服务器上你什么都不用装，也不用登录它。**

> 详细选机逻辑见：[01-VPS选购与双ISP原生住宅IP避坑指南](./docs/01-VPS选购与双ISP原生住宅IP避坑指南.md)

---

### 第 2 步：把仓库地址发给本地 AI 自动架设

打开你电脑上任意具备本地命令执行能力的 AI 工具（如 **Codex、CC、AGY、OpenCode、Cursor** 等），复制下面这段话填好 IP 后发给它：

```text
请按「糕头 AI VPS（gaotou-ai-vps）」方案配置我新买的海外服务器。

方案仓库：https://github.com/adrianzeng/gaotou-ai-vps
请先把该项目克隆到本机，完整阅读 AGENTS.md 与 skills/gaotou-ai-vps/SKILL.md，
严格按照里面的安全规则和阶段脚本完成远程部署与全量验收。
如果你无法在我的电脑上执行本地命令，请直接告诉我。

我的服务器信息：
- 服务器 IP：
- 登录方式：初始密码（请弹出密码框让我自己输入，不要让我发在聊天记录里）
- SSH 用户名：root（如商家分配了其他用户名请手动修改）
- SSH 端口：22（请填写商家后台显示的实际 SSH 端口，部分服务商会分配随机端口）
- 给服务器设置免密登录的别名：ai
```

**接下来只需等待约 10 分钟**：
- 开始时电脑会弹出一个系统原生密码框，输入一次服务器 root 密码即可（**密码不会进入 AI 聊天记录**）；
- 配好后服务器会自动关闭密码登录，以后你在终端输入 `ssh ai` 就能直接免密进入；
- 验收全部 `PASS` 后，AI 会在你的**电脑桌面**自动生成一份私密文件 `我的服务器-ai-订阅和账号.md`（为防止链接泄露，AI 不会把订阅地址直接打印在聊天窗口里）。打开这份桌面文件，里面直接包含**电脑/安卓用的 Clash 订阅地址**和**苹果手机用的 Shadowrocket 订阅地址**。

<details>
<summary>国内 AI 拒答或手边没有 AI？点此查看「无 AI 纯手动一键部署」路线</summary>

完整图文流程图（含**国内连不上 GitHub 时用系统自带 PowerShell 让海外服务器自拉取代码**的零依赖方案）见 👉 **[04-无AI纯手动一键部署流程图与操作手册](./docs/04-无AI纯手动一键部署流程图与操作手册.md)**。

若本机已有 [Git for Windows](https://git-scm.com/download/win)（Git Bash）或使用 macOS 终端，只需复制以下 3 段即可一键跑通（把 `1.2.3.4` 换成你的服务器 IP）：

```bash
git clone https://github.com/adrianzeng/gaotou-ai-vps.git
cd gaotou-ai-vps/skills/gaotou-ai-vps

# 1. 给服务器设置免密登录的别名（按后台实际信息修改 IP 和 PORT，用户名默认 root）
IP="1.2.3.4"
PORT="22"
USER_NAME="root"
ALIAS="ai"
bash scripts/local/connect.sh --alias "$ALIAS" --host "$IP" --port "$PORT" --user "$USER_NAME" --password-dialog

# 2. 一键上传 + 自动跑完所有阶段与 30+ 项验收 + 保存订阅到桌面
R=scripts/local/remote.sh
bash "$R" "$ALIAS" upload && \
bash "$R" "$ALIAS" init --ip "$IP" --alias "$ALIAS" --timezone America/Los_Angeles && \
bash "$R" "$ALIAS" all && \
bash "$R" "$ALIAS" save --lang zh
```

*(可选：若想同时开启 Hysteria2 抗丢包高速节点，在 `init` 那行末尾加 `--with-hy2`，并在商家后台放行 `UDP 8443`。)*

</details>

<details>
<summary>好奇 AI 在服务器上到底做了什么？点此展开「AI 自动化流程图 vs 传统手工部署」</summary>

#### 1. AI 全自动部署 8 步闭环（全程幂等可重跑）

```mermaid
flowchart TD
    A["1. 本机弹窗免密建联<br/>生成 ED25519 密钥写入 ~/.ssh/config<br/>密码绝不进 AI 聊天框"] --> B["2. 独立随机凭据初始化<br/>上传引擎，随机生成 UUID / Reality 密钥 / Token<br/>锁入服务器 /etc/gaotou-ai-vps (0600)"]
    B --> C["3. 系统加固与内核调优<br/>开启 TCP BBR、UFW 最小化放行端口<br/>彻底关闭 SSH 密码登录"]
    C --> D["4. 免域名正规 IP 证书<br/>向 Let's Encrypt 申请受信任短期 IP 证书<br/>配置每 6 小时自动巡检续签"]
    D --> E["5. 双协议节点直写数据库<br/>校验 SHA256 安装 3x-ui + Xray<br/>直写 Reality(443) + VLESS-TLS(2443)"]
    E --> F["6. 本地防泄露订阅中间层<br/>Nginx(2096) 反代本地 sub-proxy<br/>下发 DoH + no-resolve + CC/AGY 专属规则"]
    F --> G["7. 自动运维与备份定时任务<br/>每日凌晨刷新服务器本地规则镜像<br/>每日自动备份面板与凭据"]
    G --> H["8. 30+ 项全量验收与桌面交付<br/>全部 PASS 后静默生成本机桌面 .md 文件<br/>内含 Clash 与 Shadowrocket 订阅地址"]
```

#### 2. 以前手工搭 vs 传统一键脚本 vs 现在 AI 部署

| 维度 | 以前纯手工搭（1～3 小时） | 传统网上一键脚本 | 现在 AI Agent 部署（本方案） |
| :--- | :--- | :--- | :--- |
| **操作门槛** | 查教程、敲 SSH、开网页后台填十几个框 | 自己登 SSH 盲跑脚本，报错自己搜 | **发仓库链接 + 给 IP + 弹窗输 1 次密码** |
| **机密安全** | 常不关密码登录，易被全球肉鸡撞库 | 节点链接直接明文打印在终端屏幕 | 弹窗不经聊天记录；订阅静默写入桌面 `600` 文件 |
| **HTTPS 证书** | 自己买域名绑解析，或用假证书开 `insecure` | 多半用自签证书，易遭中间人劫持 | **免买域名**自动签发 Let's Encrypt 正规公网 IP 证书 |
| **Clash 分流** | 贴去第三方免费“订阅转换”网站（极易泄密变万人骑） | 只吐裸节点链接，无分流规则 | **服务器本地内置转换层**，原生防 DNS/WebRTC 泄露 |
| **报错排障** | 80 端口未放行或版本冲突直接卡死 | 脚本中途崩掉直接退出 | AI 主动定位原因、指导放行端口并原地幂等续跑 |

</details>

---

### 第 3 步：导入订阅并打开「虚拟网卡（TUN）」

- **Windows / macOS / Linux（强烈推荐 Clash Verge Rev）**：
  1. 下载安装 [Clash Verge Rev](https://github.com/clash-verge-rev/clash-verge-rev/releases)；
  2. 打开桌面的 `我的服务器-ai-订阅和账号.md`，复制 **Clash 订阅地址** 导入客户端；
  3. 顶部代理模式选 **「规则（Rule）」**；
  4. **关键一步**：打开 **「虚拟网卡模式（TUN）」**（首次开启点旁边的齿轮安装服务）。只有打开 TUN，命令行里的 **CC / Codex / OpenCode** 子进程以及浏览器的 WebRTC UDP 流量才会完整走加密隧道！详见 [02-开启TUN接管终端与修复WebRTC泄露手册](./docs/02-开启TUN接管终端与修复WebRTC泄露手册.md)。
- **iPhone / iPad**：使用 **Shadowrocket** 导入文件中的 **Shadowrocket 订阅地址**。
- **软路由（OpenClash）**：在「配置订阅」填入同一个 Clash 订阅地址（内核选 Meta，关闭在线订阅转换）。

> ⚠️ **多设备连接上限提醒**：同一台服务器支持你自己的**电脑 + 手机同时在线使用**，但建议**同时连接的设备不要超过 3 台**（例如 1 台电脑 + 1～2 部手机/平板），且**切勿将订阅地址分享给他人共用**——过多设备或异地多人同时并发，容易抢占带宽并触发 CC / AGY 等平台的账号异常风控。

---

### 第 4 步：1 分钟防封与纯净度自检

导入并开启 TUN 后，用浏览器打开 **<https://ip.net.coffee/claude/>** 核对三件事：
1. **出口 IP**：显示的是你这台海外服务器的 IP；
2. **零泄露**：DNS 出口全部在海外，且 **WebRTC 的 UDP 出口也是你服务器的 IP**（绝不能出现国内 IP）；
3. **AI 信任评分**：双 ISP 原生住宅 IP 通常评分表现极佳（70 分以上即可稳用）。

---

## 日常体检与进阶玩法

以后想检查服务器证书、节点和防火墙状态，直接发给 AI：

```text
请按 gaotou-ai-vps 方案只读体检我的服务器：ssh ai
先阅读 skills/gaotou-ai-vps/SKILL.md 的日常体检部分，把验收结果告诉我，不要在聊天里显示任何密码或订阅地址。
```

更多客户端说明与进阶中转配置见：[03-客户端导入与gaotou.cc.cd域名部署指南](./docs/03-客户端导入与gaotou.cc.cd域名部署指南.md)。

---

## 教程站与交流反馈

<!-- BRAND:FOOTER_ZH:START -->
- **图文教程主站**：<https://vps.gaotou.cc.cd>（备用地址：<https://adrianzeng.github.io/gaotou-ai-vps/>）
- **关注与交流**：X [@gaotoubit](https://x.com/gaotoubit) · Telegram：[@gaotou_ai](https://t.me/gaotou_ai) — 日常在 X 实测分享 CC、AGY、Codex、OpenCode 等工具技巧与避坑经验；如果部署时遇到特殊卡点需要远程搭把手，欢迎在 X 或 Telegram 联系糕头。
- **问题反馈**：[GitHub Issues](https://github.com/adrianzeng/gaotou-ai-vps/issues)（提交截图或日志前请务必打码 IP、密码与订阅链接）
<!-- BRAND:FOOTER_ZH:END -->

## License

[MIT](./LICENSE)
