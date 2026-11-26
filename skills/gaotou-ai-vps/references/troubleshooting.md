# 常见问题与排障指南 (`gaotou-ai-vps`)

当部署阶段输出 `停止：` 或验收出现 `FAIL` 时，先阅读报错原因并对照本手册修复，随后**重跑同一个阶段**即可。

## 1. 登录与免密配置阶段 (`connect.sh`)

- **密码登录失败**：
  - 核对云服务商后台的 root 密码；若刚在后台重装过 Ubuntu 系统，必须使用重装后生成的新密码。
  - 若服务商镜像强制首次登录改密（`You are required to change your password`），请用户先在服务商网页控制台（VNC）改一次密码后再运行。
- **重装系统后旧 `ssh 名称` 连不上**：
  - 重装系统会更换服务器 SSH 主机指纹。先在本机执行 `ssh-keygen -R 服务器IP`（非 22 端口执行 `ssh-keygen -R "[服务器IP]:端口"`）清除旧指纹，再用新密码重跑 `connect.sh`。
- **SSH 名称已被占用**：
  - `~/.ssh/config` 中已有同名 Host 指向其他机器。请换一个新别名（如 `ai2`、`yin1`），绝不覆盖用户原有配置。

## 2. 初始化与系统环境 (`init` / `base`)

- **系统版本不支持**：
  - 方案要求 **Ubuntu 22.04+ 或 Debian 12+**（推荐 **Ubuntu 24.04 LTS**）。若服务商默认装的是 CentOS / AlmaLinux，请用户在商家后台点 Reinstall / 重装系统换为 Ubuntu 24.04。
- **检测到非本工具创建的 3x-ui 数据库**：
  - 为防止误覆盖用户旧业务，脚本会自动停止。若确认是新机器无需保留旧数据，建议在后台重装干净的 Ubuntu 24.04。

## 3. 证书签发失败 (`cert`)

- **Let's Encrypt IP 证书申请失败**：
  1. 90% 的原因是云服务商后台的「安全组 / 防火墙（Security Group / Firewall）」未放行入站端口。请确认后台已放行 **TCP 80、443、2443、2096、53998**（若启用了 `--with-hy2` 需同时放行 **UDP 8443**；若启用了 `--with-ai` 需放行 **TCP 8318**）。
  2. 在本机测试 `curl -sS -m 10 -o /dev/null -w '%{http_code}\n' http://服务器IP/.well-known/acme-challenge/ping`，返回 `404` 说明 TCP 80 已通，重跑 `cert` 即可。
  3. 严禁修改脚本改用自签名证书。

## 4. 客户端与 CC / AGY 连通性问题

- **浏览器能开网页，但终端里的 CC (Claude Code) / Codex / OpenCode 连不上，或 AGY (Antigravity) 提示地区不支持**：
  1. 检查 Clash Verge Rev 是否只开了「系统代理」而**没开「虚拟网卡模式（TUN）」**。命令行工具和部分桌面 IDE 默认不读取系统 HTTP 代理，或者 WebRTC 暴露了国内真实 IP。
  2. 打开 Clash Verge Rev → 左侧设置 → 打开 **虚拟网卡模式（TUN）**（首次点击右侧齿轮安装服务），顶部模式选择 **规则（Rule）**。
  3. 打开 <https://ip.net.coffee/claude/> 确认出口 IP、DNS、WebRTC UDP 出口全部显示为你的海外服务器 IP。详细图文步骤见仓库 `docs/02-开启TUN接管终端与修复WebRTC泄露手册.md`。
- **晚高峰速度波动**：
  - 若使用的是国际原生双 ISP 线路（主打高纯净度住宅 IP），晚高峰遇到跨国链路丢包时，可在客户端切换到备用节点，或为服务器追加开启 Hysteria2 加速模块：
    `bash "$R" 名称 hy2 && bash "$R" 名称 save --lang zh`（记得在商家安全组放行 UDP 8443）。
