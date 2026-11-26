#!/usr/bin/env node
/**
 * 中心化品牌、热词与 VPS 推广位同步脚本 (零外部依赖)
 * 用法：
 *   node scripts/sync-brand.mjs          # 同步更新全仓 Markdown、服务端导出元数据及站点数据
 *   node scripts/sync-brand.mjs --check  # 校验全仓是否已与 config/brand.json 完全同步
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const CHECK = process.argv.includes("--check");
const cfg = JSON.parse(fs.readFileSync(path.join(ROOT, "config/brand.json"), "utf8"));

const enabledProviders = (cfg.vpsProviders || []).filter((p) => p.enabled !== false);
const toolsZh = (cfg.brand.hotToolsFull || cfg.brand.hotTools || []).join(" / ");
const toolsShort = (cfg.brand.hotTools || []).join(" · ");

function renderProvidersZh() {
  if (!enabledProviders.length) {
    return "> 暂未配置推荐服务商，请在 `config/brand.json` 中启用至少一项。";
  }
  const lines = [];
  for (const p of enabledProviders) {
    const stockBadge = p.inStock === false ? "（当前缺货，可先关注）" : "";
    lines.push(`### ${p.tagZh}：${p.nameZh}${stockBadge}`);
    lines.push("");
    if (p.highlightsZh) lines.push(`- **核心优势**：${p.highlightsZh}`);
    lines.push(`- **直达链接**：[**前往 ${p.nameZh} 官网选购**](${p.affiliateUrl})`);
    if (p.noteZh) lines.push(`- **选购提示**：${p.noteZh}`);
    lines.push("");
  }
  lines.push("> 透明说明：以上为糕头实测自用与筛选的邀请链接，通过链接购买你不会多花钱，糕头可能会获得平台返佣用于持续维护本开源项目。套餐库存与价格以官网实时显示为准。");
  return lines.join("\n");
}

function renderProvidersEn() {
  if (!enabledProviders.length) {
    return "> No VPS provider enabled yet. Enable at least one entry in `config/brand.json`.";
  }
  const lines = [];
  for (const p of enabledProviders) {
    const stockBadge = p.inStock === false ? " (Out of stock)" : "";
    lines.push(`### ${p.tagEn || p.tagZh}: ${p.nameEn || p.nameZh}${stockBadge}`);
    lines.push("");
    if (p.highlightsEn || p.highlightsZh) {
      lines.push(`- **Highlights**: ${p.highlightsEn || p.highlightsZh}`);
    }
    lines.push(`- **Order Link**: [**Visit ${p.nameEn || p.nameZh} Official Site**](${p.affiliateUrl})`);
    if (p.noteEn || p.noteZh) lines.push(`- **Notes**: ${p.noteEn || p.noteZh}`);
    lines.push("");
  }
  lines.push("> Disclosure: Referral links above support ongoing maintenance of this open-source project at no extra cost to you. Live plans and pricing are subject to the provider's website.");
  return lines.join("\n");
}

function renderFooterZh() {
  const tgPart = cfg.social.tgHandle ? ` · Telegram：[${cfg.social.tgHandle}](${cfg.social.tgUrl})` : "";
  const lines = [
    `- **图文教程主站**：<${cfg.brand.siteUrl}>（备用地址：<${cfg.brand.fallbackSiteUrl}>）`,
    `- **关注与交流**：X [${cfg.social.xHandle}](${cfg.social.xUrl})${tgPart} — ${cfg.social.supportNoteZh}`,
    `- **问题反馈**：[GitHub Issues](${cfg.social.issuesUrl})（提交截图或日志前请务必打码 IP、密码与订阅链接）`,
  ];
  if (cfg.companionGuide?.enabled) {
    lines.push("");
    lines.push(`> **${cfg.companionGuide.titleZh}**：${cfg.companionGuide.descZh} <${cfg.companionGuide.url}>`);
  }
  return lines.join("\n");
}

function renderFooterEn() {
  const tgPart = cfg.social.tgHandle ? ` · Telegram: [${cfg.social.tgHandle}](${cfg.social.tgUrl})` : "";
  const lines = [
    `- **Step-by-Step Website**: <${cfg.brand.siteUrl}/en/> (Mirror: <${cfg.brand.fallbackSiteUrl}>)`,
    `- **Follow & Contact**: X [${cfg.social.xHandle}](${cfg.social.xUrl})${tgPart} — ${cfg.social.supportNoteEn}`,
    `- **Bug Reports**: [GitHub Issues](${cfg.social.issuesUrl}) (Redact IPs, passwords and subscription URLs before posting)`,
  ];
  if (cfg.companionGuide?.enabled) {
    lines.push("");
    lines.push(`> **${cfg.companionGuide.titleEn}**: ${cfg.companionGuide.descEn} <${cfg.companionGuide.url}>`);
  }
  return lines.join("\n");
}

const BLOCKS = {
  HOT_TOOLS_ZH: `专为 **${toolsZh}** 等海外 AI 编程与生产力工具打造的纯净自建节点方案（支持随时扩展最新 AI 工具分流）。`,
  HOT_TOOLS_SHORT: toolsShort,
  PROVIDERS_ZH: renderProvidersZh(),
  PROVIDERS_EN: renderProvidersEn(),
  FOOTER_ZH: renderFooterZh(),
  FOOTER_EN: renderFooterEn(),
};

function replaceBlocks(content) {
  let next = content;
  for (const [key, val] of Object.entries(BLOCKS)) {
    const re = new RegExp(`(<!-- BRAND:${key}:START -->)[\\s\\S]*?(<!-- BRAND:${key}:END -->)`, "g");
    next = next.replace(re, `$1\n${val}\n$2`);
  }
  return next;
}

const dirty = [];

function writeOrCheck(relPath, nextContent) {
  const abs = path.join(ROOT, relPath);
  const prev = fs.existsSync(abs) ? fs.readFileSync(abs, "utf8") : null;
  if (prev === nextContent) return;
  if (CHECK) {
    dirty.push(relPath);
  } else {
    fs.mkdirSync(path.dirname(abs), { recursive: true });
    fs.writeFileSync(abs, nextContent, "utf8");
    console.log(`[sync-brand] updated ${relPath}`);
  }
}

for (const rel of [
  "README.md",
  "README.en.md",
  "docs/01-VPS选购与双ISP原生住宅IP避坑指南.md",
]) {
  const abs = path.join(ROOT, rel);
  if (!fs.existsSync(abs)) continue;
  const cur = fs.readFileSync(abs, "utf8");
  writeOrCheck(rel, replaceBlocks(cur));
}

const serverBrandMeta = JSON.stringify(
  {
    projectNameZh: cfg.brand.projectNameZh,
    projectNameEn: cfg.brand.projectNameEn,
    siteUrl: cfg.brand.siteUrl,
    repoUrl: cfg.brand.repoUrl,
    xHandle: cfg.social.xHandle,
    xUrl: cfg.social.xUrl,
    tgHandle: cfg.social.tgHandle || "",
    tgUrl: cfg.social.tgUrl || "",
    companionGuide: cfg.companionGuide,
  },
  null,
  2
) + "\n";

writeOrCheck("skills/gaotou-ai-vps/scripts/server/files/brand-meta.json", serverBrandMeta);

if (fs.existsSync(path.join(ROOT, "site"))) {
  writeOrCheck("site/src/data/brand.json", JSON.stringify(cfg, null, 2) + "\n");
}

if (CHECK) {
  if (dirty.length) {
    console.error("[sync-brand] out of sync files:\n  - " + dirty.join("\n  - "));
    process.exit(1);
  }
  console.log("[sync-brand] all targets in sync with config/brand.json");
}
