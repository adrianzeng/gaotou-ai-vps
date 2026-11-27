import { defineConfig } from "astro/config";

// 主站 https://gaotou.cc.cd 部署在根路径；GitHub Pages 备用地址可通过 SITE_URL / BASE_PATH 构建到子路径
const site = process.env.SITE_URL || "https://vps.gaotou.cc.cd";
const base = process.env.BASE_PATH || "/";

export default defineConfig({
  site,
  base,
  trailingSlash: "always",
  build: { format: "directory" },
});
