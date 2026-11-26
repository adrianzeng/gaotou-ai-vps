# 架构设计详解 (`gaotou-ai-vps`)

本文档说明「糕头 AI VPS」方案每一层组件的设计原因与安全边界。改动部署逻辑前请先阅读本文档。

## 整体拓扑结构

```text
你的电脑 / 终端 (CC, AGY, Codex, OpenCode, Cursor) / 手机 / 软路由
  ├─ Clash / Mihomo 订阅 ─── HTTPS 2096 ─ Nginx ─ 订阅防泄露层(2097) ─ 3x-ui 订阅(2095)
  ├─ Shadowrocket 订阅 ───── HTTPS 2096 ─ 同上
  ├─ 本地规则集镜像 ──────── HTTPS 2096 /rules/ ─ Nginx 静态直出本机规则库
  ├─ 主力节点 Reality ────── TCP 443    ─ Xray（未认证探测流量回落至 127.0.0.1:8443 真实证书页）
  ├─ 备用节点 VLESS+TLS ──── TCP 2443   ─ Xray（挂载同一张受信任 Let's Encrypt IP 证书）
  └─ 可选高速节点 Hysteria2 ─ UDP 8443   ─ Hysteria2（--with-hy2 启用，挂载同一张正规 IP 证书）

运维与扩展（按需开启）
  ├─ ssh <名称> ──────────── TCP 22（仅接受本机 ED25519 密钥，彻底关闭密码登录）
  ├─ 3x-ui 管理面板 ──────── HTTPS 53998 + 随机长路径
  ├─ CLIProxyAPI（可选）──── HTTPS 8318 ─ Nginx ─ 127.0.0.1:8317（--with-ai 启用）
  └─ nftables 转发（可选）── 独立命名表 gaotou_forward（中转机将指定端口 TCP/UDP 转发至落地机）
```

## 为什么专门针对 CC / AGY / Codex / OpenCode 做这套设计？

1. **全量海外 AI 工具域名置顶分流 + 防 DNS 抢答泄露**
   - 很多用户明明开了代理，用 **AGY (Antigravity)** 仍报地区不支持，或用 **CC (Claude Code)** 频繁掉线弹验证，根源往往是部分鉴权/遥测子域名（如 `antigravity-pa.googleapis.com`、`cloudcode-pa.googleapis.com`、`+.antigravity-unleash.goog`、`claudeusercontent.com`、`openrouter.ai`、`opencode.ai` 等）漏进了普通规则或先被国内 DNS 解析暴露了省份位置。
   - 本方案在 `clash-template.yaml` 中将 CC、AGY、Codex、OpenCode、Cursor、Windsurf、Copilot、Grok、Perplexity 等全部相关域名排在最顶层走专属隧道，并为其单独指定海外加密 DoH（`1.1.1.1` / `8.8.8.8`）配合 `respect-rules: true`；同时所有 IP 类规则强制附带 `no-resolve`，彻底阻断本地 DNS 泄露。
2. **微信与国内流量丝滑直连**
   - 保留国内域名/IP 直连与腾讯海外自治系统（`IP-ASN,132203`）直连兜底，开启虚拟网卡（TUN）全天写代码时，微信收发图片、国内网站访问不绕路、不转圈。
3. **正规 Let's Encrypt IP 证书（无需域名，绝不自签名）**
   - 使用独立虚拟环境中的 Certbot 5.x 申请 Let's Encrypt `shortlived` IP 证书，每 6 小时自动巡检续期并联动重载 Nginx、3x-ui（以及可选的 Hysteria2）。客户端全程开启严格 TLS 证书验证，杜绝中间人劫持。
4. **Hysteria2 正规证书融合升级（`--with-hy2`）**
   - 当用户选购双 ISP 原生住宅 IP 服务器（如 YIN-NET）时，IP 纯净度极高，但部分国际原生路由在晚高峰可能出现轻微 UDP/TCP 波动。启用 `--with-hy2` 后，脚本自动部署 Hysteria2 并直接复用本机正规 Let's Encrypt IP 证书（`insecure=0`），在不牺牲安全性的前提下跑满跨国带宽。
5. **无损独立的 `nftables` 端口转发（`forward`）**
   - 针对拥有「高速中转机 + 纯净双 ISP 落地机」双机架构的用户，提供 `gaotou-vps forward` 子命令，在独立的 `table ip gaotou_forward` 命名空间内管理 DNAT/MASQUERADE 规则，绝不执行危险的全局 `flush ruleset`，与 UFW 防火墙安全共存。
