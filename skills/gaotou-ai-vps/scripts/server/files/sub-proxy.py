#!/usr/bin/env python3
"""Subscription front for 3x-ui (gaotou-ai-vps): forwards only known subscription paths,
adds traffic usage headers (Subscription-Userinfo) from NIC counters, and never logs request URLs."""
import base64, datetime as dt, http.server, json, os, pathlib, re, threading, time, urllib.error, urllib.parse, urllib.request

CFG = json.loads(pathlib.Path('/etc/gaotou-ai-vps/sub-proxy.json').read_text())
STATE = pathlib.Path('/var/lib/gaotou-vps-sub/traffic.json')
LOCK = threading.Lock()
CAL_CFG = pathlib.Path('/etc/gaotou-ai-vps/traffic-calibration.json')
COUNT = {'both': lambda rx, tx: rx + tx, 'out': lambda rx, tx: tx, 'in': lambda rx, tx: rx, 'max': max}
KIWI_CFG = pathlib.Path('/etc/gaotou-ai-vps/kiwivm.json')
KIWI_CACHE = STATE.with_name('kiwivm.json')
KIWI_LOCK = threading.Lock()
KIWI_TRY = [0]
HOP = {'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization', 'te', 'trailers',
       'transfer-encoding', 'upgrade', 'content-length', 'subscription-userinfo', 'profile-title',
       'profile-update-interval'}


def cycle_dates(now=None):
    now = now or dt.datetime.now()
    day = CFG.get('reset_day')
    if not day:
        return 'since-install', ''
    y, m = now.year, now.month
    if now.day < day:
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    start = dt.date(y, m, day)
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return start.isoformat(), dt.date(ny, nm, day).isoformat()


def counters():
    p = pathlib.Path('/sys/class/net') / CFG['interface'] / 'statistics'
    return int((p / 'rx_bytes').read_text()), int((p / 'tx_bytes').read_text())


def save(s):
    tmp = STATE.with_suffix('.tmp')
    tmp.write_text(json.dumps(s))
    os.chmod(tmp, 0o600)
    tmp.replace(STATE)


def sample():
    with LOCK:
        rx, tx = counters()
        boot = pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        start, reset = cycle_dates()
        try:
            s = json.loads(STATE.read_text())
        except (FileNotFoundError, ValueError):
            s = None
        if not s or s.get('cycle') != start:
            s = {'cycle': start, 'rx': 0, 'tx': 0, 'last_rx': rx, 'last_tx': tx, 'boot': boot}
        same = s['boot'] == boot
        s['rx'] += max(0, rx - s['last_rx']) if same else rx
        s['tx'] += max(0, tx - s['last_tx']) if same else tx
        s.update(last_rx=rx, last_tx=tx, boot=boot, updated=int(time.time()))
        try:
            cal = json.loads(CAL_CFG.read_text())
        except (FileNotFoundError, ValueError):
            cal = None
        if cal and cal.get('id') != (s.get('cal') or {}).get('id') \
                and cycle_dates(dt.datetime.fromtimestamp(cal['at']))[0] == start:
            s['cal'] = {'id': cal['id'], 'used': int(cal['used_bytes']), 'rx': s['rx'], 'tx': s['tx']}
        save(s)
        count = COUNT.get(CFG.get('count'), COUNT['both'])
        c = s.get('cal')
        used = c['used'] + count(s['rx'] - c['rx'], s['tx'] - c['tx']) if c else count(s['rx'], s['tx'])
        local = s['rx'] + s['tx']
        up = used * s['rx'] // local if local else 0
        return {'upload': up, 'download': used - up, 'total': CFG.get('total_bytes') or 0,
                'expire': 0, 'cycle_start': start, 'next_reset': reset}


def kiwivm():
    if not KIWI_CFG.exists():
        return None
    with KIWI_LOCK:
        try:
            c = json.loads(KIWI_CACHE.read_text())
        except (FileNotFoundError, ValueError):
            c = None
        now = time.time()
        if (c and now - c['fetched'] < 600) or now - KIWI_TRY[0] < 60:
            return c if c and now < c['next_reset'] else None
        KIWI_TRY[0] = now
        try:
            k = json.loads(KIWI_CFG.read_text())
            url = 'https://api.64clouds.com/v1/getServiceInfo?' + urllib.parse.urlencode({'veid': k['veid'], 'api_key': k['api_key']})
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'gaotou-vps-sub/1.0'}), timeout=10) as r:
                j = json.load(r)
            if j.get('error'):
                raise ValueError('kiwivm error')
            m = j.get('monthly_data_multiplier') or 1
            c = {'used': int(j['data_counter']) * m, 'total': int(j['plan_monthly_data']) * m,
                 'next_reset': int(j['data_next_reset']), 'fetched': int(now)}
            tmp = KIWI_CACHE.with_suffix('.tmp')
            tmp.write_text(json.dumps(c))
            os.chmod(tmp, 0o600)
            tmp.replace(KIWI_CACHE)
        except Exception as e:
            print('kiwivm fetch error: ' + type(e).__name__, flush=True)
        return c if c and now < c['next_reset'] else None


def usage():
    info = sample()
    k = kiwivm()
    if not k:
        return info
    local = info['upload'] + info['download']
    up = k['used'] * info['upload'] // local if local else 0
    return dict(info, upload=up, download=k['used'] - up, total=k['total'],
                next_reset=dt.datetime.fromtimestamp(k['next_reset']).date().isoformat())


def sampler():
    while True:
        try:
            sample()
            kiwivm()
        except Exception as e:
            print('traffic sampler error: ' + type(e).__name__, flush=True)
        time.sleep(30)


def yaml_filename(v):
    def fix(m):
        name = m.group(2)
        return m.group(1) + (name if name.lower().endswith(('.yaml', '.yml')) else name + '.yaml') + m.group(3)
    v = re.sub(r"(filename\*=UTF-8'')([^;\s]+)()", fix, v)
    return re.sub(r'(filename=")([^"]+)(")', fix, v)


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.handle_request(True)

    def do_GET(self):
        self.handle_request(False)

    def handle_request(self, head):
        path = self.path.split('?', 1)[0]
        if self.path != path or not any(re.fullmatch(re.escape(p) + r'[A-Za-z0-9_-]{1,128}', path) for p in CFG['paths']):
            self.send_error(404)
            return
        headers = {'Host': CFG['upstream_host'], 'User-Agent': self.headers.get('User-Agent', 'SubscriptionClient')}
        req = urllib.request.Request(CFG['upstream'] + path, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                status, upheaders, body = r.status, r.headers, r.read(2 * 1024 * 1024 + 1)
        except urllib.error.HTTPError as e:
            status, upheaders, body = e.code, e.headers, e.read(4096)
        except Exception:
            self.send_error(502, 'Subscription service unavailable')
            return
        if len(body) > 2 * 1024 * 1024:
            self.send_error(502)
            return
        self.send_response(status)
        is_yaml = 'yaml' in (upheaders.get('Content-Type') or '')
        for k, v in upheaders.items():
            if k.lower() == 'content-disposition' and is_yaml:
                v = yaml_filename(v)
            if k.lower() not in HOP:
                self.send_header(k, v)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        if status == 200:
            info = usage()
            self.send_header('Subscription-Userinfo', '; '.join(f'{k}={info[k]}' for k in ('upload', 'download', 'total', 'expire')))
            title = CFG.get('profile_title', 'Gaotou AI VPS')
            self.send_header('Profile-Title', 'base64:' + base64.b64encode(title.encode()).decode())
            self.send_header('Profile-Update-Interval', '12')
            if info['next_reset']:
                self.send_header('X-Subscription-Reset', info['next_reset'])
        self.end_headers()
        if not head:
            self.wfile.write(body)


if __name__ == '__main__':
    if CFG.get('reset_day') and not 1 <= CFG['reset_day'] <= 28:
        raise SystemExit('reset_day must be 1..28')
    STATE.parent.mkdir(parents=True, exist_ok=True)
    sample()
    threading.Thread(target=sampler, daemon=True).start()
    http.server.ThreadingHTTPServer(('127.0.0.1', 2097), Handler).serve_forever()
