# 客户端导入速查与 `gaotou.cc.cd` 图文站免费部署指南

## 一、各平台客户端推荐与订阅选择

打开部署完成后桌面生成的 `我的服务器-<名称>-订阅和账号.md`，里面包含**两条独立身份的订阅地址**（互不干扰，任一泄露可单独重置）：

| 设备平台 | 推荐客户端 | 导入哪一条订阅 | 核心设置要点 |
| :--- | :--- | :--- | :--- |
| **Windows / macOS / Linux** | [Clash Verge Rev](https://github.com/clash-verge-rev/clash-verge-rev/releases) | **Clash 订阅地址** | 选 **规则（Rule）** 模式 + 打开 **虚拟网卡（TUN）** |
| **iPhone / iPad** | Shadowrocket（美区 App Store） | **Shadowrocket 订阅地址** | 全局路由选 **配置（Config）** 或按需代理 |
| **Android** | [FlClash](https://github.com/chen08209/FlClash/releases) / Clash Meta for Android | **Clash 订阅地址** | 选 **规则** 模式，开启 VPN 虚拟网卡开关 |
| **软路由（OpenWrt）** | OpenClash | **Clash 订阅地址** | 内核选 **Meta**，在「配置订阅」添加链接，**关闭在线订阅转换** |

> ⚠️ **设备数量限制提醒**：电脑和手机可以同时连接使用，但**同时在线设备请控制在 3 台以内**（仅限本人使用，切勿将订阅链接分享给朋友或多人合租），避免多终端异地并发导致带宽拥堵或触发海外 AI 账号风控。

> 备选提示：如果你习惯使用 Windows 上的 `v2rayN`，请导入 **Shadowrocket 那一行的订阅地址**（纯节点订阅），路由选「绕过大陆」并开启顶部 TUN 模式；但为了获得完整的 CC / AGY / Codex / OpenCode 精细分流与防 DNS 泄露保护，桌面端仍首推 **Clash Verge Rev**。

---

## 二、如何将本仓库 `site/` 图文站零成本绑定到 `gaotou.cc.cd`

本仓库的 `site/` 目录是一套静态中英双语图文站。**千万不要把它装在你自用的流量中转或节点 VPS 上**（避免暴露你自用机器的真实 IP），直接使用免费的 **Cloudflare Pages** 托管即可：

### 方式 A：Cloudflare Pages 托管主域名 `gaotou.cc.cd`（最推荐，全球 CDN + 自动 HTTPS）

1. **在 DNSHE 将域名 NS 托管至 Cloudflare**
   - 登录免费注册了 `gaotou.cc.cd` 的 [DNSHE](https://www.dnshe.com/) 面板；
   - 登录 [Cloudflare](https://dash.cloudflare.com/) 点击 **Add a domain（添加站点）**，输入 `gaotou.cc.cd`，选 **Free（免费计划）**；
   - 复制 Cloudflare 分配给你的两个 Nameserver（形如 `xxx.ns.cloudflare.com`），回到 DNSHE 后台修改 `gaotou.cc.cd` 的 NS 服务器保存，等待约 10–30 分钟生效。

2. **一键连接 GitHub 自动构建发布**
   - 在 Cloudflare 左侧进入 **Workers & Pages** → **Create** → **Pages** → **Connect to Git**，选择你的 GitHub 仓库 `gaotou-ai-vps`；
   - 构建参数填写：
     - **Root directory（根目录）**：`site`
     - **Build command（构建命令）**：`npm run build`
     - **Build output directory（输出目录）**：`dist`
   - 部署成功后，在项目的 **Custom domains（自定义域）** 中填入 `gaotou.cc.cd`，Cloudflare 会自动签发边缘 SSL 证书（`.cc.cd` 已收录进全球 PSL 公共后缀列表，完美支持 HTTPS）。
   - *命令行一键发布备选*：本机装好依赖后也可直接在 `site/` 目录执行 `npx wrangler login && npm run release`。

### 方式 B：GitHub Pages 自动备用站（推送即上线）

本仓库已内置 `.github/workflows/site-pages.yml`：
- 在你的 GitHub 仓库进入 `Settings` → `Pages` → `Build and deployment` 下将 `Source` 选为 **GitHub Actions**；
- 每次你修改 `config/brand.json` 并运行 `node scripts/sync-brand.mjs` 推送到 `main` 分支后，GitHub Actions 会自动为你构建并更新备用图文站。

> **到期备忘**：`gaotou.cc.cd` 当前到期日为 `2027-11-15`，建议在日历提前一个月设置免费续期提醒；同时 `README` 中保留了 GitHub Pages 备用地址作为双保险。
