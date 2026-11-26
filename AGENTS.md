# Agent 自动化执行入口 (gaotou-ai-vps)

当用户向你提供本仓库（本地路径或 GitHub 地址），并要求**架设/配置海外服务器、部署代理节点、配置 CC / AGY / Codex / OpenCode 网络环境、开启 Hysteria2、配置端口转发，或检查/修复已有服务器**时，请严格遵循以下流程：

1. **立即完整阅读并遵循技能手册**：[`skills/gaotou-ai-vps/SKILL.md`](./skills/gaotou-ai-vps/SKILL.md)。
2. **安全红线（不可违反）**：
   - 只操作用户本次明确提供的那台服务器，严禁读取或改动 `~/.ssh/config` 中其他无关主机条目；
   - **绝不在聊天对话中回显、打印或要求用户明文发送密码、私钥、订阅地址、面板密码或 API Key**；密码统一通过 `connect.sh --password-dialog` 系统弹窗或权限 `0600` 的临时文件输入；
   - 严格使用 `skills/gaotou-ai-vps/scripts/` 下的幂等脚本完成部署与 `verify --full` 全量验收，不要自行拼凑临时命令绕过安全检查或改用自签名证书。
3. **故障与设计依据**：遇到阶段报错时，先查阅 [`skills/gaotou-ai-vps/references/troubleshooting.md`](./skills/gaotou-ai-vps/references/troubleshooting.md)；修改配置前查阅 [`skills/gaotou-ai-vps/references/design.md`](./skills/gaotou-ai-vps/references/design.md)。
