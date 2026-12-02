---
name: gaotou-ai-vps
description: 按「糕头 AI VPS（gaotou-ai-vps）」方案，把一台全新的 Ubuntu / Debian 海外 VPS 全自动配置成专为 CC (Claude Code)、AGY (Antigravity)、Codex、OpenCode、Cursor 等海外 AI 工具优化的纯净独享节点服务器：建立 ssh 别名免密登录、签发受信任的 Let's Encrypt IP 证书（6 小时自动续期）、部署 3x-ui（Reality 443 + VLESS-TLS 2443）、防 DNS/WebRTC 泄露的本地规则镜像订阅，并支持按需启用 Hysteria2 高速抗丢包节点、nftables 流量中转转发与 CLIProxyAPI 接口中台。当用户要求按糕头方案配服务器、搭节点、解决 CC/AGY 锁区或连不上、检查/修复已部署服务器时使用。
---

# 糕头 AI VPS (`gaotou-ai-vps`)

把用户新买的海外 VPS，全自动配置成一套干净、安全、专为 **CC (Claude Code)、AGY (Antigravity)、Codex、OpenCode、Cursor** 等海外 AI 工具优化的独享网络环境。全部动作由本目录脚本幂等完成；你负责：核对信息、按顺序运行脚本、读懂报错并修复、完成全量验收后把结果交付给用户。

架构设计理由见 [references/design.md](references/design.md)；报错排障先查 [references/troubleshooting.md](references/troubleshooting.md)。

## 语言规范

用户用什么语言交流，你就全程用同一种语言提问、播报进度并交付说明。导出本机登录信息文件时用 `--lang` 指定对应语言（默认 `zh`，支持 `en`、`ja`、`ko` 等）。

## 安全铁律（必须严格遵守）

1. **只操作用户本次指定的这一台服务器**。严禁登录、读取或修改任何其他服务器；`~/.ssh/config` 中已有条目一律不动。
2. **绝不在对话里回显任何机密**。root 密码、SSH 私钥、3x-ui 面板密码、订阅地址、Hysteria2 密码、CLIProxyAPI Key 均不得打印、复述或拼进明文命令行参数。最终凭据只通过 `remote.sh <别名> save` 写入用户本机权限 `600` 的桌面文件中，你只告知文件路径。
3. **每台服务器独立随机生成全部凭据**。绝不复用其他机器的 UUID、Reality 密钥对、shortId 或订阅路径。
4. **必须使用 Let's Encrypt 签发的正规受信任 IP 证书**。若申请失败（最常见是云厂商安全组未放行 TCP 80），停下来指导用户放行后重跑 `cert`，**绝不退回自签名证书或让用户开启跳过证书验证（`insecure`）**。
5. **保持经过兼容性验证的内核版本**（3x-ui v3.8.5、Xray v26.7.28，确保 Mihomo / Clash Verge Rev 与 iOS Shadowrocket 同时稳定可用）。
6. 任一阶段报错时，修复原因后**重跑同一个阶段**即可（所有阶段均幂等可重入），不要手动绕过检查。

## 第一步：向用户核对信息

用户通常是复制 `README.md` 里的提示词发给你的。**已经提供的信息不要重复追问**，只一次性补问缺失的必填项（用户名未填默认 `root`，但**很多服务商会分配随机 SSH 端口，若用户未填或不确定，请提醒用户去后台核对实际端口号**）：

```text
请告诉我以下信息（在云服务商后台即可看到）：
1. 服务器公网 IPv4：
2. 登录方式：初始密码（推荐让我弹窗给你输入，不要发在聊天里），或密钥文件在本机的路径（支持 .zip）
3. SSH 用户名：root（默认 root，如有不同请修改）
4. SSH 端口：请填后台显示的实际端口号（常见为 22，部分商家会随机分配 5 位端口）
5. 给服务器设置免密登录的别名：例如 ai 或 yin，配好后输入 ssh ai 即可免密登录

可选（不填则按默认精简最优方案部署）：
6. 机房所在城市或国家（用于设时区，如洛杉矶、东京、首尔；不填默认按美西或 UTC 设置）
7. 可选扩展功能（默认不开启，保持轻量高速）：
   - 是否同时开启 Hysteria2 抗丢包加速节点？（国际原生线路晚高峰想提速可选）
   - 是否同时安装 CLIProxyAPI 自建 AI 接口中台？（2G 内存以上机器可选）
```

### 密码安全输入方式
- **默认首选（Windows / macOS / Linux 桌面环境）**：直接运行 `connect.sh ... --password-dialog`。运行前先提醒用户：「马上会在你电脑上弹出一个密码输入框，请在弹窗里输入服务器的 root 密码，密码不会进入聊天记录。」
- **无图形界面环境**：让用户在自己的终端执行 `bash "<本skill目录>/scripts/local/connect.sh" --alias 名称 --host IP --port 端口 --user 用户名 --password-prompt`。
- **若用户已将密码发在对话中**：先写入权限 `0700` 临时目录下的文件，再传 `--password-file`（脚本用完立即自动销毁该文件）：
  ```bash
  umask 077; d=$(mktemp -d); printf '%s' '用户提供的密码' > "$d/pw"; echo "$d/pw"
  ```

### 时区参考
洛杉矶/圣何塞/美西 `America/Los_Angeles`，纽约/美东 `America/New_York`，东京 `Asia/Tokyo`，首尔 `Asia/Seoul`，新加坡 `Asia/Singapore`，香港 `Asia/Hong_Kong`，伦敦 `Europe/London`，法兰克福 `Europe/Berlin`。无法确定时使用 `Etc/UTC`。

## 第二步：建立本机 `ssh <名称>` 免密登录

记本 `SKILL.md` 所在目录为 `$SKILL`。所有本地编排命令均在**用户自己的电脑**上执行：

- **Windows 环境自检**：先运行 `bash --version`。若不可用，自动执行 `winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements` 安装 Git for Windows，随后使用 `"C:\Program Files\Git\bin\bash.exe"` 执行脚本（确保 `ssh -V` 为 OpenSSH 8.4+）。不要要求用户安装 WSL。

```bash
# 方式 A：弹出系统原生密码框由用户输入密码（推荐）
bash "$SKILL/scripts/local/connect.sh" --alias 名称 --host IP --port 端口 --user 用户名 --password-dialog

# 方式 B：使用服务商提供的私钥文件（或 zip 压缩包）
bash "$SKILL/scripts/local/connect.sh" --alias 名称 --host IP --port 端口 --user 用户名 --key 密钥路径

# 方式 C：使用用完即焚的临时密码文件
bash "$SKILL/scripts/local/connect.sh" --alias 名称 --host IP --port 端口 --user 用户名 --password-file 临时文件路径
```

脚本会将独立生成的 ED25519 密钥存入 `~/.ssh/gaotou-ai-vps/<名称>/`，备份并更新 `~/.ssh/config` 顶部 Host 配置，验证免密登录可用。

## 第三步：分阶段远程部署

按顺序逐阶段执行，每完成一个阶段用简短一句话向用户播报进度：

```bash
R="$SKILL/scripts/local/remote.sh"
bash "$R" 名称 upload
bash "$R" 名称 init --ip IP --alias 名称 --timezone 时区 [--with-hy2] [--with-ai] [--quota-gb 1000 --reset-day 1]
bash "$R" 名称 base       # 时区、依赖、BBR+TCP高并发调优、UFW防火墙、关闭SSH密码登录
bash "$R" 名称 cert       # Let's Encrypt 正规 IP 证书 + 6小时续期定时任务 + Nginx
bash "$R" 名称 xui        # 3x-ui、固定兼容版 Xray、Reality 443、VLESS-TLS 2443、双订阅身份
bash "$R" 名称 sub        # CC/AGY/Codex/OpenCode 强化分流规则镜像、订阅防泄露中间层
# 若 init 时指定了 --with-hy2，执行：
bash "$R" 名称 hy2        # Hysteria2 高速节点（直接复用正规 IP 证书，无需跳过验证）
# 若 init 时指定了 --with-ai，执行：
bash "$R" 名称 cliproxy   # CLIProxyAPI 接口服务与管理中心
bash "$R" 名称 maint      # 规则每日刷新、配置每日自动备份（及可选 CLIProxyAPI 空闲热更新）
bash "$R" 名称 verify --full
```

- **可选功能扩展说明**：
  - **流量校准（通用）**：`bash "$R" 名称 traffic --used-gb 已用GB --count both|out|in|max`。
  - **搬瓦工官方 API 流量同步（可选）**：`bash "$R" 名称 kiwivm --veid 数字 --key-file 临时Key文件`。
  - **流量中转服务器端口转发（可选，适合有独立中转机的进阶用户）**：
    ```bash
    bash "$R" 名称 forward --add --listen-port 本机转发端口 --target-ip 落地机IP --target-port 落地机端口
    bash "$R" 名称 forward --list
    ```
- 仅支持 **Ubuntu 22.04+ / Debian 12+**。若系统不符，指导用户在服务商后台重装为 **Ubuntu 24.04 LTS** 后重跑。

## 第四步：验收与交付

1. 确认 `verify --full` 每一项均为 `PASS`。若有 `FAIL`，按 `references/troubleshooting.md` 修复并重跑对应阶段。
2. 将全部订阅与登录信息安全导出到用户桌面（不在终端打印内容）：
   ```bash
   bash "$R" 名称 save --lang zh
   ```
3. 从用户本机测试订阅端口连通性（返回 `404` 代表网络连通且正规 HTTPS 证书握手正常）：
   ```bash
   curl -sS -o /dev/null -w '%{http_code}\n' --max-time 10 https://IP:2096/
   ```
4. 用清晰简短的话完成交付提醒：
   - 以后在终端输入 `ssh 名称` 即可免密登录服务器；
   - 告知桌面生成的 `我的服务器-名称-订阅和账号.md` 文件路径，并明确说明：**为了防泄露不在聊天框打印链接，打开这份桌面文件就能看到「Clash 订阅地址（电脑/安卓/软路由用）」和「Shadowrocket 订阅地址（iPhone/iPad 用）」**（提醒用户不要发群或截图）；
   - **多设备连接上限提醒**：支持用户自己的手机和电脑同时在线使用，但务必提醒用户**同时连接的设备不要超过 3 台**，切勿外传共享，以免触发 AI 平台异地多端风控；
   - **跑 CC / AGY / Codex / OpenCode 的核心动作**：电脑安装 **Clash Verge Rev**，导入文件中的 **Clash 订阅地址**，选择 **「规则（Rule）」模式**，并**务必打开「虚拟网卡模式（TUN）」**！（只开系统代理时，命令行里的 CC / Codex / OpenCode 子进程以及浏览器的 WebRTC 不会完整走隧道，容易出现连不上或地区报错）；iPhone 使用 Shadowrocket 导入 **Shadowrocket 订阅地址**；
   - 导入后用浏览器打开 <https://ip.net.coffee/claude/> 自检三项：① 显示服务器 IP；② DNS 出口在海外、WebRTC 的 UDP 出口也是服务器 IP（无国内 IP 泄露）；③ 查看 AI 信任评分（双 ISP 原生住宅 IP 通常评分很高；若买到低分普通机房 IP 低于 70 分，可联系服务商更换或退换）；
   - 图文手册与排障指南：<https://vps.gaotou.cc.cd>。

## 日常体检与后续维护

当用户以后说「帮我检查一下 `ssh 名称` 这台服务器」时：先运行 `bash "$R" 名称 upload`，再运行 `bash "$R" 名称 verify --full` 做只读全量体检，汇报结果并在征得用户同意后再修复异常项。
