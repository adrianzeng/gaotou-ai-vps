#!/usr/bin/env python3
"""糕头 AI VPS (gaotou-ai-vps) 服务器端自动化部署与验收引擎。

在一台全新的 Debian 12+ / Ubuntu 22.04+ VPS 上以 root 运行。所有阶段均幂等可重入：
失败后修复原因重跑同一阶段即可。全部机密仅保存在 /etc/gaotou-ai-vps/credentials.json（0600），
除重定向保存的 `export` 外，任何阶段均不会在终端打印密码、Key 或订阅路径。

    python3 gaotou-vps.py init --ip 1.2.3.4 --alias ai --timezone America/Los_Angeles [--with-hy2] [--with-ai]
    python3 gaotou-vps.py all
    python3 gaotou-vps.py hy2          # 按需开启 Hysteria2 高速抗丢包节点（复用正规 IP 证书）
    python3 gaotou-vps.py cliproxy     # 按需开启 CLIProxyAPI 接口中台
    python3 gaotou-vps.py forward --add --listen-port 10080 --target-ip 5.6.7.8 --target-port 443
    python3 gaotou-vps.py verify --full
    python3 gaotou-vps.py export --lang zh
"""
import argparse, base64, datetime, hashlib, http.client, ipaddress, json, os, pathlib, re, secrets
import shutil, signal, socket, sqlite3, ssl, string, subprocess, sys, tarfile, tempfile, time, urllib.error
import urllib.parse, urllib.request, uuid, zipfile

HERE = pathlib.Path(__file__).resolve().parent
FILES = HERE / 'files'
ETC = pathlib.Path('/etc/gaotou-ai-vps')
DEPLOY = ETC / 'deploy.json'
CREDS = ETC / 'credentials.json'
FORWARDS = ETC / 'forwards.json'
FORWARD_NFT = ETC / 'forward.nft'
OPT = pathlib.Path('/opt/gaotou-ai-vps')
RULES = pathlib.Path('/var/lib/gaotou-ai-vps/rules')
BACKUPS = pathlib.Path('/var/backups/gaotou-ai-vps')
XUI = pathlib.Path('/usr/local/x-ui')
XUI_DB = pathlib.Path('/etc/x-ui/x-ui.db')
CERTBOT = OPT / 'certbot'
HY2_BIN = pathlib.Path('/usr/local/bin/hysteria')
HY2_DIR = pathlib.Path('/etc/hysteria')
CPA_BIN = pathlib.Path('/opt/cli-proxy-api/cli-proxy-api')
CPA_CONF = pathlib.Path('/etc/cliproxyapi/config.yaml')
CPA_STATE = pathlib.Path('/var/lib/cliproxyapi')

# 经过 Shadowrocket 与 Mihomo / Clash Verge Rev 同时验证的生产兼容组合
XUI_VERSION = 'v3.8.5'
XUI_SHA256 = {'amd64': '6a85c110a04a727613c933c54ae602b8d37dab8876c6e20a6d46623010dd9d3c',
              'arm64': '2dd601a32426fb19b0eafdffaead374a9cdb66be4dfb39407f9f50fa4e7234e7'}
XRAY_VERSION = 'v26.7.28'
XRAY_ASSET = {'amd64': ('Xray-linux-64.zip', '8195d909f1109b8f3d99eefe401a3c451d7bf4af71f24d3815420f77e5dd2a40'),
              'arm64': ('Xray-linux-arm64-v8a.zip', 'f5698bb218ada3b4022db26fafc39601c5f53b46b19eb76c9616325985807501')}

PORT = {'panel': 53998, 'sub': 2096, 'cliproxy': 8318, 'reality': 443, 'tls': 2443, 'http': 80,
        'hy2': 8443, 'xui_sub': 2095, 'sub_proxy': 2097, 'cliproxy_local': 8317, 'reality_target': 8443}
UA = 'gaotou-ai-vps/1'
DEFAULT_QUOTA_GB = 1000


# ---------------------------------------------------------------- helpers
def say(msg):
    print('[gaotou-vps] ' + msg, flush=True)


def die(msg):
    print('[gaotou-vps] 停止：' + msg, file=sys.stderr, flush=True)
    sys.exit(2)


def run(cmd, check=True, quiet=False, timeout=600, env=None, input=None):
    """Run a command; never echo its arguments (they may carry secrets)."""
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, input=input)
    if check and p.returncode:
        tail = (p.stderr or p.stdout).strip().splitlines()[-5:]
        die(f'{pathlib.Path(cmd[0]).name} 退出码 {p.returncode}\n' + '\n'.join(tail))
    if not quiet and p.stdout.strip() and os.environ.get('GT_VERBOSE'):
        print(p.stdout.strip())
    return p


def write(path, text, mode=0o644, owner=None):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.' + path.name + '.')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(text)
    os.chmod(tmp, mode)
    if owner:
        shutil.chown(tmp, *owner)
    os.replace(tmp, path)


def load(path):
    return json.loads(pathlib.Path(path).read_text(encoding='utf-8'))


def rand(n, alphabet=string.ascii_letters + string.digits):
    return ''.join(secrets.choice(alphabet) for _ in range(n))


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def install_file(src, dest, mode=0o755):
    dest = pathlib.Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix='.' + dest.name + '.')
    with os.fdopen(fd, 'wb') as out, open(src, 'rb') as inp:
        shutil.copyfileobj(inp, out)
    os.chmod(tmp, mode)
    os.replace(tmp, dest)


def download(url, dest):
    run(['curl', '--fail', '--silent', '--show-error', '--location', '--retry', '3', '--connect-timeout', '10',
         '--max-time', '300', '--user-agent', UA, '--output', str(dest), url])


def github_latest(repo):
    req = urllib.request.Request(f'https://api.github.com/repos/{repo}/releases/latest',
                                 headers={'User-Agent': UA, 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=30) as r:
        rel = json.load(r)
    if rel.get('draft') or rel.get('prerelease') or not re.fullmatch(r'v\d+\.\d+\.\d+', rel.get('tag_name', '')):
        die(f'{repo} 最新版本信息异常')
    return rel


def asset_digest(rel, name):
    for a in rel.get('assets', []):
        if a['name'] == name and (a.get('digest') or '').startswith('sha256:'):
            return a['digest'][7:]
    return None


def arch():
    m = os.uname().machine
    return {'x86_64': 'amd64', 'aarch64': 'arm64'}.get(m) or die('不支持的 CPU 架构：' + m)


def systemctl(*args, check=True):
    return run(['systemctl', *args], check=check, quiet=True)


def active(unit_name):
    return subprocess.run(['systemctl', 'is-active', '--quiet', unit_name]).returncode == 0


def unit(name, text):
    write(f'/etc/systemd/system/{name}', text)


def deploy():
    if not DEPLOY.exists():
        die('还没有初始化，请先运行 init')
    return load(DEPLOY)


def creds():
    return load(CREDS)


def save_creds(c):
    write(CREDS, json.dumps(c, indent=2, ensure_ascii=False), 0o600)


def mark(phase, **info):
    d = deploy()
    d.setdefault('done', {})[phase] = dict(info, at=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'))
    write(DEPLOY, json.dumps(d, indent=2, ensure_ascii=False), 0o600)


def set_feature(key, enabled=True):
    d = deploy()
    d.setdefault('features', {})[key] = bool(enabled)
    write(DEPLOY, json.dumps(d, indent=2, ensure_ascii=False), 0o600)
    return d


def https_get(host, port, path, headers=None, timeout=10):
    ctx = ssl.create_default_context()
    conn = http.client.HTTPSConnection(host, port, timeout=timeout, context=ctx)
    conn.request('GET', path, headers=headers or {'User-Agent': UA})
    r = conn.getresponse()
    body = r.read()
    conn.close()
    return r.status, r.headers, body


def local_ipv4s():
    out = run(['ip', '-j', '-4', 'address', 'show'], quiet=True).stdout
    return {a['local'] for x in json.loads(out) for a in x.get('addr_info', [])}


def public_ipv4():
    for url in ('https://api.ipify.org', 'https://ifconfig.me/ip', 'https://ipv4.icanhazip.com'):
        try:
            p = subprocess.run(['curl', '-4', '-fsS', '--max-time', '8', url], capture_output=True, text=True)
            ip = p.stdout.strip()
            ipaddress.IPv4Address(ip)
            return ip
        except Exception:
            continue
    return None


# ---------------------------------------------------------------- init
def provision_day(tz):
    from zoneinfo import ZoneInfo
    ts = None
    seed = subprocess.run(['blkid', '-t', 'LABEL=cidata', '-o', 'value', '-s', 'UUID'], capture_output=True, text=True).stdout
    m = re.match(r'(\d{4})-(\d\d)-(\d\d)-(\d\d)-(\d\d)-(\d\d)', seed.strip())
    if m:
        ts = datetime.datetime(*map(int, m.groups()), tzinfo=datetime.timezone.utc).timestamp()
    else:
        key = pathlib.Path('/etc/ssh/ssh_host_ed25519_key')
        if key.exists():
            birth = subprocess.run(['stat', '-c', '%W', str(key)], capture_output=True, text=True).stdout.strip()
            ts = int(birth) if birth.isdigit() and int(birth) > 0 else key.stat().st_mtime
    day = datetime.datetime.fromtimestamp(ts or time.time(), ZoneInfo(tz)).day
    return min(day, 28)


def cmd_init(a):
    try:
        ipaddress.IPv4Address(a.ip)
    except ValueError:
        die('--ip 必须是服务器的公网 IPv4')
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9.-]{0,30}', a.alias):
        die('--alias 只能用字母、数字、点和连字符，并以字母开头')
    if not pathlib.Path('/usr/share/zoneinfo/' + a.timezone).exists():
        die('无效时区：' + a.timezone)
    osr = dict(l.split('=', 1) for l in pathlib.Path('/etc/os-release').read_text().splitlines() if '=' in l)
    os_id = osr.get('ID', '').strip('"')
    if os_id not in ('ubuntu', 'debian'):
        die(f'目前只支持 Ubuntu / Debian，当前是 {os_id}。请在服务商后台重装为 Ubuntu 24.04 LTS 或 Debian 12+')
    if sys.version_info < (3, 10):
        die('系统 Python 低于 3.10；请重装为 Ubuntu 22.04+ 或 Debian 12+')
    arch()
    if a.ip not in local_ipv4s() and public_ipv4() != a.ip:
        die(f'这台机器的公网 IP 不是 {a.ip}，可能连错了服务器')
    if DEPLOY.exists():
        old = load(DEPLOY)
        if old['ip'] != a.ip:
            die('这台服务器已按另一个 IP 初始化过')
    elif XUI_DB.exists():
        die('检测到已有的 3x-ui 数据库（非本工具创建）。为避免覆盖原有数据，已停止')
    mem = int(re.search(r'MemTotal:\s+(\d+)', pathlib.Path('/proc/meminfo').read_text()).group(1)) // 1024
    old = load(DEPLOY) if DEPLOY.exists() else {}
    old_feat = old.get('features', {})
    features = {
        'hy2': bool(a.with_hy2 or old_feat.get('hy2', False)),
        'ai': bool(a.with_ai or old_feat.get('ai', False)),
    }
    if features['ai'] and mem < 900:
        say(f'提示：内存只有 {mem} MB，开启 CLIProxyAPI 并发高时余量较小，建议 2 GB 以上')
    ssh_port = a.ssh_port or int(os.environ.get('SSH_CONNECTION', '0 0 0 22').split()[3])
    quota_gb = a.quota_gb if a.quota_gb is not None else (old.get('quota_gb') or DEFAULT_QUOTA_GB)
    reset_day = a.reset_day if a.reset_day is not None else (old.get('reset_day') or provision_day(a.timezone))
    if not 1 <= reset_day <= 28:
        die('--reset-day 必须在 1–28 之间')
    d = {'ip': a.ip, 'alias': a.alias, 'timezone': a.timezone, 'ssh_port': ssh_port,
         'quota_gb': quota_gb, 'reset_day': reset_day, 'traffic_count': old.get('traffic_count', 'both'),
         'features': features, 'os': f"{os_id} {osr.get('VERSION_ID', '').strip(chr(34))}",
         'arch': arch(), 'memory_mb': mem, 'done': old.get('done', {})}
    ETC.mkdir(mode=0o700, exist_ok=True)
    write(DEPLOY, json.dumps(d, indent=2, ensure_ascii=False), 0o600)
    if not CREDS.exists():
        name = a.alias
        save_creds({
            'panel_username': 'u' + rand(11).lower(), 'panel_password': rand(24),
            'panel_path': '/' + rand(18) + '/',
            'sub_path': '/' + rand(14) + '/', 'clash_path': '/' + rand(14) + '/', 'json_path': '/' + rand(14) + '/',
            'sub_id_clash': rand(16).lower(), 'sub_id_mobile': rand(16).lower(),
            'uuid_clash': str(uuid.uuid4()), 'uuid_mobile': str(uuid.uuid4()),
            'short_id': secrets.token_hex(8),
            'reality_name': f'{name}-Reality', 'tls_name': f'{name}-TLS', 'hy2_name': f'{name}-Hy2',
            'email_clash': f'{name}-openclash', 'email_mobile': f'{name}-shadowrocket',
            'hy2_password': rand(28),
            'cliproxy_management_key': rand(32), 'cliproxy_api_key': 'sk-' + rand(40),
        })
        say('已生成全新的独立服务器凭据（不会显示在终端）')
    else:
        c = creds()
        changed = False
        if 'hy2_password' not in c:
            c['hy2_password'] = rand(28); changed = True
        if 'hy2_name' not in c:
            c['hy2_name'] = f'{a.alias}-Hy2'; changed = True
        if changed:
            save_creds(c)
        say('沿用服务器已有凭据')
    enabled_list = [k for k, v in features.items() if v] or ['核心双节点精简模式']
    say(f"初始化完成：{d['os']} / {d['arch']} / {mem} MB / SSH 端口 {ssh_port} / 扩展：{','.join(enabled_list)}")


# ---------------------------------------------------------------- base
SSHD_DROPIN = """# gaotou-ai-vps: 仅允许密钥登录（01 前缀优先于 50-cloud-init.conf 生效）
PermitRootLogin prohibit-password
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
UseDNS no
"""

# 融合 BBR+fq 与高并发句柄/TCP 窗口调优（吸收自 tcp-window.sh）
SYSCTL = """fs.file-max=524288
net.core.default_qdisc=fq
net.ipv4.tcp_congestion_control=bbr
net.ipv4.tcp_mtu_probing=1
net.ipv4.tcp_slow_start_after_idle=0
net.core.rmem_max=33554432
net.core.wmem_max=33554432
net.ipv4.tcp_rmem=8192 262144 33554432
net.ipv4.tcp_wmem=4096 65536 33554432
net.ipv4.tcp_notsent_lowat=131072
"""

SYSTEMD_LIMITS = """[Manager]
DefaultLimitNOFILE=262144
DefaultLimitNPROC=131072
"""


def cmd_base(a):
    d = deploy()
    say('配置时区与 NTP 时间同步')
    run(['timedatectl', 'set-timezone', d['timezone']])
    run(['timedatectl', 'set-ntp', 'true'], check=False)

    say('安装基础系统依赖（apt）')
    env = dict(os.environ, DEBIAN_FRONTEND='noninteractive')
    run(['apt-get', 'update', '-q'], env=env, timeout=900)
    run(['apt-get', 'install', '-y', '-q', 'curl', 'ca-certificates', 'nginx', 'python3-venv', 'python3-yaml',
         'ufw', 'openssl', 'tar', 'iproute2', 'nftables'], env=env, timeout=1800)

    say('内核网络与句柄调优（BBR + fq + TCP 窗口优化）')
    run(['modprobe', 'tcp_bbr'], check=False)
    write('/etc/sysctl.d/99-gaotou-vps.conf', SYSCTL)
    run(['sysctl', '--system'], check=False, quiet=True)
    write('/etc/systemd/system.conf.d/99-gaotou-limits.conf', SYSTEMD_LIMITS)
    systemctl('daemon-reexec', check=False)

    for user, home in (('cliproxy', str(CPA_STATE)), ('gt-sub', '/var/lib/gaotou-vps-sub'), ('hysteria', '/var/lib/hysteria')):
        if subprocess.run(['id', user], capture_output=True).returncode:
            run(['useradd', '--system', '--home-dir', home, '--shell', '/usr/sbin/nologin', user])

    say('配置 UFW 防火墙')
    run(['ufw', 'allow', f"{d['ssh_port']}/tcp"])
    for p in ('http', 'reality', 'tls', 'sub', 'panel'):
        run(['ufw', 'allow', f'{PORT[p]}/tcp'])
    if d.get('features', {}).get('ai'):
        run(['ufw', 'allow', f"{PORT['cliproxy']}/tcp"])
    if d.get('features', {}).get('hy2'):
        run(['ufw', 'allow', f"{PORT['hy2']}/udp"])
    run(['ufw', 'default', 'deny', 'incoming'])
    run(['ufw', 'default', 'allow', 'outgoing'])
    run(['ufw', '--force', 'enable'])

    say('加固 SSH：关闭密码登录，仅保留密钥认证')
    keys = pathlib.Path('/root/.ssh/authorized_keys')
    if not keys.exists() or not keys.read_text().strip():
        die('root 没有可用的 authorized_keys，关闭密码登录会锁死服务器。请先完成 connect.sh 免密配置')
    main = pathlib.Path('/etc/ssh/sshd_config')
    text = main.read_text()
    if not re.search(r'^\s*Include\s+/etc/ssh/sshd_config\.d/\*\.conf', text, re.M):
        write(main, 'Include /etc/ssh/sshd_config.d/*.conf\n' + text, 0o644)
    write('/etc/ssh/sshd_config.d/01-gaotou-vps.conf', SSHD_DROPIN, 0o644)
    run(['sshd', '-t'])
    eff = run(['sshd', '-T'], quiet=True).stdout.lower()
    if 'passwordauthentication no' not in eff or 'kbdinteractiveauthentication no' not in eff:
        die('sshd 生效配置仍允许密码登录，请检查 /etc/ssh/sshd_config.d/')
    for svc in ('ssh', 'sshd'):
        if subprocess.run(['systemctl', 'reload', svc], capture_output=True).returncode == 0:
            break
    mark('base')
    say('base 完成')


# ---------------------------------------------------------------- cert + nginx
def cert_paths(ip):
    live = pathlib.Path('/etc/letsencrypt/live') / ip
    return live / 'fullchain.pem', live / 'privkey.pem'


def cert_ok(ip, seconds=86400):
    full, _ = cert_paths(ip)
    if not full.exists():
        return False
    ok_ip = subprocess.run(['openssl', 'x509', '-in', str(full), '-noout', '-checkip', ip], capture_output=True).returncode == 0
    ok_time = subprocess.run(['openssl', 'x509', '-in', str(full), '-noout', '-checkend', str(seconds)], capture_output=True).returncode == 0
    return ok_ip and ok_time


def nginx_reload():
    run(['nginx', '-t'])
    if active('nginx'):
        systemctl('reload', 'nginx')
    else:
        systemctl('enable', '--now', 'nginx')


def sync_hy2_cert(ip):
    """Copy the trusted Let's Encrypt IP certificate to /etc/hysteria with hysteria user ownership."""
    full, key = cert_paths(ip)
    if not full.exists() or not key.exists():
        return
    HY2_DIR.mkdir(mode=0o750, parents=True, exist_ok=True)
    shutil.chown(HY2_DIR, 'root', 'hysteria')
    shutil.copyfile(full, HY2_DIR / 'server.crt')
    shutil.copyfile(key, HY2_DIR / 'server.key')
    (HY2_DIR / 'server.crt').chmod(0o644)
    (HY2_DIR / 'server.key').chmod(0o640)
    shutil.chown(HY2_DIR / 'server.crt', 'root', 'hysteria')
    shutil.chown(HY2_DIR / 'server.key', 'root', 'hysteria')


def write_nginx_site(d):
    ip = d['ip']
    full, key = cert_paths(ip)
    write('/etc/nginx/conf.d/gaotou-vps-websocket.conf',
          'map $http_upgrade $gt_connection_upgrade { default upgrade; "" close; }\n')
    tls = f"""    ssl_certificate {full};
    ssl_certificate_key {key};
    ssl_protocols TLSv1.2 TLSv1.3;
    access_log off;"""
    blocks = [f"""# Reality 自回落站点：未通过认证的探测流量看到受信任 IP 证书页
server {{
    listen 127.0.0.1:{PORT['reality_target']} ssl;
    server_name {ip};
{tls}
    location / {{ return 404; }}
}}
# 订阅与本地规则集镜像入口
server {{
    listen {PORT['sub']} ssl;
    server_name {ip};
{tls}
    location ^~ /rules/ {{ alias {RULES}/; autoindex off; default_type text/yaml; limit_except GET {{ deny all; }} }}
    location / {{ proxy_pass http://127.0.0.1:{PORT['sub_proxy']}; proxy_set_header Host {ip}; proxy_set_header X-Forwarded-Proto https; proxy_read_timeout 30s; }}
}}"""]
    if d.get('features', {}).get('ai'):
        blocks.append(f"""# CLIProxyAPI：管理中心与 /v1 接口
server {{
    listen {PORT['cliproxy']} ssl;
    server_name {ip};
{tls}
    client_max_body_size 256m;
    location = / {{ return 302 /management.html; }}
    location / {{
        proxy_pass http://127.0.0.1:{PORT['cliproxy_local']};
        proxy_http_version 1.1;
        proxy_set_header Host $http_host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $gt_connection_upgrade;
        proxy_buffering off;
        proxy_request_buffering off;
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
    }}
}}""")
    write('/etc/nginx/sites-available/gaotou-vps', '\n'.join(blocks) + '\n')
    link = pathlib.Path('/etc/nginx/sites-enabled/gaotou-vps')
    if not link.exists():
        link.symlink_to('/etc/nginx/sites-available/gaotou-vps')


def cmd_cert(a):
    d = deploy()
    ip = d['ip']
    say('配置 Nginx 80 端口 ACME 验证入口')
    pathlib.Path('/var/www/acme').mkdir(parents=True, exist_ok=True)
    pathlib.Path('/etc/nginx/sites-enabled/default').unlink(missing_ok=True)
    write('/etc/nginx/sites-available/gaotou-vps-acme', f"""server {{
    listen 80 default_server;
    server_name {ip};
    access_log off;
    location ^~ /.well-known/acme-challenge/ {{ root /var/www/acme; }}
    location / {{ return 404; }}
}}
""")
    link = pathlib.Path('/etc/nginx/sites-enabled/gaotou-vps-acme')
    if not link.exists():
        link.symlink_to('/etc/nginx/sites-available/gaotou-vps-acme')
    nginx_reload()

    say('准备 Certbot 5.x 独立环境')
    if not (CERTBOT / 'bin/certbot').exists():
        run([sys.executable, '-m', 'venv', str(CERTBOT)])
        run([str(CERTBOT / 'bin/pip'), 'install', '-q', '--upgrade', 'pip'], timeout=900)
        run([str(CERTBOT / 'bin/pip'), 'install', '-q', 'certbot>=5.4,<6'], timeout=900)
    ver = run([str(CERTBOT / 'bin/certbot'), '--version'], quiet=True).stdout.strip()

    if not cert_ok(ip):
        say(f'申请受信任的 Let\'s Encrypt IP 证书（{ver}，shortlived）')
        p = run([str(CERTBOT / 'bin/certbot'), 'certonly', '--non-interactive', '--agree-tos',
                 '--register-unsafely-without-email', '--webroot', '-w', '/var/www/acme',
                 '--ip-address', ip, '--cert-name', ip, '--preferred-profile', 'shortlived',
                 '--key-type', 'ecdsa', '--preferred-challenges', 'http'], check=False)
        if p.returncode or not cert_ok(ip, 3600):
            tail = '\n'.join((p.stderr or p.stdout).strip().splitlines()[-8:])
            die('IP 证书申请失败（绝不降级使用自签名证书）。最常见原因：云服务商安全组未放行 TCP 80。\n' + tail)
    else:
        say('IP 证书已存在且有效')

    hook = pathlib.Path('/etc/letsencrypt/renewal-hooks/deploy/20-gaotou-vps')
    write(hook, f"""#!/bin/sh
set -eu
if [ -d /etc/hysteria ]; then
  cp /etc/letsencrypt/live/{ip}/fullchain.pem /etc/hysteria/server.crt
  cp /etc/letsencrypt/live/{ip}/privkey.pem /etc/hysteria/server.key
  chown root:hysteria /etc/hysteria/server.crt /etc/hysteria/server.key 2>/dev/null || true
  chmod 644 /etc/hysteria/server.crt
  chmod 640 /etc/hysteria/server.key
fi
nginx -t
systemctl reload nginx
systemctl try-restart x-ui.service
systemctl try-restart hysteria-server.service 2>/dev/null || true
""", 0o755)
    unit('gaotou-vps-cert-renew.service', f"""[Unit]
Description=Renew the trusted IP certificate (gaotou-ai-vps)
Wants=network-online.target
After=network-online.target nginx.service
[Service]
Type=oneshot
ExecStart={CERTBOT}/bin/certbot -q renew --no-random-sleep-on-renew
""")
    unit('gaotou-vps-cert-renew.timer', """[Unit]
Description=Check IP certificate renewal every six hours (gaotou-ai-vps)
[Timer]
OnCalendar=*-*-* 00,06,12,18:00:00 UTC
RandomizedDelaySec=600
Persistent=true
[Install]
WantedBy=timers.target
""")
    systemctl('daemon-reload')
    systemctl('enable', '--now', 'gaotou-vps-cert-renew.timer')

    write_nginx_site(d)
    RULES.mkdir(parents=True, exist_ok=True)
    nginx_reload()
    mark('cert', certbot=ver)
    say('cert 完成')


# ---------------------------------------------------------------- 3x-ui
class Panel:
    def __init__(self, ip, path, token):
        self.base = f'https://{ip}:{PORT["panel"]}{path}panel/api/'
        self.token = token
        self.ctx = ssl.create_default_context()

    def call(self, method, path, data=None):
        body = json.dumps(data).encode() if data is not None else None
        req = urllib.request.Request(self.base + path, data=body, method=method, headers={
            'Authorization': 'Bearer ' + self.token, 'Content-Type': 'application/json', 'User-Agent': UA})
        try:
            with urllib.request.urlopen(req, timeout=30, context=self.ctx) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            die(f'3x-ui API {path} 返回 HTTP {e.code}')

    def ok(self, method, path, data=None):
        res = self.call(method, path, data)
        if not res.get('success'):
            die(f"3x-ui API {path} 失败：{res.get('msg')}")
        return res.get('obj')


def install_xui():
    ar = arch()
    name = f'x-ui-linux-{ar}.tar.gz'
    with tempfile.TemporaryDirectory(prefix='gt-xui-') as td:
        td = pathlib.Path(td)
        say(f'下载 3x-ui {XUI_VERSION}（SHA-256 校验）')
        download(f'https://github.com/MHSanaei/3x-ui/releases/download/{XUI_VERSION}/{name}', td / name)
        if sha256(td / name) != XUI_SHA256[ar]:
            die('3x-ui 安装包校验失败')
        with tarfile.open(td / name) as t:
            for m in t.getmembers():
                if m.name.startswith('/') or '..' in pathlib.PurePosixPath(m.name).parts or not (m.isfile() or m.isdir()):
                    die('3x-ui 安装包结构异常')
            try:
                t.extractall(td, filter='data')
            except TypeError:
                t.extractall(td)
        if XUI.exists():
            shutil.rmtree(XUI)
        shutil.move(str(td / 'x-ui'), str(XUI))
    for p in [XUI / 'x-ui', *XUI.glob('bin/xray-linux-*'), XUI / 'x-ui.sh']:
        if p.exists():
            p.chmod(0o755)


def pin_xray():
    ar = arch()
    binary = XUI / 'bin' / f'xray-linux-{ar}'
    first = (run([str(binary), 'version'], check=False, quiet=True).stdout.splitlines() or [''])[0]
    if XRAY_VERSION.lstrip('v') in first:
        return
    asset, digest = XRAY_ASSET[ar]
    with tempfile.TemporaryDirectory(prefix='gt-xray-') as td:
        td = pathlib.Path(td)
        say(f'锁定 Xray 内核版本为 {XRAY_VERSION}（确保 Shadowrocket 与 Mihomo 均稳定可用）')
        download(f'https://github.com/XTLS/Xray-core/releases/download/{XRAY_VERSION}/{asset}', td / asset)
        if sha256(td / asset) != digest:
            die('Xray 安装包校验失败')
        with zipfile.ZipFile(td / asset) as z:
            (td / 'xray').write_bytes(z.read('xray'))
        install_file(td / 'xray', binary)
    write(ETC / 'xray-pin.json', json.dumps({'version': XRAY_VERSION, 'sha256': sha256(binary)}, indent=2))


def xui_unit():
    unit('x-ui.service', f"""[Unit]
Description=3x-ui panel and Xray (gaotou-ai-vps)
After=network-online.target nginx.service
Wants=network-online.target
[Service]
Type=simple
WorkingDirectory={XUI}
ExecStart={XUI}/x-ui
ExecReload=/bin/kill -USR1 $MAINPID
Restart=on-failure
RestartSec=5s
UMask=0077
LimitNOFILE=262144
[Install]
WantedBy=multi-user.target
""")
    systemctl('daemon-reload')


def render_clash(ip, c):
    t = (FILES / 'clash-template.yaml').read_text(encoding='utf-8')
    return t.replace('{{SERVER_IP}}', ip).replace('{{REALITY_NAME}}', c['reality_name']).replace('{{TLS_NAME}}', c['tls_name'])


def xui_settings(d, c):
    ip = d['ip']
    full, key = cert_paths(ip)
    sub_base = f'https://{ip}:{PORT["sub"]}'
    template = json.loads((FILES / 'xray-template.json').read_text(encoding='utf-8'))
    settings = {
        'webPort': str(PORT['panel']), 'webListen': '', 'webDomain': '', 'webBasePath': c['panel_path'],
        'webCertFile': str(full), 'webKeyFile': str(key), 'sessionMaxAge': '360',
        'trustedProxyCIDRs': '127.0.0.1/32,::1/128', 'timeLocation': d['timezone'], 'remarkTemplate': '{{INBOUND}}',
        'subEnable': 'true', 'subListen': '127.0.0.1', 'subPort': str(PORT['xui_sub']), 'subDomain': ip,
        'subCertFile': '', 'subKeyFile': '', 'subPath': c['sub_path'], 'subURI': sub_base + c['sub_path'],
        'subJsonEnable': 'true', 'subJsonAlwaysArray': 'true', 'subJsonPath': c['json_path'], 'subJsonURI': sub_base + c['json_path'],
        'subClashEnable': 'true', 'subClashPath': c['clash_path'], 'subClashURI': sub_base + c['clash_path'],
        'subClashEnableRouting': 'true', 'subClashAutoDetect': 'true', 'subClashUserAgentRegex': '(?i)(clash|mihomo)',
        'subClashRules': render_clash(ip, c), 'subProfileMode': 'none',
        'subUpdates': '12', 'subTitle': f"{d['alias']}", 'subEncrypt': 'true',
        'xrayTemplateConfig': json.dumps(template, separators=(',', ':')), 'restartXrayOnClientDisable': 'true',
    }
    db = sqlite3.connect(str(XUI_DB))
    try:
        for k, v in settings.items():
            if db.execute('select 1 from settings where key=?', (k,)).fetchone():
                db.execute('update settings set value=? where key=?', (v, k))
            else:
                db.execute('insert into settings(key,value) values(?,?)', (k, v))
        db.commit()
    finally:
        db.close()
    XUI_DB.chmod(0o600)


def reality_keys():
    out = run([str(XUI / 'bin' / f'xray-linux-{arch()}'), 'x25519'], quiet=True).stdout
    priv = re.search(r'Private\s*key:\s*(\S+)', out, re.I)
    pub = re.search(r'(?:Public\s*key|Password(?:\s*\(PublicKey\))?):\s*(\S+)', out, re.I)
    if not priv or not pub:
        die('无法解析 xray x25519 输出')
    return priv.group(1), pub.group(1)


def wait_panel(ip, path, seconds=60):
    for _ in range(seconds):
        try:
            status, _, _ = https_get(ip, PORT['panel'], path)
            if status in (200, 301, 302, 307, 308):
                return
        except Exception:
            pass
        time.sleep(1)
    die('3x-ui 面板未在 HTTPS 53998 上响应')


def xray_layout_problem(c):
    try:
        conf = json.loads((XUI / 'bin/config.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return '读不到 config.json'
    ib = {i.get('port'): i for i in conf.get('inbounds', [])}
    want = {PORT['reality']: {c['email_clash']: 'xtls-rprx-vision', c['email_mobile']: ''},
            PORT['tls']: {c['email_clash']: '', c['email_mobile']: ''}}
    for port, flows in want.items():
        if port not in ib:
            return f'缺少 {port} 入口'
        got = {x.get('email'): x.get('flow', '') for x in ib[port]['settings'].get('clients', [])}
        if got != flows:
            return f'{port} 入口的身份或 flow 不匹配'
    rs = ib[PORT['reality']]['streamSettings']['realitySettings']
    if '' not in rs.get('serverNames', []):
        return 'Reality 未接受空 SNI'
    if rs.get('minClientVer') != '1.0.0':
        return 'Reality 未放开客户端最低版本'
    if not any(o.get('tag') == 'direct-ipv4' for o in conf.get('outbounds', [])):
        return '缺少 IPv4 出站'
    return None


def cmd_xui(a):
    d, c = deploy(), creds()
    ip = d['ip']
    if not cert_ok(ip, 3600):
        die('证书不可用，请先完成 cert 阶段')
    if not (XUI / 'x-ui').exists():
        install_xui()
    pin_xray()
    xui_unit()
    if active('x-ui'):
        systemctl('stop', 'x-ui')
    full, key = cert_paths(ip)
    run([str(XUI / 'x-ui'), 'setting', '-username', c['panel_username'], '-password', c['panel_password'],
         '-port', str(PORT['panel']), '-webBasePath', c['panel_path'], '-webCert', str(full), '-webCertKey', str(key)],
        quiet=True, timeout=60)
    xui_settings(d, c)
    systemctl('enable', '--now', 'x-ui')
    wait_panel(ip, c['panel_path'])

    out = run([str(XUI / 'x-ui'), 'setting', '-getApiToken', '-tokenName', 'gaotou-vps-deploy'],
              quiet=True, timeout=60).stdout
    m = re.search(r'apiToken:\s*(\S+)', out)
    if not m:
        die('无法获取 3x-ui API Token')
    api = Panel(ip, c['panel_path'], m.group(1))

    if 'reality_private' not in c:
        c['reality_private'], c['reality_public'] = reality_keys()
        save_creds(c)

    inbounds = api.ok('GET', 'inbounds/list') or []
    by_port = {int(i['port']): i for i in inbounds}
    sniff = {'enabled': True, 'destOverride': ['http', 'tls', 'quic'], 'routeOnly': True}
    if PORT['reality'] not in by_port:
        say('创建 Reality 主力节点 443（自回落至本机真实 IP 证书站点）')
        by_port[PORT['reality']] = api.ok('POST', 'inbounds/add', {
            'enable': True, 'remark': c['reality_name'], 'listen': '', 'port': PORT['reality'], 'protocol': 'vless',
            'expiryTime': 0, 'total': 0, 'trafficReset': 'never', 'shareAddrStrategy': 'custom', 'shareAddr': ip,
            'settings': {'clients': [], 'decryption': 'none', 'encryption': 'none', 'fallbacks': []},
            'streamSettings': {'network': 'tcp', 'security': 'reality', 'tcpSettings': {'header': {'type': 'none'}},
                               'realitySettings': {'show': False, 'xver': 0, 'target': f"127.0.0.1:{PORT['reality_target']}",
                                                   'serverNames': [ip, ''], 'privateKey': c['reality_private'],
                                                   'shortIds': [c['short_id']],
                                                   'settings': {'publicKey': c['reality_public'], 'fingerprint': 'chrome',
                                                                'serverName': ip, 'spiderX': '/'},
                                                   'minClientVer': '1.0.0'}},
            'sniffing': sniff})
    if PORT['tls'] not in by_port:
        say('创建 VLESS + TLS 备用节点 2443（共用受信任 IP 证书）')
        by_port[PORT['tls']] = api.ok('POST', 'inbounds/add', {
            'enable': True, 'remark': c['tls_name'], 'listen': '', 'port': PORT['tls'], 'protocol': 'vless',
            'expiryTime': 0, 'total': 0, 'trafficReset': 'never', 'shareAddrStrategy': 'custom', 'shareAddr': ip,
            'disableFlow': True,
            'settings': {'clients': [], 'decryption': 'none', 'encryption': 'none', 'fallbacks': []},
            'streamSettings': {'network': 'tcp', 'security': 'tls', 'tcpSettings': {'header': {'type': 'none'}},
                               'tlsSettings': {'serverName': ip, 'minVersion': '1.2', 'alpn': ['h2', 'http/1.1'],
                                               'certificates': [{'certificateFile': str(full), 'keyFile': str(key)}],
                                               'settings': {'fingerprint': 'chrome'}}},
            'sniffing': sniff})
    ids = [int(by_port[PORT['reality']]['id']), int(by_port[PORT['tls']]['id'])]
    for email, cid, sub, flow, note in ((c['email_clash'], c['uuid_clash'], c['sub_id_clash'], 'xtls-rprx-vision', 'OpenClash / Mihomo / Clash Verge Rev'),
                                         (c['email_mobile'], c['uuid_mobile'], c['sub_id_mobile'], '', 'Shadowrocket')):
        found = api.call('GET', 'clients/get/' + urllib.parse.quote(email))
        if found.get('success'):
            missing = [i for i in ids if i not in ((found.get('obj') or {}).get('inboundIds') or [])]
            if missing:
                api.ok('POST', 'clients/' + urllib.parse.quote(email) + '/attach', {'inboundIds': missing})
                api.ok('POST', 'clients/update/' + urllib.parse.quote(email),
                       {'email': email, 'id': cid, 'subId': sub, 'flow': flow, 'totalGB': 0, 'expiryTime': 0,
                        'enable': True, 'limitIp': 0, 'comment': note})
            continue
        say(f'创建独立订阅身份：{note}')
        api.ok('POST', 'clients/add', {'client': {'email': email, 'id': cid, 'subId': sub, 'flow': flow, 'totalGB': 0,
                                                  'expiryTime': 0, 'enable': True, 'limitIp': 0, 'comment': note},
                                       'inboundIds': ids})
    api.ok('POST', 'server/restartXrayService')
    for _ in range(20):
        listening = run(['ss', '-Hlnt'], quiet=True).stdout
        if f":{PORT['reality']} " in listening and f":{PORT['tls']} " in listening:
            break
        time.sleep(1)
    else:
        die('Xray 没有监听 443 / 2443')
    problem = xray_layout_problem(c)
    if problem:
        die('生成的 Xray 配置不符合预期：' + problem)
    mark('xui', version=XUI_VERSION, xray=XRAY_VERSION)
    say('xui 完成')


# ---------------------------------------------------------------- subscription + rules
def served_clash(d, c):
    st, _, body = https_get(d['ip'], PORT['sub'], c['clash_path'] + c['sub_id_clash'], {'User-Agent': 'mihomo'})
    return body.decode('utf-8', 'replace') if st == 200 else ''


def rule_problems(clash_text):
    import yaml
    try:
        conf = yaml.safe_load(clash_text) or {}
    except yaml.YAMLError:
        return ['订阅不是合法 YAML']
    if not conf.get('rule-providers'):
        return ['订阅里没有 rule-providers']
    bad = []
    for name, p in conf.get('rule-providers', {}).items():
        f = RULES / p['url'].rsplit('/', 1)[1]
        if not f.exists():
            bad.append(name + ' 缺文件')
            continue
        if p.get('format') == 'mrs':
            continue
        kinds = set()
        for x in (yaml.safe_load(f.read_text(encoding='utf-8')) or {}).get('payload') or []:
            try:
                ipaddress.ip_network(str(x), strict=False)
                kinds.add('ipcidr')
            except ValueError:
                kinds.add('classical' if ',' in str(x) else 'domain')
        if not kinds or kinds - {p['behavior']}:
            bad.append(f"{name}（声明 {p['behavior']}，实际 {'/'.join(sorted(kinds)) or '空'}）")
    for key, url in (conf.get('geox-url') or {}).items():
        if not (RULES / str(url).rsplit('/', 1)[1]).exists():
            bad.append(f'geox-url {key} 缺文件')
    if 'IP-ASN,' in clash_text and not (conf.get('geox-url') or {}).get('asn'):
        bad.append('有 IP-ASN 规则但缺少 ASN 数据库地址')
    return bad


def sync_clash_rules(d, c):
    new = render_clash(d['ip'], c)
    db = sqlite3.connect(str(XUI_DB))
    try:
        row = db.execute("select value from settings where key='subClashRules'").fetchone()
        if row and row[0] == new:
            return
        db.execute("update settings set value=? where key='subClashRules'", (new,))
        db.commit()
    finally:
        db.close()
    say('订阅规则模板已更新并同步至 3x-ui')
    pid = run(['systemctl', 'show', '-p', 'MainPID', '--value', 'x-ui'], quiet=True).stdout.strip()
    os.kill(int(pid), signal.SIGHUP)
    time.sleep(3)
    for _ in range(30):
        time.sleep(1)
        if f"127.0.0.1:{PORT['xui_sub']} " in run(['ss', '-Hlnt'], quiet=True).stdout:
            return
    die('3x-ui 订阅服务没有重新监听')


def cmd_sub(a):
    d, c = deploy(), creds()
    ip = d['ip']
    say('同步本地规则镜像（CC / AGY / Codex / OpenCode 全量分流库）')
    OPT.mkdir(parents=True, exist_ok=True)
    shutil.copy2(FILES / 'rule-sources.json', ETC / 'rule-sources.json')
    RULES.mkdir(parents=True, exist_ok=True)
    for f in (FILES / 'rules').iterdir():
        shutil.copy2(f, RULES / f.name)
        (RULES / f.name).chmod(0o644)
    shutil.copy2(FILES / 'gaotou-vps-refresh-rules', '/usr/local/sbin/gaotou-vps-refresh-rules')
    os.chmod('/usr/local/sbin/gaotou-vps-refresh-rules', 0o755)
    p = run(['/usr/local/sbin/gaotou-vps-refresh-rules'], check=False, timeout=900)
    if p.returncode:
        die('规则下载不完整：' + p.stdout.strip().splitlines()[-1])
    if any(l.startswith('WARN') for l in p.stdout.splitlines()):
        say('部分规则本次未刷新，安全保留上一份镜像')

    sync_clash_rules(d, c)

    say('启动订阅防泄露中间层与网卡流量统计')
    iface = json.loads(run(['ip', '-j', 'route', 'show', 'default'], quiet=True).stdout)[0]['dev']
    cfg = {'interface': iface, 'total_bytes': int(d['quota_gb']) * 1024 ** 3 if d.get('quota_gb') else 0,
           'reset_day': d.get('reset_day'), 'upstream': f"http://127.0.0.1:{PORT['xui_sub']}", 'upstream_host': ip,
           'paths': [c['sub_path'], c['json_path'], c['clash_path']], 'profile_title': d['alias'],
           'count': d.get('traffic_count', 'both')}
    write(ETC / 'sub-proxy.json', json.dumps(cfg, indent=2), 0o640, owner=('root', 'gt-sub'))
    ETC.chmod(0o711)
    (OPT / 'sub-proxy').mkdir(parents=True, exist_ok=True)
    shutil.copy2(FILES / 'sub-proxy.py', OPT / 'sub-proxy/server.py')
    unit('gaotou-vps-sub.service', f"""[Unit]
Description=Subscription front with traffic usage display (gaotou-ai-vps)
After=network-online.target x-ui.service
Wants=network-online.target x-ui.service
[Service]
User=gt-sub
Group=gt-sub
ExecStart=/usr/bin/python3 {OPT}/sub-proxy/server.py
Restart=always
RestartSec=3
UMask=0077
StateDirectory=gaotou-vps-sub
StateDirectoryMode=0700
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
[Install]
WantedBy=multi-user.target
""")
    systemctl('daemon-reload')
    systemctl('enable', 'gaotou-vps-sub')
    systemctl('restart', 'gaotou-vps-sub')
    time.sleep(2)
    check_subscriptions(d, c, fatal=True)
    bad = rule_problems(served_clash(d, c))
    if bad:
        die('订阅规则与本机镜像不一致：' + '；'.join(bad))
    mark('sub')
    say('sub 完成')


def check_subscriptions(d, c, fatal=False):
    ip, results = d['ip'], {}
    try:
        st, _, body = https_get(ip, PORT['sub'], c['clash_path'] + c['sub_id_clash'], {'User-Agent': 'mihomo'})
        text = body.decode('utf-8', 'replace')
        results['clash'] = (st == 200 and c['reality_name'] in text and c['tls_name'] in text
                            and 'AI-人工智能' in text and 'antigravity.google' in text and 'claude.ai' in text)
    except Exception:
        results['clash'] = False
    try:
        st, _, body = https_get(ip, PORT['sub'], c['sub_path'] + c['sub_id_mobile'], {'User-Agent': 'Shadowrocket'})
        links = base64.b64decode(body + b'=' * (-len(body) % 4)).decode('utf-8', 'replace')
        results['shadowrocket'] = st == 200 and links.count('vless://') >= 2
    except Exception:
        results['shadowrocket'] = False
    if fatal and not all(results.values()):
        die('订阅检查未通过：' + json.dumps(results))
    return results


# ---------------------------------------------------------------- Hysteria2 (optional, trusted IP cert)
def render_hy2_config(port, password):
    return f"""listen: :{port}

tls:
  cert: /etc/hysteria/server.crt
  key: /etc/hysteria/server.key

auth:
  type: password
  password: {password}

masquerade:
  type: proxy
  proxy:
    url: https://www.bing.com
    rewriteHost: true

quic:
  initStreamReceiveWindow: 26843545
  maxStreamReceiveWindow: 26843545
  initConnReceiveWindow: 67108864
  maxConnReceiveWindow: 67108864
"""


def render_hy2_uri(ip, port, password, name):
    label = urllib.parse.quote(name, safe='-_.')
    return f'hysteria2://{urllib.parse.quote(password, safe="")}@{ip}:{port}/?sni={ip}&insecure=0#{label}'


def cmd_hy2(a):
    d = set_feature('hy2', True)
    c = creds()
    ip = d['ip']
    if not cert_ok(ip, 3600):
        die('证书不可用，请先完成 cert 阶段')
    if 'hy2_password' not in c:
        c['hy2_password'] = rand(28)
        c['hy2_name'] = f"{d['alias']}-Hy2"
        save_creds(c)
    if not HY2_BIN.exists():
        ar = arch()
        asset = f'hysteria-linux-{ar}'
        req = urllib.request.Request('https://api.github.com/repos/apernet/hysteria/releases/latest',
                                     headers={'User-Agent': UA, 'Accept': 'application/vnd.github+json'})
        with urllib.request.urlopen(req, timeout=30) as r:
            rel = json.load(r)
        tag = rel['tag_name']
        digest = asset_digest(rel, asset)
        with tempfile.TemporaryDirectory(prefix='gt-hy2-') as td:
            td = pathlib.Path(td)
            say(f'下载 Hysteria2 {tag}（SHA-256 校验）')
            base_url = f'https://github.com/apernet/hysteria/releases/download/{tag}'
            download(f'{base_url}/{asset}', td / asset)
            if not digest:
                download(f'{base_url}/hashes.txt', td / 'hashes.txt')
                for line in (td / 'hashes.txt').read_text().splitlines():
                    parts = line.split()
                    if len(parts) >= 2 and parts[-1].lstrip('*') == asset and len(parts[0]) == 64:
                        digest = parts[0]
                        break
            if not digest or sha256(td / asset).lower() != digest.lower():
                die('Hysteria2 二进制 SHA-256 校验失败')
            install_file(td / asset, HY2_BIN)

    sync_hy2_cert(ip)
    write(HY2_DIR / 'config.yaml', render_hy2_config(PORT['hy2'], c['hy2_password']), 0o640, owner=('root', 'hysteria'))
    run(['ufw', 'allow', f"{PORT['hy2']}/udp"])
    unit('hysteria-server.service', f"""[Unit]
Description=Hysteria2 QUIC Server (gaotou-ai-vps)
After=network-online.target
Wants=network-online.target
[Service]
Type=simple
User=hysteria
Group=hysteria
ExecStart={HY2_BIN} server --config /etc/hysteria/config.yaml
Restart=on-failure
RestartSec=3s
LimitNOFILE=262144
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
AmbientCapabilities=CAP_NET_BIND_SERVICE
[Install]
WantedBy=multi-user.target
""")
    systemctl('daemon-reload')
    systemctl('enable', 'hysteria-server')
    systemctl('restart', 'hysteria-server')
    for _ in range(15):
        if active('hysteria-server') and f":{PORT['hy2']} " in run(['ss', '-Hlnu'], quiet=True).stdout:
            break
        time.sleep(1)
    else:
        die(f"Hysteria2 未在 UDP {PORT['hy2']} 正常监听")
    mark('hy2')
    say(f"hy2 完成（UDP {PORT['hy2']}，已挂载正规 Let's Encrypt IP 证书；请确保云服务商安全组已放行 UDP {PORT['hy2']}）")


# ---------------------------------------------------------------- nftables forward (optional relay mode)
def render_forward_nft(rules):
    lines = ['table ip gaotou_forward {',
             '    chain prerouting {',
             '        type nat hook prerouting priority dstnat; policy accept;']
    for r in rules:
        lp, tip, tp = int(r['listen_port']), r['target_ip'], int(r['target_port'])
        lines.append(f'        tcp dport {lp} dnat to {tip}:{tp}')
        lines.append(f'        udp dport {lp} dnat to {tip}:{tp}')
    lines += ['    }',
              '    chain postrouting {',
              '        type nat hook postrouting priority srcnat; policy accept;',
              '        masquerade',
              '    }',
              '}', '']
    return '\n'.join(lines)


def apply_forwards(rules):
    write('/etc/sysctl.d/99-gaotou-forward.conf', 'net.ipv4.ip_forward=1\n')
    run(['sysctl', '-p', '/etc/sysctl.d/99-gaotou-forward.conf'], quiet=True)
    subprocess.run(['nft', 'delete', 'table', 'ip', 'gaotou_forward'], capture_output=True)
    if not rules:
        FORWARD_NFT.unlink(missing_ok=True)
        systemctl('disable', '--now', 'gaotou-vps-forward.service', check=False)
        return
    write(FORWARD_NFT, render_forward_nft(rules), 0o600)
    run(['nft', '-f', str(FORWARD_NFT)])
    unit('gaotou-vps-forward.service', f"""[Unit]
Description=Isolated nftables relay rules (gaotou-ai-vps)
After=network-online.target
Wants=network-online.target
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh -c '/usr/sbin/nft delete table ip gaotou_forward 2>/dev/null || true; /usr/sbin/nft -f {FORWARD_NFT}'
ExecStop=/bin/sh -c '/usr/sbin/nft delete table ip gaotou_forward 2>/dev/null || true'
[Install]
WantedBy=multi-user.target
""")
    systemctl('daemon-reload')
    systemctl('enable', 'gaotou-vps-forward.service')


def cmd_forward(a):
    ETC.mkdir(mode=0o700, exist_ok=True)
    rules = load(FORWARDS) if FORWARDS.exists() else []
    if a.list:
        if not rules:
            say('当前没有配置任何端口转发规则')
        for r in rules:
            say(f"转发规则：本机 {r['listen_port']} (TCP+UDP) -> {r['target_ip']}:{r['target_port']}")
        return 0
    if a.clear:
        write(FORWARDS, '[]\n', 0o600)
        apply_forwards([])
        say('已清空 gaotou_forward 转发规则（不影响其他防火墙配置）')
        return 0
    if a.remove:
        if not a.listen_port:
            die('--remove 需要指定 --listen-port')
        rules = [r for r in rules if int(r['listen_port']) != int(a.listen_port)]
        write(FORWARDS, json.dumps(rules, indent=2), 0o600)
        apply_forwards(rules)
        say(f'已移除端口 {a.listen_port} 的转发规则')
        return 0
    if a.add:
        if not (a.listen_port and a.target_ip and a.target_port):
            die('--add 需要同时提供 --listen-port、--target-ip 和 --target-port')
        if not (1 <= a.listen_port <= 65535 and 1 <= a.target_port <= 65535):
            die('端口号必须在 1–65535 之间')
        try:
            ipaddress.IPv4Address(a.target_ip)
        except ValueError:
            die('--target-ip 必须是合法 IPv4 地址')
        rules = [r for r in rules if int(r['listen_port']) != int(a.listen_port)]
        rules.append({'listen_port': int(a.listen_port), 'target_ip': a.target_ip, 'target_port': int(a.target_port)})
        write(FORWARDS, json.dumps(rules, indent=2), 0o600)
        apply_forwards(rules)
        run(['ufw', 'allow', f'{a.listen_port}/tcp'], check=False)
        run(['ufw', 'allow', f'{a.listen_port}/udp'], check=False)
        say(f'已启用端口转发：本机 {a.listen_port} (TCP+UDP) -> {a.target_ip}:{a.target_port}')
        return 0
    die('请指定 --add、--remove、--list 或 --clear')


# ---------------------------------------------------------------- CLIProxyAPI (optional)
CPA_CONFIG = """# CLIProxyAPI — generated by gaotou-ai-vps
config-version: 8
server:
  host: 127.0.0.1
  port: {local_port}
  trusted-proxies:
  - 127.0.0.1
  tls:
    enable: false
  discovery:
    enabled: false
management:
  allow-remote: true
  secret-key: {management_key}
  disable-control-panel: false
  disable-auto-update-panel: true
  panel-github-repository: https://github.com/router-for-me/Cli-Proxy-API-Management-Center
access:
  api-keys:
  - {api_key}
oauth:
  auth-dir: {state}/auth
routing:
  strategy: round-robin
  retry:
    request-retry: 3
    max-retry-interval: 30
requests:
  proxy-url: ''
  streaming:
    keepalive-seconds: 15
    bootstrap-retries: 1
  nonstream-keepalive-interval: 15
plugins:
  enabled: true
  dir: {state}/plugins
observability:
  logs:
    debug: false
    logging-to-file: true
    logs-max-total-size-mb: 128
    error-logs-max-files: 10
    request-log: false
  usage:
    usage-statistics-enabled: true
  pprof:
    enable: false
"""


def cmd_cliproxy(a):
    d = set_feature('ai', True)
    c = creds()
    run(['ufw', 'allow', f"{PORT['cliproxy']}/tcp"])
    write_nginx_site(d)
    nginx_reload()
    owner = ('cliproxy', 'cliproxy')
    for p in (pathlib.Path('/etc/cliproxyapi'), CPA_STATE, CPA_STATE / 'auth', CPA_STATE / 'logs', CPA_STATE / 'plugins', CPA_STATE / 'static'):
        p.mkdir(parents=True, exist_ok=True)
        p.chmod(0o700)
        shutil.chown(p, *owner)
    if not CPA_BIN.exists():
        rel = github_latest('router-for-me/CLIProxyAPI')
        tag = rel['tag_name']
        name = f"CLIProxyAPI_{tag[1:]}_linux_{ {'amd64': 'amd64', 'arm64': 'aarch64'}[arch()] }.tar.gz"
        digest = asset_digest(rel, name)
        with tempfile.TemporaryDirectory(prefix='gt-cpa-') as td:
            td = pathlib.Path(td)
            say(f'下载 CLIProxyAPI {tag}（SHA-256 校验）')
            download(f'https://github.com/router-for-me/CLIProxyAPI/releases/download/{tag}/{name}', td / name)
            if not digest:
                download(f'https://github.com/router-for-me/CLIProxyAPI/releases/download/{tag}/checksums.txt', td / 'sums')
                digest = next((l.split()[0] for l in (td / 'sums').read_text().splitlines() if l.split()[-1].lstrip('*') == name), None)
            if not digest or sha256(td / name) != digest:
                die('CLIProxyAPI 安装包校验失败')
            with tarfile.open(td / name) as t:
                m = [x for x in t.getmembers() if x.name.lstrip('./') == 'cli-proxy-api' and x.isfile()]
                if len(m) != 1:
                    die('CLIProxyAPI 安装包缺少主程序')
                CPA_BIN.parent.mkdir(parents=True, exist_ok=True)
                with t.extractfile(m[0]) as src, open(td / 'bin', 'wb') as dst:
                    shutil.copyfileobj(src, dst)
            install_file(td / 'bin', CPA_BIN)
        CPA_BIN.parent.chmod(0o755)
    html = CPA_STATE / 'static/management.html'
    if not html.exists():
        rel = github_latest('router-for-me/Cli-Proxy-API-Management-Center')
        digest = asset_digest(rel, 'management.html')
        with tempfile.TemporaryDirectory(prefix='gt-cpamc-') as td:
            tmp = pathlib.Path(td) / 'management.html'
            say(f"下载 Management Center {rel['tag_name']}")
            download(f"https://github.com/router-for-me/Cli-Proxy-API-Management-Center/releases/download/{rel['tag_name']}/management.html", tmp)
            if not digest or sha256(tmp) != digest:
                die('Management Center 校验失败')
            shutil.copy2(tmp, html)
        html.chmod(0o600)
        shutil.chown(html, *owner)
    if not CPA_CONF.exists():
        write(CPA_CONF, CPA_CONFIG.format(local_port=PORT['cliproxy_local'], state=CPA_STATE,
                                          management_key=c['cliproxy_management_key'], api_key=c['cliproxy_api_key']),
              0o600, owner=owner)
    unit('cli-proxy-api.service', f"""[Unit]
Description=CLIProxyAPI (gaotou-ai-vps)
After=network-online.target
Wants=network-online.target
[Service]
User=cliproxy
Group=cliproxy
WorkingDirectory={CPA_STATE}
Environment=HOME={CPA_STATE}
Environment=MANAGEMENT_STATIC_PATH={CPA_STATE}/static
ExecStart={CPA_BIN} -config {CPA_CONF}
Restart=always
RestartSec=3
UMask=0077
LimitNOFILE=65536
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/etc/cliproxyapi {CPA_STATE}
[Install]
WantedBy=multi-user.target
""")
    systemctl('daemon-reload')
    systemctl('enable', 'cli-proxy-api')
    systemctl('restart', 'cli-proxy-api')
    for _ in range(30):
        if check_cliproxy(d, c):
            break
        time.sleep(1)
    else:
        die('CLIProxyAPI 公网 HTTPS /v1/models 检查失败')
    mark('cliproxy')
    say('cliproxy 完成')


def check_cliproxy(d, c):
    try:
        st, _, body = https_get(d['ip'], PORT['cliproxy'], '/v1/models',
                                {'Authorization': 'Bearer ' + c['cliproxy_api_key'], 'User-Agent': UA})
        return st == 200 and isinstance(json.loads(body).get('data'), list)
    except Exception:
        return False


# ---------------------------------------------------------------- maintenance
def cmd_maint(a):
    d = deploy()
    timers = ['gaotou-vps-rules.timer', 'gaotou-vps-backup.timer']
    if d.get('features', {}).get('ai'):
        say('配置 CLIProxyAPI 空闲无损热更新定时器')
        shutil.copy2(FILES / 'cliproxy-auto-update', '/usr/local/sbin/cliproxy-auto-update')
        os.chmod('/usr/local/sbin/cliproxy-auto-update', 0o755)
        write('/etc/cliproxy-auto-update/instances.json', json.dumps([{
            'service': 'cli-proxy-api.service', 'binary': str(CPA_BIN), 'config': str(CPA_CONF),
            'static_dir': str(CPA_STATE / 'static'), 'local_url': f"http://127.0.0.1:{PORT['cliproxy_local']}/v1/models",
            'public_url': f"https://{d['ip']}:{PORT['cliproxy']}/v1/models"}], indent=2), 0o600)
        unit('cliproxy-auto-update.service', """[Unit]
Description=CLIProxyAPI transactional auto-update
After=network-online.target
Wants=network-online.target
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/cliproxy-auto-update
TimeoutStartSec=15min
TimeoutStopSec=120s
UMask=0077
""")
        unit('cliproxy-auto-update.timer', """[Unit]
Description=CLIProxyAPI auto-update every 30 minutes
[Timer]
OnCalendar=*-*-* *:00,30:00 UTC
RandomizedDelaySec=10min
Persistent=true
Unit=cliproxy-auto-update.service
[Install]
WantedBy=timers.target
""")
        timers.append('cliproxy-auto-update.timer')

    unit('gaotou-vps-rules.service', """[Unit]
Description=Refresh local rule mirror (gaotou-ai-vps)
Wants=network-online.target
After=network-online.target
[Service]
Type=oneshot
UMask=0022
ExecStart=/usr/local/sbin/gaotou-vps-refresh-rules
""")
    unit('gaotou-vps-rules.timer', """[Unit]
Description=Daily rule mirror refresh (gaotou-ai-vps)
[Timer]
OnCalendar=daily
RandomizedDelaySec=1800
Persistent=true
[Install]
WantedBy=timers.target
""")

    OPT.mkdir(parents=True, exist_ok=True)
    if HERE != OPT / 'tool':
        if (OPT / 'tool').exists():
            shutil.rmtree(OPT / 'tool')
        shutil.copytree(HERE, OPT / 'tool')
    tool = pathlib.Path('/usr/local/sbin/gaotou-vps')
    tool.unlink(missing_ok=True)
    tool.symlink_to(OPT / 'tool/gaotou-vps.py')
    (OPT / 'tool/gaotou-vps.py').chmod(0o755)
    unit('gaotou-vps-backup.service', """[Unit]
Description=Daily configuration backup (gaotou-ai-vps)
[Service]
Type=oneshot
UMask=0077
ExecStart=/usr/local/sbin/gaotou-vps backup
""")
    unit('gaotou-vps-backup.timer', """[Unit]
Description=Daily configuration backup (gaotou-ai-vps)
[Timer]
OnCalendar=*-*-* 03:15:00
RandomizedDelaySec=15m
Persistent=true
[Install]
WantedBy=timers.target
""")
    systemctl('daemon-reload')
    for t in timers:
        systemctl('enable', '--now', t)
    if d.get('features', {}).get('ai'):
        p = run(['/usr/local/sbin/cliproxy-auto-update', '--check'], check=False, timeout=300)
        if p.returncode:
            die('CLIProxyAPI 自动更新器自检未通过：' + (p.stdout + p.stderr).strip().splitlines()[-1])
    cmd_backup(a)
    mark('maint')
    say('maint 完成')


BACKUP_PATHS = ['etc/gaotou-ai-vps', 'etc/hysteria', 'etc/cliproxyapi', 'etc/cliproxy-auto-update',
                'etc/nginx/sites-available', 'etc/nginx/conf.d', 'etc/letsencrypt', 'etc/ssh/sshd_config.d',
                'etc/sysctl.d/99-gaotou-vps.conf', 'etc/ufw', 'etc/systemd/system',
                'var/lib/cliproxyapi/auth', 'var/lib/cliproxyapi/plugins',
                'var/lib/gaotou-ai-vps/rules-state.json', 'usr/local/x-ui/bin/config.json']


def cmd_backup(a):
    BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
    BACKUPS.chmod(0o700)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    dest = BACKUPS / f'config-{stamp}.tar.gz'
    with tempfile.TemporaryDirectory(prefix='gt-backup-') as td:
        snap = pathlib.Path(td) / 'x-ui.db'
        if XUI_DB.exists():
            with sqlite3.connect(f'file:{XUI_DB}?mode=ro', uri=True) as src, sqlite3.connect(str(snap)) as dst:
                src.backup(dst)
        old = os.umask(0o077)
        try:
            with tarfile.open(dest, 'w:gz') as t:
                if snap.exists():
                    t.add(snap, arcname='etc/x-ui/x-ui.db')
                for rel in BACKUP_PATHS:
                    if pathlib.Path('/' + rel).exists():
                        t.add('/' + rel, arcname=rel)
        finally:
            os.umask(old)
    dest.chmod(0o600)
    for p in sorted(BACKUPS.glob('config-*.tar.gz'))[:-7]:
        p.unlink()
    say(f'配置备份完成：{dest}（保留最近 7 份，仅 root 可读）')


# ---------------------------------------------------------------- verify
def cmd_verify(a):
    d, c = deploy(), creds()
    ip, rows = d['ip'], []
    feat = d.get('features', {})

    def check(name, ok, hint=''):
        rows.append((name, bool(ok), hint))

    svcs = ['x-ui', 'nginx', 'gaotou-vps-sub']
    if feat.get('hy2'):
        svcs.append('hysteria-server')
    if feat.get('ai'):
        svcs.append('cli-proxy-api')
    for u in svcs:
        check(f'服务 {u}', active(u))

    timers = ['gaotou-vps-cert-renew.timer', 'gaotou-vps-rules.timer', 'gaotou-vps-backup.timer']
    if feat.get('ai'):
        timers.append('cliproxy-auto-update.timer')
    for t in timers:
        check(f'定时器 {t}', active(t))

    check('IP 证书有效（含本机 IP，剩余超过 1 天）', cert_ok(ip))
    listening = run(['ss', '-Hlnt'], quiet=True).stdout
    tcp_ports = ['http', 'reality', 'tls', 'sub', 'panel'] + (['cliproxy'] if feat.get('ai') else [])
    for p in tcp_ports:
        check(f'TCP 端口 {PORT[p]} 在监听', f':{PORT[p]} ' in listening)
    if feat.get('hy2'):
        udp_listening = run(['ss', '-Hlnu'], quiet=True).stdout
        check(f"UDP 端口 {PORT['hy2']} (Hysteria2) 在监听", f":{PORT['hy2']} " in udp_listening)

    tls_ports = ['reality', 'tls', 'sub', 'panel'] + (['cliproxy'] if feat.get('ai') else [])
    for p in tls_ports:
        try:
            with socket.create_connection((ip, PORT[p]), timeout=8) as s:
                with ssl.create_default_context().wrap_socket(s, server_hostname=ip):
                    ok = True
        except Exception:
            ok = False
        check(f'{PORT[p]} 的 TLS 证书受系统信任', ok)

    try:
        st, _, _ = https_get(ip, PORT['panel'], c['panel_path'])
        check('3x-ui 面板 HTTPS 可打开', st in (200, 301, 302, 307, 308))
    except Exception:
        check('3x-ui 面板 HTTPS 可打开', False)

    subs = check_subscriptions(d, c)
    check('Clash / Mihomo 订阅（含双节点与 CC/AGY AI 分流规则）', subs['clash'])
    check('Shadowrocket 订阅（两条 vless 链接）', subs['shadowrocket'])
    try:
        bad = rule_problems(served_clash(d, c))
    except Exception:
        bad = ['订阅读取失败']
    check('规则镜像完整且格式匹配', not bad, '；'.join(bad))

    if feat.get('ai'):
        check('CLIProxyAPI /v1/models 返回 200', check_cliproxy(d, c))
        try:
            st, _, _ = https_get(ip, PORT['cliproxy'], '/management.html')
            check('CLIProxyAPI 管理中心可打开', st == 200)
        except Exception:
            check('CLIProxyAPI 管理中心可打开', False)

    problem = xray_layout_problem(c)
    check('节点结构（双身份、flow、空 SNI、IPv4 出站）', not problem, problem or '')
    xray = (run([str(XUI / 'bin' / f'xray-linux-{arch()}'), 'version'], check=False, quiet=True).stdout.splitlines() or [''])[0]
    check(f'Xray 内核锁定在 {XRAY_VERSION}', XRAY_VERSION.lstrip('v') in xray)
    eff = run(['sshd', '-T'], quiet=True).stdout.lower()
    check('SSH 已关闭密码登录', 'passwordauthentication no' in eff and 'kbdinteractiveauthentication no' in eff)
    check('SSH root 仅允许密钥登录', re.search(r'permitrootlogin (prohibit-password|without-password)', eff))
    check('UFW 防火墙已启用', 'Status: active' in run(['ufw', 'status'], quiet=True).stdout)
    tz = run(['timedatectl', 'show', '--property=Timezone', '--value'], quiet=True).stdout.strip()
    check(f"时区为 {d['timezone']}", tz == d['timezone'])
    check('至少有一份本地加密备份', any(BACKUPS.glob('config-*.tar.gz')))
    if a.full:
        try:
            p = run([str(CERTBOT / 'bin/certbot'), 'renew', '--dry-run', '--no-random-sleep-on-renew',
                     '--run-deploy-hooks', '--cert-name', ip], check=False, timeout=300)
            ok = p.returncode == 0
        except subprocess.TimeoutExpired:
            ok = False
        check('证书续期演练（certbot renew --dry-run）', ok)
    for name, ok, hint in rows:
        print(f"{'PASS' if ok else 'FAIL'}  {name}{'  ' + hint if hint and not ok else ''}")
    failed = [r for r in rows if not r[1]]
    write(ETC / 'last-verify.json', json.dumps({'at': time.time(), 'failed': [r[0] for r in failed], 'total': len(rows)},
                                              ensure_ascii=False, indent=2), 0o600)
    print(f'\n验收：{len(rows) - len(failed)}/{len(rows)} 通过')
    return 1 if failed else 0


# ---------------------------------------------------------------- export
def render_export_markdown(d, c, lang='zh'):
    labels = load(FILES / 'export-labels.json')
    L = labels.get(lang) or labels['en']
    brand = load(FILES / 'brand-meta.json') if (FILES / 'brand-meta.json').exists() else {}
    ip, sub = d['ip'], f"https://{d['ip']}:{PORT['sub']}"
    feat = d.get('features', {})
    nodes = L['nodes'].replace('{reality}', c['reality_name']).replace('{tls}', c['tls_name'])
    sections = [f"""# {L['title'].replace('{alias}', d['alias'])}

> {L['warn']}

| {L['item']} | {L['value']} |
| --- | --- |
| {L['ssh']} | `ssh {d['alias']}` |
| {L['ip']} | `{ip}` |
| {L['tz']} | `{d['timezone']}` |

## {L['subs']}

| {L['use']} | {L['url']} |
| --- | --- |
| Clash Verge Rev / OpenClash / Mihomo | `{sub}{c['clash_path']}{c['sub_id_clash']}` |
| {L['mobile']} | `{sub}{c['sub_path']}{c['sub_id_mobile']}` |

{nodes}"""]

    if feat.get('hy2') and c.get('hy2_password'):
        hy2_uri = render_hy2_uri(ip, PORT['hy2'], c['hy2_password'], c.get('hy2_name', f"{d['alias']}-Hy2"))
        sections.append(f"""## {L['hy2_h']}

`{hy2_uri}`

{L['hy2_note']}""")

    sections.append(f"""## {L['panel']}

| {L['item']} | {L['value']} |
| --- | --- |
| {L['addr']} | `https://{ip}:{PORT['panel']}{c['panel_path']}` |
| {L['user']} | `{c['panel_username']}` |
| {L['pass']} | `{c['panel_password']}` |""")

    if feat.get('ai'):
        sections.append(f"""## CLIProxyAPI

| {L['item']} | {L['value']} |
| --- | --- |
| {L['cpa_mgmt']} | `https://{ip}:{PORT['cliproxy']}/management.html` |
| {L['cpa_key']} | `{c['cliproxy_management_key']}` |
| {L['cpa_base']} | `https://{ip}:{PORT['cliproxy']}/v1` |
| {L['api_key']} | `{c['cliproxy_api_key']}` |

{L['empty']}""")

    site_url = brand.get('siteUrl', 'https://gaotou.cc.cd')
    x_handle = brand.get('xHandle', '@gaotoubit')
    x_url = brand.get('xUrl', 'https://x.com/gaotoubit')
    tg_handle = brand.get('tgHandle', '@gaotou_ai')
    tg_url = brand.get('tgUrl', 'https://t.me/gaotou_ai')
    tg_str = f" · TG: [{tg_handle}]({tg_url})" if tg_handle else ""
    guide_lines = [
        f"## {L['guide_h']}",
        "",
        L['guide_1'],
        L['guide_2'],
        f"{L['guide_3']}{site_url} （X: [{x_handle}]({x_url}){tg_str}）",
    ]
    comp = brand.get('companionGuide') or {}
    if comp.get('enabled') and comp.get('url'):
        desc = comp.get('descZh') if lang == 'zh' else (comp.get('descEn') or comp.get('descZh'))
        guide_lines.append(f"4. {desc} {comp['url']}")
    sections.append('\n'.join(guide_lines))
    return '\n\n'.join(sections) + '\n'


def cmd_export(a):
    if sys.stdout.isatty() and not a.force:
        die('export 会输出全部密码与订阅链接，请通过 remote.sh save 重定向保存到本机文件')
    print(render_export_markdown(deploy(), creds(), a.lang), end='')
    return 0


COUNT_NAMES = {'both': '进出双向累计', 'out': '仅计出站', 'in': '仅计入站', 'max': '进出取较大侧'}


def shown_usage(c):
    req = urllib.request.Request('http://127.0.0.1:2097' + c['clash_path'] + c['sub_id_clash'], headers={'User-Agent': 'clash.meta'})
    with urllib.request.urlopen(req, timeout=15) as r:
        info = dict(kv.strip().split('=', 1) for kv in r.headers['Subscription-Userinfo'].split(';'))
        reset = r.headers.get('X-Subscription-Reset') or '无'
    return (int(info['upload']) + int(info['download'])) / 1024 ** 3, int(info['total']) / 1024 ** 3, reset


def cmd_traffic(a):
    d = deploy()
    if 'sub' not in d.get('done', {}):
        die('请先完成 sub 阶段')
    if a.count:
        d['traffic_count'] = a.count
        write(DEPLOY, json.dumps(d, indent=2, ensure_ascii=False), 0o600)
        cfg = load(ETC / 'sub-proxy.json')
        cfg['count'] = a.count
        write(ETC / 'sub-proxy.json', json.dumps(cfg, indent=2), 0o640, owner=('root', 'gt-sub'))
    if a.used_gb is not None:
        if a.used_gb < 0:
            die('--used-gb 不能是负数')
        write(ETC / 'traffic-calibration.json', json.dumps({'id': secrets.token_hex(6), 'at': int(time.time()),
              'used_bytes': int(a.used_gb * 1024 ** 3)}), 0o640, owner=('root', 'gt-sub'))
    if a.count or a.used_gb is not None:
        systemctl('restart', 'gaotou-vps-sub')
        time.sleep(2)
    used, total, reset = shown_usage(creds())
    say(f"计费统计：{COUNT_NAMES[d.get('traffic_count', 'both')]}；客户端显示：已用 {used:.2f} / {total:.0f} GB，下次重置 {reset}")


def cmd_kiwivm(a):
    d, path = deploy(), ETC / 'kiwivm.json'
    if 'sub' not in d.get('done', {}):
        die('请先完成 sub 阶段')
    if a.remove:
        path.unlink(missing_ok=True)
        systemctl('restart', 'gaotou-vps-sub')
        return say('已取消 KiwiVM 官方读数，改回本机网卡统计')
    try:
        k = json.loads(sys.stdin.read())
        veid, key = str(k['veid']), str(k['api_key'])
    except (ValueError, KeyError, TypeError):
        die('未从标准输入读到 {"veid": ..., "api_key": ...}')
    if not re.fullmatch(r'[0-9]{1,12}', veid) or not re.fullmatch(r'private_[A-Za-z0-9]{8,64}', key):
        die('VEID 应为数字，API Key 应以 private_ 开头')
    url = 'https://api.64clouds.com/v1/getServiceInfo?' + urllib.parse.urlencode({'veid': veid, 'api_key': key})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'gaotou-vps-sub/1.0'}), timeout=15) as r:
            j = json.load(r)
    except Exception as e:
        die('连不上 KiwiVM API：' + type(e).__name__)
    if j.get('error'):
        die('KiwiVM 拒绝了该 VEID / API Key（错误码 ' + str(j.get('error')) + '）')
    if d['ip'] not in (j.get('ip_addresses') or []):
        die('该 VEID 对应的不是本台服务器（IP 不一致）')
    write(path, json.dumps({'veid': veid, 'api_key': key}), 0o640, owner=('root', 'gt-sub'))
    systemctl('restart', 'gaotou-vps-sub')
    m = j.get('monthly_data_multiplier') or 1
    used, total = int(j['data_counter']) * m / 1024 ** 3, int(j['plan_monthly_data']) * m / 1024 ** 3
    reset = datetime.datetime.fromtimestamp(int(j['data_next_reset'])).strftime('%Y-%m-%d %H:%M')
    say(f'订阅用量已切换为 KiwiVM 官方读数：已用 {used:.2f} / {total:.0f} GB，下次重置 {reset}')


# ---------------------------------------------------------------- main
CORE_PHASES = ['base', 'cert', 'xui', 'sub']


def build_parser():
    ap = argparse.ArgumentParser(description='糕头 AI VPS (gaotou-ai-vps) 服务器部署工具')
    sp = ap.add_subparsers(dest='cmd', required=True)
    i = sp.add_parser('init')
    i.add_argument('--ip', required=True)
    i.add_argument('--alias', required=True)
    i.add_argument('--timezone', required=True)
    i.add_argument('--ssh-port', type=int)
    i.add_argument('--quota-gb', type=int, help='每月流量额度（GB），仅用于客户端显示；默认 1000')
    i.add_argument('--reset-day', type=int, help='每月流量重置日（1–28）；默认按开通日推算')
    i.add_argument('--with-hy2', action='store_true', help='同时启用 Hysteria2 高速抗丢包节点')
    i.add_argument('--with-ai', action='store_true', help='同时启用 CLIProxyAPI 接口中台')
    for name in CORE_PHASES + ['hy2', 'cliproxy', 'maint', 'all', 'backup']:
        sp.add_parser(name)
    f = sp.add_parser('forward', help='管理独立的 nftables 流量中转转发规则')
    f.add_argument('--add', action='store_true')
    f.add_argument('--remove', action='store_true')
    f.add_argument('--list', action='store_true')
    f.add_argument('--clear', action='store_true')
    f.add_argument('--listen-port', type=int)
    f.add_argument('--target-ip')
    f.add_argument('--target-port', type=int)
    v = sp.add_parser('verify')
    v.add_argument('--full', action='store_true', help='包含证书续期 dry-run 演练')
    t = sp.add_parser('traffic')
    t.add_argument('--count', choices=['both', 'out', 'in', 'max'])
    t.add_argument('--used-gb', type=float)
    k = sp.add_parser('kiwivm')
    k.add_argument('--remove', action='store_true')
    e = sp.add_parser('export')
    e.add_argument('--force', action='store_true')
    e.add_argument('--lang', default='zh')
    return ap


def main():
    a = build_parser().parse_args()
    if os.geteuid() != 0:
        die('需要 root 权限运行')
    os.umask(0o022)
    if a.cmd == 'init':
        return cmd_init(a)
    if a.cmd == 'all':
        d = deploy()
        feat = d.get('features', {})
        phases = list(CORE_PHASES)
        if feat.get('hy2'):
            phases.append('hy2')
        if feat.get('ai'):
            phases.append('cliproxy')
        phases.append('maint')
        for ph in phases:
            globals()['cmd_' + ph](a)
        a.full = True
        return cmd_verify(a)
    return globals()['cmd_' + a.cmd](a) or 0


if __name__ == '__main__':
    sys.exit(main())
