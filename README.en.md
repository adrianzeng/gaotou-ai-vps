# Gaotou AI VPS (`gaotou-ai-vps`)

[中文](./README.md) · **English** 

A clean, agent-automated overseas VPS setup built specifically for **CC (Claude Code), AGY (Antigravity), Codex, OpenCode, Cursor**, and daily cross-border developer workflows.

Why shared proxies break modern AI coding tools:
1. **Shared abused IPs**: Flagged as high-risk datacenter proxies, triggering instant account bans or endless CAPTCHAs;
2. **Split-routing & DNS leaks**: Missing auth/telemetry domains or local ISP DNS responses trigger `Region Not Supported`;
3. **CLI & WebRTC bypass**: System HTTP proxy alone misses terminal subprocesses (`CC`, `Codex`, `OpenCode`) and browser WebRTC UDP traffic.

**How this works**: Rent your own clean overseas VPS, paste one prompt into your local AI agent (`Codex`, `CC`, `AGY`, `OpenCode`, `Cursor`), and let it configure everything remotely in ~10 minutes — SSH key hardening, trusted Let's Encrypt IP certificates, dual Reality/TLS nodes, zero-leak AI routing rules, and a full automated verification suite.

---

## Step 1: Get a Clean Overseas VPS

<!-- BRAND:PROVIDERS_EN:START -->
### Gaotou's Daily Driver · Dual-ISP Residential IP: YIN-NET

- **Highlights**: Dual-ISP residential native IP · Ultra-low risk & high AI trust score for CC / AGY / Codex
- **Order Link**: [**Visit YIN-NET Official Site**](https://www.yin-net.com/aff.php?aff=1150)
- **Notes**: Used daily by Gaotou. Choose a US region and Ubuntu 24.04 (or Debian 12+); no manual SSH needed — your local AI configures everything. Live plans, stock and pricing are as shown on the official website.

> Disclosure: Referral links above support ongoing maintenance of this open-source project at no extra cost to you. Live plans and pricing are subject to the provider's website.
<!-- BRAND:PROVIDERS_EN:END -->

Make sure the OS is **Ubuntu 24.04 LTS** (or Debian 12+) and note down three items from the dashboard: **Server IPv4, initial root password (or SSH key), and SSH port (default 22)**. Do not install anything manually on the server.

---

## Step 2: Let Your Local AI Configure Everything

Paste the following prompt into your local AI coding assistant:

```text
Please set up my new server using the Gaotou AI VPS (gaotou-ai-vps) plan.

Repository: https://github.com/adrianzeng/gaotou-ai-vps
Clone this repository locally, read AGENTS.md and skills/gaotou-ai-vps/SKILL.md in full,
and run its scripts step by step to deploy and verify my server.
Never print passwords, keys, or subscription URLs in chat.

My server:
- IP:
- Login method: initial password (prompt me via system dialog — do not ask me to paste it in chat)
- SSH username: root (change manually if your provider assigned a different user)
- SSH port: 22 (enter the actual SSH port from your dashboard — some providers assign random ports)
- Alias for passwordless SSH login: ai
```

In ~10 minutes:
- Enter your root password once in the native OS password dialog;
- Password SSH login is disabled once your local ED25519 key is verified (`ssh ai`);
- All credentials and subscription URLs — including **both the Clash Subscription URL (for PC / Android / Router) and the Shadowrocket Subscription URL (for iPhone / iPad)** — are saved locally to your Desktop (`my-server-ai-subscriptions-and-accounts-en.md`, mode `0600`; never echoed in chat for security).

<details>
<summary>Curious what AI actually does on your server? Expand Flowchart & Manual vs. AI Comparison</summary>

```mermaid
flowchart TD
    A["1. Local SSH Key Bootstrap<br/>OS password dialog (never in chat)<br/>ED25519 key + ~/.ssh/config alias"] --> B["2. Per-Server Random Secrets<br/>Fresh UUID, X25519 Reality keys & tokens<br/>Locked in /etc/gaotou-ai-vps (0600)"]
    B --> C["3. OS Hardening & BBR<br/>TCP BBR + high-concurrency sysctl<br/>UFW firewall + disable SSH password login"]
    C --> D["4. Trusted Public IP Certificate<br/>Let's Encrypt short-lived IP cert (no domain needed)<br/>Auto-renewed every 6 hours"]
    D --> E["5. Dual-Protocol Core Setup<br/>SHA256-verified 3x-ui + Xray<br/>Reality (443) + VLESS-TLS (2443) written to SQLite"]
    E --> F["6. Local Anti-Leak Subscription Layer<br/>Nginx (2096) -> local sub-proxy<br/>Encrypted DoH + no-resolve + CC/AGY/Codex rules"]
    F --> G["7. Self-Maintenance Timers<br/>Daily local ruleset refresh<br/>Automated config & DB backups"]
    G --> H["8. 30+ Checks & Desktop Delivery<br/>Full verification PASS -> private Desktop .md<br/>Clash + Shadowrocket URLs ready to import"]
```

| Dimension | Manual Setup (1–3 hrs) | Generic One-Click Scripts | AI Agent Setup (`gaotou-ai-vps`) |
| :--- | :--- | :--- | :--- |
| **Effort** | SSH, CLI packages, web UI forms, manual keys | Manual SSH + blind bash menu | **1 repo prompt + 1 OS password dialog** |
| **Secrets** | Root password often left enabled | Prints raw links in terminal | Zero secrets in chat; saved to `0600` Desktop file |
| **TLS Cert** | Buy a domain or enable unsafe `insecure=1` | Self-signed certs | **Domain-free** trusted Let's Encrypt IP cert |
| **Routing** | Third-party online subconverters (leaks your IP!) | Raw `vless://` link only | **Built-in local converter** with CC/AGY anti-leak rules |

</details>

---

## Step 3: Import Subscription & Enable TUN Mode

- **Desktop (Windows / macOS / Linux)**: Install [Clash Verge Rev](https://github.com/clash-verge-rev/clash-verge-rev/releases), import the **Clash Subscription URL**, select **Rule** mode, and turn on **TUN Mode** so terminal tools (`CC`, `Codex`, `OpenCode`), desktop IDEs (`AGY`), and WebRTC all route cleanly.
- **iPhone / iPad**: Import the **Shadowrocket Subscription URL** in Shadowrocket.
- **Device Limit Reminder**: Your computer and phone can use the server at the same time, **but keep simultaneous connected devices to at most 3** (e.g., 1 computer + 1–2 mobile devices) and never share your subscription URL with others — excessive concurrent devices can trigger AI account risk flags.
- **Verify**: Open <https://ip.net.coffee/claude/> and confirm your exit IP, DNS, and WebRTC UDP all match your server IP with a healthy AI trust score (70+).

---

## Links & Support

<!-- BRAND:FOOTER_EN:START -->
- **Step-by-Step Website**: <https://vps.gaotou.cc.cd/en/> (Mirror: <https://adrianzeng.github.io/gaotou-ai-vps/>)
- **Follow & Contact**: X [@gaotoubit](https://x.com/gaotoubit) · Telegram: [@gaotou_ai](https://t.me/gaotou_ai) — Follow Gaotou on X for hands-on CC, AGY, Codex & OpenCode tips. Reach out on X or Telegram if you need remote setup assistance.
- **Bug Reports**: [GitHub Issues](https://github.com/adrianzeng/gaotou-ai-vps/issues) (Redact IPs, passwords and subscription URLs before posting)
<!-- BRAND:FOOTER_EN:END -->

## License

[MIT](./LICENSE)
