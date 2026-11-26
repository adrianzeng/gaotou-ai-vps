#!/usr/bin/env bash
# 把服务器端工具上传到 VPS 并执行指定阶段（gaotou-ai-vps）。
#
#   remote.sh <ssh名称> upload
#   remote.sh <ssh名称> init --ip 1.2.3.4 --alias ai --timezone America/Los_Angeles [--with-hy2] [--with-ai]
#   remote.sh <ssh名称> base | cert | xui | sub | hy2 | cliproxy | maint | verify [--full]
#   remote.sh <ssh名称> forward --add --listen-port 10080 --target-ip 5.6.7.8 --target-port 443 | --list | --clear
#   remote.sh <ssh名称> kiwivm --veid 数字 --key-file 文件 | --remove
#   remote.sh <ssh名称> save [--lang zh]
set -euo pipefail

ALIAS="${1:?用法：remote.sh <ssh名称> <阶段> [参数]}"; shift
CMD="${1:?缺少阶段名}"; shift
HERE="$(cd "$(dirname "$0")/.." && pwd)"
REMOTE=/root/gaotou-vps-deploy
SUDO=""
[ "$(ssh -o BatchMode=yes "$ALIAS" 'id -u')" = 0 ] || SUDO="sudo"

case "$CMD" in
  upload)
    tar -C "$HERE" -czf - server | ssh -o BatchMode=yes "$ALIAS" "$SUDO rm -rf $REMOTE && $SUDO mkdir -p $REMOTE && $SUDO tar -xzf - -C $REMOTE"
    echo "[remote] 已上传部署引擎到 $ALIAS:$REMOTE"
    ;;
  save)
    LANG_CODE="zh"
    [ "${1:-}" = "--lang" ] && LANG_CODE="${2:?--lang 需要语言代码}"
    umask 077
    dir="$HOME/Desktop"
    if command -v powershell.exe >/dev/null 2>&1; then
      win=$(powershell.exe -NoProfile -Command "[Environment]::GetFolderPath('Desktop')" 2>/dev/null | tr -d '\r')
      if [ -n "$win" ]; then
        if command -v cygpath >/dev/null 2>&1; then d=$(cygpath -u "$win"); elif command -v wslpath >/dev/null 2>&1; then d=$(wslpath -u "$win"); else d=""; fi
        [ -n "$d" ] && [ -d "$d" ] && dir="$d"
      fi
    fi
    [ -d "$dir" ] || dir="$HOME"
    if [ "$LANG_CODE" = zh ]; then
      out="$dir/我的服务器-${ALIAS}-订阅和账号.md"
    else
      out="$dir/my-server-${ALIAS}-subscriptions-and-accounts-${LANG_CODE}.md"
    fi
    tmp=$(mktemp "$dir/.gt-vps-$ALIAS.XXXXXX")
    if ! ssh -o BatchMode=yes "$ALIAS" "$SUDO python3 $REMOTE/server/gaotou-vps.py export --lang $(printf '%q' "$LANG_CODE")" > "$tmp" || [ ! -s "$tmp" ]; then
      rm -f "$tmp"; echo "[remote] 导出失败" >&2; exit 2
    fi
    chmod 600 "$tmp"; mv "$tmp" "$out"
    echo "[remote] 登录信息已保存：${out}（仅本机当前账户可读）"
    ;;
  kiwivm)
    if [ "${1:-}" = "--remove" ]; then
      ssh -o BatchMode=yes "$ALIAS" "$SUDO python3 $REMOTE/server/gaotou-vps.py kiwivm --remove"
      exit
    fi
    [ "${1:-}" = "--veid" ] && [ "${3:-}" = "--key-file" ] && [ -f "${4:-}" ] \
      || { echo "用法：remote.sh <ssh名称> kiwivm --veid 数字 --key-file 文件 | --remove" >&2; exit 2; }
    veid="$2" keyfile="$4"
    trap 'rm -f "$keyfile"' EXIT
    key=$(tr -d '[:space:]' < "$keyfile")
    printf '{"veid": "%s", "api_key": "%s"}' "$veid" "$key" \
      | ssh -o BatchMode=yes "$ALIAS" "$SUDO python3 $REMOTE/server/gaotou-vps.py kiwivm"
    ;;
  *)
    args=""; for x in "$@"; do args="$args $(printf '%q' "$x")"; done
    ssh -o BatchMode=yes -o ServerAliveInterval=30 "$ALIAS" "$SUDO python3 $REMOTE/server/gaotou-vps.py $CMD$args"
    ;;
esac
