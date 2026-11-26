#!/usr/bin/env bash
# 建立本机 `ssh <名称>` 免密登录（gaotou-ai-vps）。
#
#   connect.sh --alias ai --host 1.2.3.4 [--port 22] [--user root] --password-dialog
#   connect.sh --alias ai --host 1.2.3.4 [--port 22] [--user root] --key ~/Downloads/key.zip
#   connect.sh --alias ai --host 1.2.3.4 --password-file /私密目录/pw      # 用完立即自动销毁
#   connect.sh --alias ai --host 1.2.3.4 --password-prompt                 # 终端交互输入密码
#
# 密钥独立存放在 ~/.ssh/gaotou-ai-vps/<名称>/，并在 ~/.ssh/config 最前面写入 Host 段。
# 脚本全程不会向标准输出或日志打印任何密码与私钥内容。
set -euo pipefail

ALIAS="" HOST="" PORT=22 USER_NAME=root KEY="" PWFILE="" PWPROMPT=0 PWDIALOG=0
while [ $# -gt 0 ]; do
  case "$1" in
    --alias) ALIAS="$2"; shift 2 ;;
    --host) HOST="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --user) USER_NAME="$2"; shift 2 ;;
    --key) KEY="$2"; shift 2 ;;
    --password-file) PWFILE="$2"; shift 2 ;;
    --password-prompt) PWPROMPT=1; shift ;;
    --password-dialog) PWDIALOG=1; shift ;;
    *) echo "未知参数：$1" >&2; exit 2 ;;
  esac
done

fail() { echo "[connect] 停止：$*" >&2; exit 2; }
say() { echo "[connect] $*"; }

[[ "$ALIAS" =~ ^[A-Za-z][A-Za-z0-9.-]{0,30}$ ]] || fail "--alias 只能用字母、数字、点和连字符，并以字母开头"
[[ "$HOST" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || fail "--host 必须是服务器的 IPv4 地址"
[[ "$PORT" =~ ^[0-9]+$ ]] || fail "--port 必须是数字"
modes=0; [ -n "$KEY" ] && modes=$((modes+1)); [ -n "$PWFILE" ] && modes=$((modes+1)); [ "$PWPROMPT" = 1 ] && modes=$((modes+1)); [ "$PWDIALOG" = 1 ] && modes=$((modes+1))
[ "$modes" = 1 ] || fail "--key、--password-file、--password-prompt、--password-dialog 必须且只能选一个"

CONFIG="$HOME/.ssh/config"
KEY_ROOT="$HOME/.ssh/gaotou-ai-vps"
DIR="$KEY_ROOT/$ALIAS"
umask 077
mkdir -p "$HOME/.ssh" "$DIR"
chmod 700 "$HOME/.ssh" "$KEY_ROOT" "$DIR"
touch "$CONFIG"; chmod 600 "$CONFIG"

existing=$(ssh -G "$ALIAS" 2>/dev/null | awk '$1=="hostname"{print $2}')
if grep -Eq "^[[:space:]]*Host[[:space:]]+(.*[[:space:]])?${ALIAS//./\\.}([[:space:]]|$)" "$CONFIG"; then
  [ "$existing" = "$HOST" ] || fail "ssh 名称 \"$ALIAS\" 已指向另一台服务器（${existing}），请换一个名称"
  ALREADY=1
else
  ALREADY=0
fi

SSH_BASE=(-o StrictHostKeyChecking=accept-new -o ConnectTimeout=15 -p "$PORT")
TMP=$(mktemp -d)
cleanup() { rm -rf "$TMP"; [ -n "$PWFILE" ] && rm -f "$PWFILE"; return 0; }
trap cleanup EXIT

ask_password_dialog() {
  local msg="请输入服务器 $1 的 root 密码（云服务商开通邮件或后台显示的密码）。"
  if [ "$(uname -s)" = Darwin ]; then
    local out
    out=$(osascript -e 'on run argv' \
      -e 'text returned of (display dialog (item 1 of argv) default answer "" with hidden answer with title "糕头 AI VPS" buttons {"取消", "确定"} default button "确定" cancel button "取消" giving up after (item 2 of argv as integer))' \
      -e 'end run' "$msg" "${GT_PW_TIMEOUT:-600}" 2>/dev/null) || return 1
    [ -n "$out" ] || return 1
    printf '%s' "$out"
  elif command -v powershell.exe >/dev/null 2>&1; then
    WSLENV="${WSLENV:+$WSLENV:}GT_MSG" GT_MSG="$msg" powershell.exe -NoProfile -STA -Command '
      Add-Type -AssemblyName System.Windows.Forms
      [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
      $f = New-Object Windows.Forms.Form -Property @{ Text = "糕头 AI VPS"; Width = 420; Height = 170; StartPosition = "CenterScreen"; TopMost = $true; FormBorderStyle = "FixedDialog"; MaximizeBox = $false; MinimizeBox = $false }
      $l = New-Object Windows.Forms.Label -Property @{ Text = $env:GT_MSG; Left = 12; Top = 12; Width = 380; Height = 34 }
      $t = New-Object Windows.Forms.TextBox -Property @{ Left = 12; Top = 50; Width = 380; UseSystemPasswordChar = $true }
      $ok = New-Object Windows.Forms.Button -Property @{ Text = "确定"; Left = 236; Top = 84; Width = 75; DialogResult = "OK" }
      $no = New-Object Windows.Forms.Button -Property @{ Text = "取消"; Left = 317; Top = 84; Width = 75; DialogResult = "Cancel" }
      $f.Controls.AddRange(@($l, $t, $ok, $no)); $f.AcceptButton = $ok; $f.CancelButton = $no
      if ($f.ShowDialog() -ne "OK" -or $t.Text -eq "") { exit 1 }
      [Console]::Out.Write($t.Text)' 2>/dev/null
  elif command -v zenity >/dev/null 2>&1; then
    local out; out=$(zenity --password --title="糕头 AI VPS" 2>/dev/null) || return 1
    [ -n "$out" ] || return 1
    printf '%s' "$out"
  else
    return 1
  fi
}

is_private_key() { head -c 64 "$1" 2>/dev/null | grep -q -- '-----BEGIN .*PRIVATE KEY-----'; }

if [ -n "$KEY" ]; then
  KEY="${KEY/#\~/$HOME}"
  [ -f "$KEY" ] || fail "找不到密钥文件：${KEY}（macOS 若拦截下载目录，请先把文件拖到桌面）"
  src="$KEY"
  if [[ "$KEY" == *.zip ]]; then
    if command -v unzip >/dev/null 2>&1; then
      unzip -q -o "$KEY" -d "$TMP/zip" || fail "解压失败：$KEY"
    elif command -v powershell.exe >/dev/null 2>&1 && command -v cygpath >/dev/null 2>&1; then
      mkdir -p "$TMP/zip"
      powershell.exe -NoProfile -Command "Expand-Archive -Force -LiteralPath '$(cygpath -w "$KEY")' -DestinationPath '$(cygpath -w "$TMP/zip")'" >/dev/null || fail "解压失败：$KEY"
    else
      fail "本机没有 unzip，请先解压压缩包后再提供私钥文件路径"
    fi
    found=()
    while IFS= read -r -d '' f; do is_private_key "$f" && found+=("$f"); done < <(find "$TMP/zip" -type f ! -name '*.pub' -print0)
    [ "${#found[@]}" = 1 ] || fail "压缩包里应当正好有一把私钥，实际找到 ${#found[@]} 把"
    src="${found[0]}"
  fi
  [[ "$src" == *.ppk ]] && fail "这是 PuTTY 格式（.ppk），请在服务商后台下载 OpenSSH 格式私钥"
  is_private_key "$src" || fail "不是有效的 OpenSSH 私钥文件：$src"
  IDFILE="$DIR/id_provider"
  install -m 600 "$src" "$IDFILE"
  ssh-keygen -y -P '' -f "$IDFILE" > "$IDFILE.pub" 2>/dev/null || fail "该私钥带口令保护，请改用服务器初始密码方式"
  chmod 644 "$IDFILE.pub"
else
  IDFILE="$DIR/id_ed25519"
  [ -f "$IDFILE" ] || ssh-keygen -q -t ed25519 -N '' -C "gaotou-ai-vps-$ALIAS" -f "$IDFILE"
  if [ "$PWPROMPT" = 1 ]; then
    [ -t 0 ] || fail "--password-prompt 需要在终端里由你本人输入密码"
    PWFILE="$TMP/pw"
    printf '服务器 root 密码（输入时不显示）：' >&2; IFS= read -rs pw; echo >&2
    printf '%s' "$pw" > "$PWFILE"; unset pw
  fi
  if [ "$PWDIALOG" = 1 ]; then
    PWFILE="$TMP/pw"
    ask_password_dialog "$HOST" > "$PWFILE" || fail "密码框被取消或当前环境无法弹窗（可改用 --password-prompt 在终端输入）"
  fi
  [ -s "$PWFILE" ] || fail "密码为空"
  chmod 600 "$PWFILE"
  ver=$(ssh -V 2>&1 | sed -nE 's/^OpenSSH_([0-9]+)\.([0-9]+).*/\1\2/p')
  [ -n "$ver" ] && [ "$ver" -ge 84 ] || fail "本机 OpenSSH 版本过旧（需 8.4+），请使用 Git for Windows 自带的 ssh"
  printf '#!/bin/sh\ncat "$GT_PW_FILE"\n' > "$TMP/askpass"; chmod 700 "$TMP/askpass"
  say "使用初始密码建立连接并写入本机免密公钥"
  GT_PW_FILE="$PWFILE" SSH_ASKPASS="$TMP/askpass" SSH_ASKPASS_REQUIRE=force DISPLAY="${DISPLAY:-none}" \
    ssh "${SSH_BASE[@]}" -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive \
        -o NumberOfPasswordPrompts=1 "$USER_NAME@$HOST" \
        'umask 077; mkdir -p ~/.ssh; IFS= read -r K; touch ~/.ssh/authorized_keys; grep -qxF "$K" ~/.ssh/authorized_keys || printf "%s\n" "$K" >> ~/.ssh/authorized_keys
         if [ "$(id -u)" = 0 ] && /usr/sbin/sshd -T 2>/dev/null | grep -qi "^pubkeyauthentication no"; then
           cp -a /etc/ssh/sshd_config /etc/ssh/sshd_config.bak-gt-pubkey
           sed -i -E "s/^[[:space:]]*PubkeyAuthentication[[:space:]]+no[[:space:]]*$/PubkeyAuthentication yes/I" /etc/ssh/sshd_config /etc/ssh/sshd_config.d/*.conf 2>/dev/null
           /usr/sbin/sshd -t && { systemctl reload ssh 2>/dev/null || systemctl reload sshd 2>/dev/null || systemctl restart ssh; }
           echo "GT_PUBKEY_ENABLED" >&2
         fi' \
        < "$IDFILE.pub" 2>"$TMP/err" \
    || fail "密码登录失败：$(tail -n 2 "$TMP/err" | tr '\n' ' ')（请核对密码、端口，或确认服务器是否要求首次登录改密）"
  if grep -q GT_PUBKEY_ENABLED "$TMP/err"; then
    say "检测到云镜像默认关闭了公钥登录，已自动开启（原文件已备份）"
  fi
fi

say "验证 SSH 密钥免密登录"
ssh "${SSH_BASE[@]}" -i "$IDFILE" -o IdentitiesOnly=yes -o BatchMode=yes "$USER_NAME@$HOST" 'id -u' > "$TMP/uid" 2>"$TMP/err" \
  || fail "密钥登录验证失败：$(tail -n 2 "$TMP/err" | tr '\n' ' ')"

if [ "$ALREADY" = 0 ]; then
  cp "$CONFIG" "$CONFIG.bak-gt-$(date +%Y%m%d%H%M%S)"
  rel="~${IDFILE#"$HOME"}"
  {
    printf '# gaotou-ai-vps: %s\nHost %s\n  HostName %s\n  Port %s\n  User %s\n  IdentityFile %s\n  IdentitiesOnly yes\n  ServerAliveInterval 30\n  ServerAliveCountMax 3\n\n' \
      "$ALIAS" "$ALIAS" "$HOST" "$PORT" "$USER_NAME" "$rel"
    cat "$CONFIG"
  } > "$TMP/config"
  chmod 600 "$TMP/config"
  mv "$TMP/config" "$CONFIG"
fi

[ "$(ssh -o BatchMode=yes "$ALIAS" 'echo ok')" = "ok" ] || fail "ssh $ALIAS 免密复核未通过"
say "完成：以后直接运行 ssh $ALIAS 即可免密登录服务器"
