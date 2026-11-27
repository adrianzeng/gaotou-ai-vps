#!/usr/bin/env python3
"""Offline self-check for gaotou-vps.py templates, CLI parser, and generators."""
import importlib.util, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
MOD_PATH = ROOT / "skills/gaotou-ai-vps/scripts/server/gaotou-vps.py"

spec = importlib.util.spec_from_file_location("gaotou_vps", MOD_PATH)
gv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gv)


def main():
    # 1. CLI parser checks
    ap = gv.build_parser()
    a1 = ap.parse_args(["init", "--ip", "203.0.113.10", "--alias", "ai", "--timezone", "America/Los_Angeles", "--with-hy2", "--with-ai"])
    assert a1.with_hy2 and a1.with_ai and a1.alias == "ai"

    a2 = ap.parse_args(["forward", "--add", "--listen-port", "10443", "--target-ip", "203.0.113.20", "--target-port", "443"])
    assert a2.add and a2.listen_port == 10443 and a2.target_port == 443

    # 2. Clash template checks (CC / AGY / Codex / OpenCode / anti-leak)
    fake_creds = {
        "reality_name": "ai-Reality",
        "tls_name": "ai-TLS",
        "hy2_name": "ai-Hy2",
        "hy2_password": "secretHy2Password123",
        "panel_path": "/randpanel/",
        "panel_username": "u_test",
        "panel_password": "p_test",
        "clash_path": "/cpath/",
        "sub_path": "/spath/",
        "sub_id_clash": "cid123",
        "sub_id_mobile": "mid123",
        "cliproxy_management_key": "mkey123",
        "cliproxy_api_key": "sk-test123",
    }
    clash = gv.render_clash("203.0.113.10", fake_creds)
    for required in (
        "antigravity.google",
        "antigravity-pa.googleapis.com",
        "cloudcode-pa.googleapis.com",
        "claude.ai",
        "anthropic.com",
        "openai.com",
        "opencode.ai",
        "openrouter.ai",
        "cursor.com",
        "windsurf.com",
        "IP-ASN,132203,DIRECT,no-resolve",
        "https://203.0.113.10:2096/rules/",
        "ai-Reality",
        "ai-TLS",
    ):
        assert required in clash, f"missing {required} in rendered clash config"
    assert "./ruleset/gt-openai.yaml" in clash and "./ruleset/gt-gemini.yaml" in clash

    # 3. Hysteria2 trusted-cert config & URI checks
    hy2_cfg = gv.render_hy2_config(8443, "pw123")
    assert "/etc/hysteria/server.crt" in hy2_cfg and ":8443" in hy2_cfg
    hy2_uri = gv.render_hy2_uri("203.0.113.10", 8443, "pw123", "ai-Hy2")
    assert "insecure=0" in hy2_uri and "sni=203.0.113.10" in hy2_uri

    # 4. Isolated nftables relay config check (must NOT flush global ruleset)
    nft = gv.render_forward_nft([{"listen_port": 10443, "target_ip": "203.0.113.20", "target_port": 443}])
    assert "table ip gaotou_forward" in nft
    assert "dnat to 203.0.113.20:443" in nft
    assert "flush ruleset" not in nft

    # 5. Desktop export Markdown check
    fake_deploy = {"ip": "203.0.113.10", "alias": "ai", "timezone": "America/Los_Angeles", "features": {"hy2": True, "ai": True}}
    md_zh = gv.render_export_markdown(fake_deploy, fake_creds, "zh")
    md_en = gv.render_export_markdown(fake_deploy, fake_creds, "en")
    assert "https://vps.gaotou.cc.cd" in md_zh and "3 台" in md_zh and "hysteria2://" in md_zh and "CLIProxyAPI" in md_zh
    assert "https://vps.gaotou.cc.cd" in md_en and "at most 3" in md_en and "Shadowrocket" in md_en

    print("ALL ENGINE SELF-CHECKS PASSED")


if __name__ == "__main__":
    sys.exit(main())
