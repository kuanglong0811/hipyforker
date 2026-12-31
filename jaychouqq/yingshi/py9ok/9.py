"""剧踪电影网 (juzong.vip) TVBox Spider。"""
import requests
import base64
import hashlib
import html as _html
import json
import re
import threading
import time
from urllib.parse import quote, unquote
try:
    import requests
except Exception:
    requests = None
try:
    import urllib3
    urllib3.disable_warnings()
except Exception:
    pass
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass
HOSTS = [
    "https://www.juzong.vip",
    "https://www.juzong01.me",
    "https://www.juzong02.me",
    "https://www.juzong.me",
]
UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
CATS = [
    {"id": "1", "name": "电影"},
    {"id": "2", "name": "剧集"},
    {"id": "3", "name": "综艺"},
    {"id": "4", "name": "动漫"},
]
PROXY = "https://jzpic.ok1333.cn"
JZPLAYER = "https://jzpic.wanmeikan.xyz"
PIC_HOST = "https://www.juzong01.me"
SALT = "EhKWf0"
_RE_BOX = re.compile(r'<div[^>]*class="[^"]*\bstui-vodlist__box\b[^"]*"[^>]*>')
_RE_MEDIA_UL = re.compile(r'<ul[^>]*class="[^"]*\bstui-vodlist__media\b[^"]*"[^>]*>')
_RE_THUMB = re.compile(r'<a[^>]*class="[^"]*\bstui-vodlist__thumb\b[^"]*"[^>]*>')
_RE_PIC_TEXT = re.compile(r'<span[^>]*class="[^"]*\bpic-text\b[^"]*"[^>]*>(.*?)</span>', re.S)
_RE_TAG = re.compile(r"<[^>]+>")
_RE_SPACE = re.compile(r"\s+")
_RE_PAGES = re.compile(r'class="num">\s*\d+\s*/\s*(\d+)\s*<')
_SESSION = None
_HOST = ""
_HOST_TIME = 0
_CACHE = {}
_CACHE_LOCK = threading.RLock()
_SBOX = bytes.fromhex(
    "637c777bf26b6fc53001672bfed7ab76ca82c97dfa5947f0add4a2af9ca472c0"
    "b7fd9326363ff7cc34a5e5f171d8311504c723c31896059a071280e2eb27b275"
    "09832c1a1b6e5aa0523bd6b329e32f8453d100ed20fcb15b6acbbe394a4c58cf"
    "d0efaafb434d338545f9027f503c9fa851a3408f929d38f5bcb6da2110fff3d2"
    "cd0c13ec5f974417c4a77e3d645d197360814fdc222a908846eeb814de5e0bdb"
    "e0323a0a4906245cc2d3ac629195e479e7c8376d8dd54ea96c56f4ea657aae08"
    "ba78252e1ca6b4c6e8dd741f4bbd8b8a703eb5664803f60e613557b986c11d9e"
    "e1f8981169d98e949b1e87e9ce5528df8ca1890dbfe6426841992d0fb054bb16")
_INV_SBOX = bytes(_SBOX.index(i) for i in range(256))
def _clean(text):
    s = _RE_TAG.sub("", str(text or ""))
    s = _html.unescape(s).replace("\xa0", " ")
    return _RE_SPACE.sub(" ", s).strip()
def _fix_pic(url):
    s = _html.unescape(str(url or "").strip())
    if s.startswith("//"):
        return "https:" + s
    if s.startswith("/"):
        return (_HOST or PIC_HOST) + s
    if s.lower().startswith("http://"):
        return "https://" + s[7:]
    return s
def _cache_get(key):
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit and (time.time() - hit[1]) < hit[2]:
            return hit[0]
    return None
def _cache_put(key, value, ttl):
    if value is None or value == "":
        return
    with _CACHE_LOCK:
        _CACHE[key] = (value, time.time(), ttl)
        if len(_CACHE) > 200:
            for k in list(_CACHE)[:60]:
                _CACHE.pop(k, None)
def _session():
    global _SESSION
    if _SESSION is None and requests is not None:
        _SESSION = requests.Session()
        _SESSION.headers.update({"User-Agent": UA})
    return _SESSION
def _text(url, timeout=12, referer=None, retries=1):
    s = _session()
    if s is None:
        return ""
    hd = {"Referer": referer} if referer else None
    for i in range(retries + 1):
        try:
            r = s.get(url, headers=hd, timeout=timeout, verify=False)
            if r.status_code == 200:
                return r.content.decode("utf-8", "replace")
            if r.status_code in (404, 410):
                return ""
        except Exception:
            pass
        if i < retries:
            time.sleep(0.5)
    return ""
def _json(url, timeout=15):
    s = _session()
    if s is None:
        return None
    for i in range(2):
        try:
            r = s.get(url, timeout=timeout, verify=False)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        if i == 0:
            time.sleep(0.4)
    return None
def _parse_hosts(html):
    m = re.search(r'id="url-list"([\s\S]{0,8000})', html or "")
    if not m:
        return []
    out = []
    for u in re.findall(r'data-url="([^"]+)"', m.group(1)) + \
            re.findall(r'href="(https?://[^"]+)"', m.group(1)):
        u = u.strip().rstrip("/")
        if u and u not in out:
            out.append(u)
    return out
def _host():
    global _HOST, _HOST_TIME
    if _HOST and time.time() - _HOST_TIME < 300:
        return _HOST
    seen, cands = set(), []
    for h in HOSTS:
        if h not in seen:
            seen.add(h)
            cands.append(h)
    i = 0
    while i < len(cands):
        base = cands[i]
        i += 1
        home = _text(base + "/", timeout=6, referer=base + "/", retries=0)
        if home and "/voddetail/" in home and "stui-vodlist" in home:
            _HOST, _HOST_TIME = base, time.time()
            _cache_put("raw:home", home, 60)
            return base
        for u in _parse_hosts(home):
            if u not in seen:
                seen.add(u)
                cands.append(u)
    return ""
def _get(path, timeout=12):
    global _HOST, _HOST_TIME
    for _ in range(2):
        base = _host()
        if not base:
            return ""
        html = _text(base + path, timeout=timeout, referer=base + "/")
        if html:
            return html
        _HOST, _HOST_TIME = "", 0
    return ""
def _card(chunk):
    m = _RE_THUMB.search(chunk or "")
    if not m:
        return None
    tag = m.group(0)
    hm = re.search(r'href="(/voddetail/(\d+)[^"]*)"', tag)
    if not hm:
        return None
    tm = re.search(r'title="([^"]*)"', tag)
    title = _clean(tm.group(1)) if tm else ""
    if not title:
        nm = re.search(r"<h[34][^>]*>[\s\S]*?<a[^>]*>([\s\S]*?)</a>", chunk)
        title = _clean(nm.group(1)) if nm else ""
    pm = re.search(r'data-original="([^"]*)"', tag) or re.search(r'data-src="([^"]*)"', tag)
    rm = _RE_PIC_TEXT.search(chunk)
    return {
        "vod_id": hm.group(2),
        "vod_name": title or hm.group(2),
        "vod_pic": _fix_pic(pm.group(1) if pm else ""),
        "vod_remarks": _clean(rm.group(1)) if rm else "",
    }
def _items(html, search=False):
    if not html:
        return []
    chunks = []
    if search:
        m = _RE_MEDIA_UL.search(html)
        if not m:
            return []
        end = html.find("</ul>", m.end())
        body = html[m.end():end if end > 0 else len(html)]
        chunks = re.findall(r"<li\b[\s\S]*?</li>", body)
    else:
        ms = list(_RE_BOX.finditer(html))
        for i, m in enumerate(ms):
            end = ms[i + 1].start() if i + 1 < len(ms) else len(html)
            chunks.append(html[m.end():end])
    out, seen = [], set()
    for chunk in chunks:
        item = _card(chunk)
        if item and item["vod_id"] not in seen:
            seen.add(item["vod_id"])
            out.append(item)
    return out
def _play_path(href):
    s = _html.unescape(str(href or "").strip())
    m = re.search(r"/vodplay/(\d+)-(\d+)-(\d+)", s)
    if m:
        return "/vodplay/%s-%s-%s/" % (m.group(1), m.group(2), m.group(3))
    m = re.fullmatch(r"(\d+)-(\d+)-(\d+)", s)
    return "/vodplay/%s-%s-%s/" % (m.group(1), m.group(2), m.group(3)) if m else ""
def _meta(html, vid):
    html = html or ""
    name = ""
    m = re.search(r'<h1[^>]*class="[^"]*\btitle\b[^"]*"[^>]*>([\s\S]*?)</h1>', html)
    if m:
        name = _clean(m.group(1))
    pic = ""
    tm = re.search(r'<div[^>]*class="[^"]*\bstui-content__thumb\b[^"]*"[^>]*>([\s\S]*?)</div>', html)
    if tm:
        pm = re.search(r'data-original="([^"]+)"', tm.group(1)) or re.search(r'src="([^"]+)"', tm.group(1))
        if pm:
            pic = pm.group(1)
    info = {"vod_id": str(vid), "vod_name": name or str(vid), "vod_pic": _fix_pic(pic)}
    for block in re.findall(r'<p[^>]*class="[^"]*\bdata\b[^"]*"[^>]*>([\s\S]*?)</p>', html):
        txt = _clean(block)
        if txt.startswith("类型"):
            m = re.search(r"类型[：:]\s*(.*?)\s*地区[：:]", txt)
            if m:
                info["type_name"] = m.group(1).strip()
            m = re.search(r"地区[：:]\s*(.*?)\s*年份[：:]", txt)
            if m:
                info["vod_area"] = m.group(1).strip()
            m = re.search(r"年份[：:]\s*((?:19|20)\d{2})", txt)
            if m:
                info["vod_year"] = m.group(1)
        elif txt.startswith("主演"):
            vals = [_clean(x) for x in re.findall(r"<a[^>]*>([\s\S]*?)</a>", block)]
            vals = [v for v in vals if v]
            info["vod_actor"] = ", ".join(vals) if vals else txt.split("：", 1)[-1].strip()
        elif txt.startswith("导演"):
            vals = [_clean(x) for x in re.findall(r"<a[^>]*>([\s\S]*?)</a>", block)]
            vals = [v for v in vals if v]
            info["vod_director"] = ", ".join(vals) if vals else txt.split("：", 1)[-1].strip()
        elif txt.startswith("更新"):
            m = re.search(r"更新[：:]\s*(\S+)", txt)
            if m:
                info["vod_pubdate"] = m.group(1)
        elif txt.startswith(("简介", "剧情")):
            m = re.search(r'<span[^>]*class="[^"]*\bdetail-content\b[^"]*"[^>]*>([\s\S]*?)</span>', block) or \
                re.search(r'<span[^>]*class="[^"]*\bdetail-sketch\b[^"]*"[^>]*>([\s\S]*?)</span>', block)
            if m:
                info["vod_content"] = _clean(m.group(1))
            else:
                info["vod_content"] = txt.split("：", 1)[-1].strip()
    return info
def _lines(html):
    html = html or ""
    names = [_clean(x) for x in re.findall(
        r'<h3[^>]*class="[^"]*\btitle\b[^"]*"[^>]*>([\s\S]*?)</h3>', html)]
    names = [n for n in names if n and "推荐" not in n and "排行榜" not in n]
    uls = re.findall(
        r'<ul[^>]*class="[^"]*\bstui-content__playlist\b[^"]*"[^>]*>([\s\S]*?)</ul>', html)
    out = []
    for i, ul in enumerate(uls):
        eps, seen = [], set()
        for m in re.finditer(r'<a[^>]*href="([^"]+)"[^>]*>([\s\S]*?)</a>', ul):
            path = _play_path(m.group(1))
            if not path or path in seen:
                continue
            label = _clean(m.group(2)) or path.rsplit("-", 1)[-1].rstrip("/")
            seen.add(path)
            eps.append((label, path))
        if not eps:
            continue
        name = names[i] if i < len(names) and names[i] else ("线路%d" % (i + 1))
        out.append((name, eps))
    return out
def _pages(html):
    m = _RE_PAGES.search(html or "")
    return int(m.group(1)) if m else 0
def _gmul(a, b):
    r = 0
    for _ in range(8):
        if b & 1:
            r ^= a
        hi = a & 0x80
        a = (a << 1) & 0xFF
        if hi:
            a ^= 0x1B
        b >>= 1
    return r
def _aes_keys(key):
    w = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    rcon = 1
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            t = t[1:] + t[:1]
            t = [_SBOX[x] for x in t]
            t[0] ^= rcon
            rcon = _gmul(rcon, 2)
        w.append([w[i - 4][j] ^ t[j] for j in range(4)])
    return w
def _aes_dec_block(block, w):
    s = [block[i] ^ w[40 + i // 4][i % 4] for i in range(16)]
    for rnd in range(9, -1, -1):
        t = [0] * 16
        for r in range(4):
            for c in range(4):
                t[r + 4 * c] = s[r + 4 * ((c - r) % 4)]
        s = [_INV_SBOX[x] for x in t]
        s = [s[i] ^ w[4 * rnd + i // 4][i % 4] for i in range(16)]
        if rnd:
            t = [0] * 16
            for c in range(4):
                a0, a1, a2, a3 = s[4 * c:4 * c + 4]
                t[4 * c] = _gmul(a0, 14) ^ _gmul(a1, 11) ^ _gmul(a2, 13) ^ _gmul(a3, 9)
                t[4 * c + 1] = _gmul(a0, 9) ^ _gmul(a1, 14) ^ _gmul(a2, 11) ^ _gmul(a3, 13)
                t[4 * c + 2] = _gmul(a0, 13) ^ _gmul(a1, 9) ^ _gmul(a2, 14) ^ _gmul(a3, 11)
                t[4 * c + 3] = _gmul(a0, 11) ^ _gmul(a1, 13) ^ _gmul(a2, 9) ^ _gmul(a3, 14)
            s = t
    return s
def _aes_cbc(data, key, iv):
    w = _aes_keys(key)
    prev, out = list(iv), bytearray()
    for i in range(0, len(data) - len(data) % 16, 16):
        blk = list(data[i:i + 16])
        dec = _aes_dec_block(blk, w)
        out += bytes(x ^ y for x, y in zip(dec, prev))
        prev = blk
    if out:
        pad = out[-1]
        if 1 <= pad <= 16 and out[-pad:] == bytes([pad]) * pad:
            del out[-pad:]
    return bytes(out)
def _js_unescape(text):
    s = str(text or "")
    s = re.sub(r"%u([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), s)
    return re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), s)
def _jzplayer(enc):
    html = _text(JZPLAYER + "/index.php?type=dujiarb&url=" + quote(enc, safe=""),
                 timeout=15, referer=(_HOST or PIC_HOST) + "/")
    mu = re.search(r'"url"\s*:\s*"([^"]+)"', html)
    pr = pu = ""
    for tag in re.findall(r"<meta[^>]*>", html):
        im = re.search(r'id=["\']now_([^"\']+)', tag)
        if not im:
            continue
        if "viewport" in tag:
            pr = im.group(1)
        elif re.search(r'charset=["\']?utf-8', tag, re.I):
            pu = im.group(1)
    if not (mu and pr and pu):
        return ""
    pairs = sorted([(pu[i], pr[i]) for i in range(min(len(pr), len(pu)))],
                   key=lambda x: int(x[0]) if x[0].isdigit() else 99)
    code = "".join(x[1] for x in pairs)
    vk = hashlib.md5((code + SALT).encode()).hexdigest()
    try:
        return _aes_cbc(base64.b64decode(mu.group(1)), vk[16:].encode(), vk[:16].encode()).decode("utf-8", "replace")
    except Exception:
        return ""
def _wgart(video_url):
    page = _text(PROXY + "/?url=" + quote(video_url, safe=""), timeout=15)
    m = re.search(r'PARSE_TOKEN\s*=\s*["\']([^"\']+)', page)
    if not m:
        return ""
    api = (PROXY + "/wgart/api.php?action=try_json_api&video_url=%s&parse_token=%s"
           % (quote(video_url, safe=""), m.group(1)))
    js = _json(api, timeout=20)
    if isinstance(js, dict) and js.get("success") and isinstance(js.get("data"), dict):
        return str(js["data"].get("url") or "")
    return ""
def _probe(url):
    s = _session()
    if s is None or not url:
        return False
    try:
        r = s.get(url, headers={"User-Agent": UA}, timeout=8, verify=False, stream=True)
        try:
            chunk = b""
            for part in r.iter_content(64):
                chunk = part
                break
        finally:
            r.close()
        if r.status_code not in (200, 206) or not chunk:
            return False
        return chunk.lstrip()[:1] not in (b"<", b"{", b"[")
    except Exception:
        return False
def _resolve_play(path):
    key = "play:" + path
    hit = _cache_get(key)
    if hit is not None:
        return hit
    html = _get(path, timeout=15)
    if not html:
        return ""
    m = re.search(r"var\s+player_data\s*=\s*(\{[\s\S]*?\})\s*;?\s*</script>", html)
    if not m:
        return ""
    try:
        cfg = json.loads(m.group(1))
    except Exception:
        return ""
    url = str(cfg.get("url") or "").strip()
    if not url:
        return ""
    enc = str(cfg.get("encrypt") or "0")
    if enc == "1":
        url = _js_unescape(url)
    elif enc == "2":
        try:
            url = _js_unescape(base64.b64decode(url).decode("utf-8", "replace"))
        except Exception:
            return ""
    best = ""
    last = ""
    if re.match(r"(?i)^https?://", url):
        if "m3u8" in url.lower():
            last = url
            if _probe(url):
                best = url
        else:
            for _ in range(3):
                v = _wgart(url)
                if not v:
                    continue
                last = v
                if _probe(v):
                    best = v
                    break
    else:
        frm = str(cfg.get("from") or "").lower()
        order = (_jzplayer, _wgart) if frm == "dujiarb3" else (_wgart, _jzplayer)
        for fn in order:
            for _ in range(3):
                v = fn(url)
                if not v or "kqgfbs.com" in v:
                    continue
                last = v
                if _probe(v):
                    best = v
                    break
            if best:
                break
    best = best or last
    if best:
        _cache_put(key, best, 45)
    return best
def _play_result(url):
    h = {"User-Agent": UA, "Referer": ""}
    return {"parse": 0, "playUrl": "", "url": url,
            "header": json.dumps(h, ensure_ascii=False) if url else ""}
import os as _mos
import re as _mre
import json as _mjson
import time as _mtime
import base64 as _b64
import threading as _threading
import http.cookiejar as _hcj
import zlib as _zlib
import ssl as _ssl
import http.server as _hsrv
import socketserver as _ssrv
import urllib.request as _urq
import urllib.error as _urqerr
import urllib.parse as _urp
from concurrent.futures import ThreadPoolExecutor as _Pool
import requests as _requests
_pan_pc_ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "uc-cloud-drive/2.5.20 Chrome/100.0.4896.160 Electron/18.3.5.4-b478491100 "
              "Safari/537.36 Channel/pckk_other_ch")
_PAN_STATE = {}
def _pan_b64enc(obj):
    raw = _mjson.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return _b64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
def _pan_b64dec(s):
    try:
        pad = "=" * (-len(str(s)) % 4)
        raw = _b64.urlsafe_b64decode(str(s) + pad)
        return _mjson.loads(raw.decode("utf-8"))
    except Exception:
        return None
_pan_video_ext = ('.mp4', '.mkv', '.ts', '.iso', '.rmvb', '.avi', '.mov', '.mpeg', '.mpg',
                  '.wmv', '.3gp', '.asf', '.m4v', '.flv', '.vob', '.strm', '.tp', '.f4v',
                  '.webm', '.m2ts', '.ogv')
def _pan_is_video(name):
    return str(name or "").lower().endswith(_pan_video_ext)
_SBOX = [
    0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
    0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
    0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
    0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
    0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
    0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
    0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
    0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
    0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
    0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
    0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
    0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
    0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
    0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
    0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
    0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16,
]
_INV_SBOX = [0] * 256
for _i, _v in enumerate(_SBOX):
    _INV_SBOX[_v] = _i
_RCON = [0x01,0x02,0x04,0x08,0x10,0x20,0x40,0x80,0x1b,0x36,0x6c,0xd8,0xab,0x4d]
def _xtime(a):
    a <<= 1
    if a & 0x100:
        a = (a ^ 0x11b) & 0xFF
    return a
def _mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xtime(a)
        b >>= 1
    return r
def _expand_key(key):
    nk = len(key) // 4
    nr = nk + 6
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [_SBOX[x] for x in t]
            t[0] ^= _RCON[i // nk - 1]
        elif nk > 6 and i % nk == 4:
            t = [_SBOX[x] for x in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    return w, nr
def _encrypt_block(block, w, nr):
    s = [list(block[i::4]) for i in range(4)]
    for c in range(4):
        for r in range(4):
            s[r][c] ^= w[c][r]
    for rnd in range(1, nr + 1):
        for r in range(4):
            for c in range(4):
                s[r][c] = _SBOX[s[r][c]]
        for r in range(1, 4):
            s[r] = s[r][r:] + s[r][:r]
        if rnd != nr:
            for c in range(4):
                a = [s[r][c] for r in range(4)]
                s[0][c] = _mul(a[0],2) ^ _mul(a[1],3) ^ a[2] ^ a[3]
                s[1][c] = a[0] ^ _mul(a[1],2) ^ _mul(a[2],3) ^ a[3]
                s[2][c] = a[0] ^ a[1] ^ _mul(a[2],2) ^ _mul(a[3],3)
                s[3][c] = _mul(a[0],3) ^ a[1] ^ a[2] ^ _mul(a[3],2)
        for c in range(4):
            for r in range(4):
                s[r][c] ^= w[4 * rnd + c][r]
    out = bytearray(16)
    for c in range(4):
        for r in range(4):
            out[4 * c + r] = s[r][c]
    return bytes(out)
def _decrypt_block(block, w, nr):
    s = [list(block[i::4]) for i in range(4)]
    for c in range(4):
        for r in range(4):
            s[r][c] ^= w[4 * nr + c][r]
    for rnd in range(nr - 1, -1, -1):
        for r in range(1, 4):
            s[r] = s[r][-r:] + s[r][:-r]
        for r in range(4):
            for c in range(4):
                s[r][c] = _INV_SBOX[s[r][c]]
        for c in range(4):
            for r in range(4):
                s[r][c] ^= w[4 * rnd + c][r]
        if rnd:
            for c in range(4):
                a = [s[r][c] for r in range(4)]
                s[0][c] = _mul(a[0],14) ^ _mul(a[1],11) ^ _mul(a[2],13) ^ _mul(a[3],9)
                s[1][c] = _mul(a[0],9)  ^ _mul(a[1],14) ^ _mul(a[2],11) ^ _mul(a[3],13)
                s[2][c] = _mul(a[0],13) ^ _mul(a[1],9)  ^ _mul(a[2],14) ^ _mul(a[3],11)
                s[3][c] = _mul(a[0],11) ^ _mul(a[1],13) ^ _mul(a[2],9)  ^ _mul(a[3],14)
    out = bytearray(16)
    for c in range(4):
        for r in range(4):
            out[4 * c + r] = s[r][c]
    return bytes(out)
class _PanAES(object):
    MODE_ECB = 1
    MODE_CBC = 2
    def __init__(self, key, mode, iv=None):
        if isinstance(key, str):
            key = key.encode('utf-8')
        self.mode = mode
        self.iv = iv or b'\x00' * 16
        if isinstance(self.iv, str):
            self.iv = self.iv.encode('utf-8')
        self.w, self.nr = _expand_key(key)
    def encrypt(self, data):
        if isinstance(data, str):
            data = data.encode('utf-8')
        if self.mode == self.MODE_ECB:
            out = bytearray()
            for i in range(0, len(data), 16):
                out += _encrypt_block(data[i:i + 16], self.w, self.nr)
            return bytes(out)
        out = bytearray()
        prev = self.iv
        for i in range(0, len(data), 16):
            blk = bytes(a ^ b for a, b in zip(data[i:i + 16], prev))
            enc = _encrypt_block(blk, self.w, self.nr)
            out += enc
            prev = enc
        return bytes(out)
    def decrypt(self, data):
        if isinstance(data, str):
            data = data.encode('utf-8')
        if self.mode == self.MODE_ECB:
            out = bytearray()
            for i in range(0, len(data), 16):
                out += _decrypt_block(data[i:i + 16], self.w, self.nr)
            return bytes(out)
        out = bytearray()
        prev = self.iv
        for i in range(0, len(data), 16):
            blk = data[i:i + 16]
            dec = _decrypt_block(blk, self.w, self.nr)
            out += bytes(a ^ b for a, b in zip(dec, prev))
            prev = blk
        return bytes(out)
def _aes_ecb_hex(key, text):
    raw = text.encode("utf-8") if isinstance(text, str) else text
    n = 16 - len(raw) % 16
    raw = raw + bytes([n]) * n
    return _PanAES(key, _PanAES.MODE_ECB).encrypt(raw).hex().upper()
def _aes_cbc_enc_b64(key, iv, raw):
    n = 16 - len(raw) % 16
    raw = raw + bytes([n]) * n
    ct = _PanAES(key, _PanAES.MODE_CBC, iv).encrypt(raw)
    return _b64.b64encode(iv + ct).decode()
def _aes_cbc_dec_b64(key, text):
    blob = _b64.b64decode(text.strip())
    pt = _PanAES(key, _PanAES.MODE_CBC, blob[:16]).decrypt(blob[16:])
    n = pt[-1]
    if 1 <= n <= 16 and pt[-n:] == bytes([n]) * n:
        pt = pt[:-n]
    return pt.decode("utf-8", "replace")
class _PanUC:
    PC_API = "https://pc-api.uc.cn/1/clouddrive"
    SHARE_RE = _mre.compile(r"https?://drive\.uc\.cn/s/([0-9a-zA-Z]+)(?:\?pwd=(\w+))?")
    def __init__(self):
        self._tok = {}
    def _post_json(self, url, body, headers, timeout=20):
        hd = {"User-Agent": _pan_pc_ua, "Content-Type": "application/json; charset=utf-8"}
        if headers:
            hd.update(headers)
        r = _requests.post(url, json=body, headers=hd, timeout=timeout)
        r.encoding = "utf-8"
        return r.text
    def _token(self, pwd_id, code):
        if pwd_id in self._tok:
            return self._tok[pwd_id]
        url = "%s/share/sharepage/token?__t=%d" % (self.PC_API, int(_mtime.time() * 1000))
        txt = self._post_json(url, {"pwd_id": pwd_id, "passcode": code or ""},
                              {"Referer": "https://drive.uc.cn", "Cookie": ""})
        st = (_mjson.loads(txt).get("data") or {}).get("stoken", "")
        if st:
            self._tok[pwd_id] = st
        return st
    def _walk(self, pwd_id, st, pdir, out, depth, any_file=False, prefix=""):
        if depth > 12:
            return
        page = 1
        while True:
            url = ("%s/share/sharepage/detail?pr=UCBrowser&fr=pc&pwd_id=%s&stoken=%s"
                   "&pdir_fid=%s&force=0&_page=%d&_size=50&_sort=file_type:asc,file_name:asc"
                   % (self.PC_API, pwd_id, _urp.quote(st), pdir, page))
            try:
                r = _requests.get(url, headers={"User-Agent": _pan_pc_ua,
                                   "Referer": "https://drive.uc.cn"}, timeout=10)
                data = r.json()
            except Exception:
                return
            items = (data.get("data") or {}).get("list") or []
            if not items:
                return
            for it in items:
                if it.get("dir"):
                    _dn = str(it.get("file_name") or "")
                    self._walk(pwd_id, st, it.get("fid", "0"), out, depth + 1, any_file,
                               prefix + (_dn + "/" if _dn else ""))
                elif it.get("file") and (any_file or _pan_is_video(it.get("file_name"))):
                    out.append({"name": it.get("file_name", "未命名"), "size": it.get("size", 0),
                                "dir": prefix,
                                "ref": {"pwd_id": pwd_id, "stoken": st, "fid": it.get("fid", ""),
                                        "token": it.get("share_fid_token", "")}})
            if len(items) < 50:
                return
            page += 1
    def list_files(self, share_url, any_file=False):
        m = self.SHARE_RE.search(share_url or "")
        if not m:
            return {"ok": False, "msg": "不是 UC 网盘链接（drive.uc.cn）"}
        pwd_id, code = m.group(1), m.group(2) or ""
        try:
            st = self._token(pwd_id, code)
        except Exception as e:
            return {"ok": False, "msg": "分享校验失败：%s" % e}
        if not st:
            return {"ok": False, "msg": "分享已失效或提取码错误"}
        out = []
        self._walk(pwd_id, st, "0", out, 0, any_file)
        if not out:
            return {"ok": False, "msg": ("分享内没有文件" if any_file else "分享内没有可播放的视频")}
        return {"ok": True, "files": out}
    def resolve_file(self, ref):
        body = {"fids": [ref["fid"]], "fids_token": [ref["token"]], "pwd_id": ref["pwd_id"],
                "stoken": ref["stoken"], "speedup_session": ""}
        try:
            txt = self._post_json("%s/file/download?pr=UCBrowser&fr=wechat" % self.PC_API, body,
                                  {"User-Agent": _pan_pc_ua, "Accept-Encoding": "identity",
                                   "Referer": "https://drive.uc.cn"})
            arr = (_mjson.loads(txt).get("data") or [])
            dl = arr[0].get("download_url", "") if arr else ""
        except Exception as e:
            return {"ok": False, "msg": "直链获取失败：%s" % e}
        if not dl:
            return {"ok": False, "msg": "未取到下载直链（可能需登录）"}
        return {"ok": True, "url": dl,
                "header": {"User-Agent": _pan_pc_ua, "Accept-Encoding": "identity",
                           "Referer": dl + "\\"}}
class _PanQuark:
    PC_API = "https://drive-pc.quark.cn/1/clouddrive"
    SHARE_RE = _mre.compile(r"https?://pan\.quark\.cn/s/([0-9a-zA-Z]+)(?:\?pwd=(\w+))?")
    def __init__(self):
        self._tok = {}
        self.sess = _requests.Session()
        self.sess.trust_env = False
    def _headers(self):
        return {"Referer": "https://pan.quark.cn", "User-Agent": _pan_pc_ua}
    def _post_json(self, url, body, headers=None, timeout=20):
        hd = {"User-Agent": _pan_pc_ua, "Content-Type": "application/json; charset=utf-8"}
        if headers:
            hd.update(headers)
        r = self.sess.post(url, json=body, headers=hd, timeout=timeout)
        r.encoding = "utf-8"
        return r.text
    def _token(self, pwd_id, code):
        if pwd_id in self._tok:
            return self._tok[pwd_id]
        url = "%s/share/sharepage/token?__t=%d" % (self.PC_API, int(_mtime.time() * 1000))
        try:
            text = self._post_json(url, {"pwd_id": pwd_id, "passcode": code or ""}, self._headers())
            st = (_mjson.loads(text).get("data") or {}).get("stoken", "")
        except Exception:
            st = ""
        if st:
            self._tok[pwd_id] = st
        return st
    def _walk(self, pwd_id, st, pdir, out, depth, any_file=False, prefix=""):
        if depth > 12:
            return
        page = 1
        while True:
            url = ("%s/share/sharepage/detail?pr=ucpro&fr=pc&pwd_id=%s&stoken=%s"
                   "&pdir_fid=%s&force=0&_page=%d&_size=50&_sort=file_type:asc,file_name:asc"
                   % (self.PC_API, pwd_id, _urp.quote(st), pdir, page))
            try:
                r = self.sess.get(url, headers=self._headers(), timeout=10)
                data = r.json()
            except Exception:
                break
            items = (data.get("data") or {}).get("list") or []
            if not items:
                break
            for it in items:
                if it.get("dir"):
                    _dn = str(it.get("file_name") or "")
                    self._walk(pwd_id, st, it.get("fid", "0"), out, depth + 1, any_file,
                               prefix + (_dn + "/" if _dn else ""))
                elif it.get("file") and (any_file or it.get("category") in (1, 2)
                                         or _pan_is_video(it.get("file_name"))):
                    out.append({"name": it.get("file_name", "未命名"), "size": it.get("size", 0),
                                "dir": prefix,
                                "ref": {"pwd_id": pwd_id, "stoken": st, "fid": it.get("fid", ""),
                                        "token": it.get("share_fid_token", "")}})
            if len(items) < 50:
                break
            page += 1
    def list_files(self, share_url, any_file=False):
        m = self.SHARE_RE.search(share_url or "")
        if not m:
            return {"ok": False, "msg": "不是夸克网盘链接（pan.quark.cn）"}
        pwd_id, code = m.group(1), m.group(2) or ""
        st = self._token(pwd_id, code)
        if not st:
            return {"ok": False, "msg": "分享已失效或提取码错误"}
        out = []
        self._walk(pwd_id, st, "0", out, 0, any_file)
        if not out:
            return {"ok": False, "msg": ("分享内没有文件" if any_file else "分享内没有可播放的视频")}
        return {"ok": True, "files": out}
    def _download_info(self, pwd_id, fid, fid_token, stoken=""):
        body = {"fids": [fid], "fids_token": [fid_token], "pwd_id": pwd_id,
                "stoken": stoken or "", "speedup_session": ""}
        try:
            txt = self._post_json("%s/file/download?pr=pc&fr=wechat" % self.PC_API, body)
            arr = (_mjson.loads(txt).get("data") or [])
            if not arr:
                return {}
            it0 = arr[0]
            return {"url": it0.get("download_url", "") or "",
                    "size": int(it0.get("size") or 0),
                    "name": it0.get("file_name", "")}
        except Exception:
            return {}
    def resolve_file(self, ref):
        info = self._download_info(ref["pwd_id"], ref["fid"], ref["token"], ref.get("stoken", ""))
        dl = info.get("url", "")
        if not dl:
            return {"ok": False, "msg": "未取到下载直链（可能需登录）"}
        return {"ok": True, "url": dl, "size": info.get("size", 0),
                "header": {"User-Agent": _pan_pc_ua, "Accept-Encoding": "identity",
                            "Referer": "https://pan.quark.cn"}}
    def fresh_link(self, pwd_id, fid, fid_token=None):
        info = self._download_info(pwd_id, fid, fid_token or "") if fid_token else {}
        if not info.get("url"):
            try:
                stoken = self._token(pwd_id, "")
                if stoken:
                    entries = []
                    self._walk(pwd_id, stoken, "0", entries, 0)
                    for e in entries:
                        if e["ref"]["fid"] == fid:
                            info = self._download_info(pwd_id, fid, e["ref"]["token"], stoken)
                            break
            except Exception:
                info = {}
        dl = info.get("url", "") or ""
        if not dl:
            return "", {}, 0
        headers = {"User-Agent": _pan_pc_ua, "Accept-Encoding": "identity",
                   "Referer": "https://pan.quark.cn"}
        return dl, headers, int(info.get("size") or 0)
class _PanFeiji:
    SHARE_RE = _mre.compile(r"https?://share\.feijipan\.com/s/([A-Za-z0-9]+)")
    API = "https://api.feijipan.com/"
    KEY = b"dingHao-disk-app"
    _HEADERS = {
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"),
        "Accept": "application/json, text/plain, */*", "Accept-Language": "zh-CN,zh;q=0.9",
    }
    def __init__(self):
        self.sess = _requests.Session()
        self.sess.trust_env = False
    @staticmethod
    def _uuid():
        import random as _r
        import string as _s
        alpha = _s.ascii_letters + _s.digits + "-_"
        return "".join(_r.choice(alpha) for _ in range(20))
    def list_files(self, share_url, any_file=False):
        m = self.SHARE_RE.search(share_url or "")
        if not m:
            return {"ok": False, "msg": "不是小飞机网盘链接（share.feijipan.com）"}
        share_id = m.group(1)
        uuid_ = self._uuid()
        ts = _aes_ecb_hex(self.KEY, str(int(_mtime.time() * 1000)))
        p = {"devType": 6, "devModel": "Chrome", "uuid": uuid_, "extra": 2, "timestamp": ts,
             "shareId": share_id, "type": 0, "offset": 1, "limit": 110, "referer": ""}
        url = self.API + "ws/recommend/list?" + "&".join(
            "%s=%s" % (k, _urp.quote(str(v), safe="")) for k, v in p.items())
        h = dict(self._HEADERS)
        h["Referer"] = "https://share.feijipan.com/"
        h["Origin"] = "https://share.feijipan.com"
        try:
            data = self.sess.post(url, headers=h, timeout=20).json()
        except Exception as e:
            return {"ok": False, "msg": "列表请求失败：%s" % e}
        if not isinstance(data, dict) or str(data.get("status")) not in ("0", "None"):
            return {"ok": False, "msg": "分享已失效或参数有误"}
        files = []
        for grp in (data.get("list") or []):
            for f in (grp.get("fileList") or []):
                files.append({"name": f.get("fileName") or f.get("fileId"), "size": f.get("fileSize"),
                              "ref": {"fid": f.get("fileId"), "share_id": share_id, "uuid": uuid_}})
        if not files:
            return {"ok": False, "msg": "分享内没有文件"}
        return {"ok": True, "files": files}
    def resolve_file(self, ref):
        fid = ref["fid"]
        share_id = ref["share_id"]
        uuid_ = ref.get("uuid") or self._uuid()
        ms = int(_mtime.time() * 1000)
        params = {
            "downloadId": _aes_ecb_hex(self.KEY, "%s|" % fid),
            "enable": 1, "devType": 6, "uuid": uuid_,
            "timestamp": _aes_ecb_hex(self.KEY, str(ms)),
            "auth": _aes_ecb_hex(self.KEY, "%s|%s" % (fid, ms)),
            "shareId": share_id,
        }
        rurl = self.API + "ws/file/redirect?" + "&".join(
            "%s=%s" % (k, _urp.quote(str(v), safe="")) for k, v in params.items())
        rh = dict(self._HEADERS)
        rh["Referer"] = "https://share.feijipan.com/s/" + share_id
        try:
            r = self.sess.get(rurl, headers=rh, timeout=20, allow_redirects=False)
        except Exception as e:
            return {"ok": False, "msg": "直链获取失败：%s" % e}
        loc = (r.headers.get("Location") or r.headers.get("location") or "")
        if r.status_code in (301, 302, 303, 307, 308) and loc:
            return {"ok": True, "url": loc, "header": {"User-Agent": self._HEADERS["User-Agent"]}}
        return {"ok": False, "msg": "小飞机直链获取失败（分享可能已失效）"}
_LZ_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.39 "
          "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.39")
_LZ_BROWSER_HEADERS = {
    "User-Agent": _LZ_UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "same-origin", "Upgrade-Insecure-Requests": "1",
}
_LZ_ACW_BOX = [6,28,34,31,33,18,30,23,9,8,19,38,17,24,0,5,32,21,10,22,
                25,14,15,3,16,27,13,35,2,29,11,26,4,36,1,39,37,7,20,12]
_LZ_ACW_MASK = "3000176000856006061501533003690027800375"
_LZ_JAR = _hcj.CookieJar()
class _LzNoRedirect(_urq.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
def _lz_mk_opener(follow=True):
    ctx = _ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = _ssl.CERT_NONE
    ops = [_urq.HTTPSHandler(context=ctx), _urq.HTTPCookieProcessor(_LZ_JAR)]
    if not follow:
        ops.append(_LzNoRedirect)
    return _urq.build_opener(*ops)
_LZ_OPENER = _lz_mk_opener(True)
_LZ_OPENER_NR = _lz_mk_opener(False)
def _lz_req(url, headers=None, data=None, follow=True, timeout=20):
    h = dict(_LZ_BROWSER_HEADERS)
    if headers:
        h.update(headers)
    body = None
    if isinstance(data, dict):
        body = _urp.urlencode(data).encode()
        h["Content-Type"] = "application/x-www-form-urlencoded"
    elif isinstance(data, str):
        body = data.encode()
    req = _urq.Request(url, headers=h, data=body,
                       method="POST" if body is not None else "GET")
    op = _LZ_OPENER if follow else _LZ_OPENER_NR
    try:
        r = op.open(req, timeout=timeout)
        st, hh, bb = r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except _urqerr.HTTPError as e:
        st, hh, bb = e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()
    except Exception as e:
        return -1, {}, ("%s: %s" % (type(e).__name__, e)).encode()
    if bb[:2] == b"\x1f\x8b":
        try:
            bb = _zlib.decompressobj(31).decompress(bb)
        except Exception:
            pass
    return st, hh, bb
def _lz_acw(arg1):
    box = bytearray(len(arg1))
    for i, j in enumerate(_LZ_ACW_BOX):
        if len(box) > j:
            box[j] = ord(arg1[i])
    h1 = box.decode("latin-1")
    out = []
    for i in range(0, min(len(h1), len(_LZ_ACW_MASK)) - 1, 2):
        try:
            v1 = int(h1[i:i + 2], 16)
            v2 = int(_LZ_ACW_MASK[i:i + 2], 16)
        except ValueError:
            break
        out.append("%02x" % (v1 ^ v2))
    return "".join(out)
def _lz_get_html(url, referer=None, timeout=20):
    hdr = {"Referer": referer} if referer else {}
    st, h, b = _lz_req(url, hdr, follow=True, timeout=timeout)
    t = b.decode("utf-8", "replace")
    for _ in range(8):
        m = _mre.search(r"arg1='([0-9A-Z]+)'", t)
        if not m:
            break
        val = _lz_acw(m.group(1))
        dom = url.split("/")[2]
        ck = _hcj.Cookie(version=0, name="acw_sc__v2", value=val, port=None, port_specified=False,
                         domain=dom, domain_specified=True, domain_initial_dot=False, path="/",
                         path_specified=True, secure=False, expires=None, discard=False, comment=None,
                         comment_url=None, rest={"HttpOnly": None}, rfc2109=False)
        _LZ_JAR.set_cookie(ck)
        st, h, b = _lz_req(url, hdr, follow=True, timeout=timeout)
        t = b.decode("utf-8", "replace")
    return st, h, t
def _lz_first(t, pat, default=None):
    m = _mre.search(pat, t)
    return m.group(1) if m else default
def _lz_list_files(share_url, pwd=None, timeout=20):
    m = _mre.match(r"^(https?://[^/]+)/(.*)$", (share_url or "").strip())
    if not m:
        return False, {"err": "不是蓝奏云链接"}
    host = m.group(1)
    path = m.group(2).split("?", 1)[0].split("#", 1)[0].strip("/")
    st, h, t = _lz_get_html(host + "/" + path, referer=host + "/", timeout=timeout)
    info = {"host": host, "share_id": path, "files": []}
    if "取消分享" in t or "来晚啦" in t:
        info["err"] = "分享已失效"
        return False, info
    if "filemoreajax.php" in t or "pwdload" in t or "passwddiv" in t:
        vardefs = dict(_mre.findall(r"var\s+(\w+)\s*=\s*'([^']*)'", t))
        fid = _lz_first(t, r"file=(\d+)")
        uid = _lz_first(t, r"'uid'\s*:\s*'([^']*)'")
        puid = _lz_first(t, r"'puid'\s*:\s*'([^']*)'")
        tvar = _lz_first(t, r"'t'\s*:\s*(\w+)")
        kvar = _lz_first(t, r"'k'\s*:\s*(\w+)")
        ts = vardefs.get(tvar or "", "")
        k = vardefs.get(kvar or "", "")
        if not fid:
            info["err"] = "解析提取码页失败（fid 未找到）"
            return False, info
        if pwd is None:
            info["err"] = "该分享需要提取码"
            return False, info
        data = {"lx": 2, "fid": fid, "uid": uid or "", "puid": puid or "", "pg": 1, "rep": 0,
                "t": ts or "", "k": k or "", "up": 1, "ls": 1, "pwd": pwd}
        st2, h2, b2 = _lz_req("%s/filemoreajax.php?file=%s" % (host, fid),
                              {"Referer": host + "/" + path, "Origin": host,
                               "X-Requested-With": "XMLHttpRequest",
                               "Accept": "application/json, text/javascript, */*; q=0.01"},
                              data=data, timeout=timeout)
        try:
            j = _mjson.loads(b2.decode("utf-8", "replace"))
        except Exception:
            info["err"] = "filemoreajax 返回非 JSON"
            return False, info
        if str(j.get("zt")) == "3":
            info["err"] = "提取码不正确"
            return False, info
        if str(j.get("zt")) not in ("1", "6"):
            info["err"] = "filemoreajax zt=%s" % j.get("zt")
            return False, info
        for it in (j.get("text") or []):
            info["files"].append({"id": it.get("id"), "name": it.get("name_all"),
                                  "size": it.get("size"), "time": it.get("time")})
        if not info["files"]:
            info["err"] = "没有文件"
            return False, info
        return True, info
    if "<iframe" in t:
        ttl = _lz_first(t, r"<title>(.*?)</title>", "") or ""
        info["files"] = [{"id": path, "name": ttl.replace(" - 蓝奏云", "").strip(),
                           "size": "", "time": ""}]
        return True, info
    subs = _mre.findall(r'(?:folderlink|mbxfolder).+?href="/([^"]+)"', t)
    if subs:
        info["folder"] = True
        info["subs"] = subs
        return True, info
    info["err"] = "未识别的蓝奏页面结构"
    return False, info
def _lz_file_url(host, file_id, timeout=20):
    st, h, t = _lz_get_html("%s/%s" % (host, file_id), referer=host + "/", timeout=timeout)
    m = _mre.search(r'<iframe[^>]*src="([^"]+)"', t)
    if not m:
        return False, {"err": "文件页没有 iframe"}
    src = m.group(1)
    st2, h2, t2 = _lz_get_html(host + src, referer="%s/%s" % (host, file_id), timeout=timeout)
    ajaxdata = _lz_first(t2, r"var\s+ajaxdata\s*=\s*'([^']*)'")
    wp_sign = _lz_first(t2, r"var\s+wp_sign\s*=\s*'([^']*)'")
    kdns = _lz_first(t2, r"var\s+kdns\s*=\s*(\d+)", "0")
    d1 = _lz_first(t2, r"var\s+domain1\s*=\s*'([^']*)'")
    d2 = _lz_first(t2, r"var\s+domain2\s*=\s*'([^']*)'")
    if not ajaxdata or not wp_sign:
        return False, {"err": "iframe 页参数缺失"}
    if not d1 and not d2:
        mx = _mre.search(r"url\s*:\s*'(/ajaxfiles\.php\?file=\d+)'", t2)
        if mx:
            d1 = host + mx.group(1)
    last_err = None
    for dom_ajax in [x for x in (d1, d2) if x]:
        data = {"action": "downprocess", "websignkey": ajaxdata, "signs": ajaxdata,
                "sign": wp_sign, "websign": "", "kd": kdns, "ves": 1}
        st3, h3, b3 = _lz_req(dom_ajax, {"Referer": "%s/%s" % (host, file_id), "Origin": host,
                              "X-Requested-With": "XMLHttpRequest",
                              "Accept": "application/json, text/javascript, */*; q=0.01"},
                              data=data, timeout=timeout)
        try:
            j = _mjson.loads(b3.decode("utf-8", "replace"))
        except Exception:
            last_err = b3[:160].decode("utf-8", "replace")
            continue
        if str(j.get("zt")) != "1":
            last_err = _mjson.dumps(j, ensure_ascii=False)[:200]
            continue
        dom = j.get("dom") or ""
        url = j.get("url") or ""
        dl = "%s/file/%s" % (dom.rstrip("/"), url.lstrip("/"))
        dl_headers = {"Referer": "%s/%s" % (host, file_id), "Accept-Language": "zh-CN,zh;q=0.9"}
        st4, h4, b4 = _lz_req(dl, dl_headers, follow=False, timeout=timeout)
        for _ in range(8):
            mm = _mre.search(r"arg1='([0-9A-Z]+)'", b4.decode("utf-8", "replace"))
            if not mm:
                break
            val = _lz_acw(mm.group(1))
            dhost = dl.split("/")[2]
            ck = _hcj.Cookie(version=0, name="acw_sc__v2", value=val, port=None, port_specified=False,
                             domain=dhost, domain_specified=True, domain_initial_dot=False, path="/",
                             path_specified=True, secure=False, expires=None, discard=False, comment=None,
                             comment_url=None, rest={"HttpOnly": None}, rfc2109=False)
            _LZ_JAR.set_cookie(ck)
            st4, h4, b4 = _lz_req(dl, dl_headers, follow=False, timeout=timeout)
        loc = h4.get("location", "")
        if loc:
            return True, {"url": loc}
        t4 = b4.decode("utf-8", "replace")
        if "down_r" in t4 and "ajax.php" in t4:
            mf = _mre.search(r"'file'\s*:\s*'([^']+)'", t4)
            msig = _mre.search(r"'sign'\s*:\s*'([^']+)'", t4)
            mel = _mre.search(r"down_r\((\d+)\)", t4)
            if mf and msig:
                aurl = dl.split("?")[0].rstrip("/") + "/ajax.php"
                st5, h5, b5 = _lz_req(aurl, {"Referer": dl, "X-Requested-With": "XMLHttpRequest"},
                                       data={"file": mf.group(1),
                                             "el": mel.group(1) if mel else "2",
                                             "sign": msig.group(1)}, timeout=timeout)
                try:
                    j3 = _mjson.loads(b5.decode("utf-8", "replace"))
                except Exception:
                    j3 = {}
                if str(j3.get("zt")) == "1" and j3.get("url"):
                    return True, {"url": j3["url"]}
                last_err = "验证页 ajax 失败"
                continue
        try:
            j2 = _mjson.loads(t4)
        except Exception:
            j2 = {}
        if isinstance(j2, dict) and j2.get("url"):
            return True, {"url": j2["url"]}
        last_err = "download page http=%s" % st4
    return False, {"err": last_err or "全部域名失败"}
class _PanLanzou:
    SHARE_RE = _mre.compile(r"https?://([a-z0-9.\-]*lanzou[a-z]*\.(?:com|net|org|cn))/([^/\s\"'<>]+)")
    def list_files(self, share_url, any_file=False):
        code = None
        m = _mre.search(r"[?&]pwd=([A-Za-z0-9]+)", share_url or "")
        if m:
            code = m.group(1)
        ok, info = _lz_list_files(share_url, pwd=code)
        if not ok:
            return {"ok": False, "msg": info.get("err") or "蓝奏分享解析失败"}
        files = [{"name": f.get("name") or f["id"], "size": f.get("size"),
                   "ref": {"host": info["host"], "fid": f["id"]}} for f in info["files"]]
        return {"ok": True, "files": files}
    def resolve_file(self, ref):
        ok, u = _lz_file_url(ref["host"], ref["fid"])
        if ok and u.get("url"):
            return {"ok": True, "url": u["url"], "header": {"User-Agent": _LZ_UA}}
        return {"ok": False, "msg": u.get("err") or "蓝奏直链获取失败"}
class _PanYidong:
    SHARE_RE = _mre.compile(r"yun\.139\.com/shareweb/#?/?w?/i/([A-Za-z0-9]+)")
    BASE = "https://share-kd-njs.yun.139.com/yun-share"
    KEY = b"PVGDwmcvfs1uV3d1"
    _HEADERS = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0",
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json;charset=UTF-8",
        "X-Deviceinfo": ("||9|12.27.0|firefox|140.0|12b780037221ab547c682223327dc9cd"
                         "||linux unknow|1920X526|zh-CN|||"),
        "hcy-cool-flag": "1", "CMS-DEVICE": "default", "x-m4c-caller": "PC",
        "X-Yun-Api-Version": "v1", "Origin": "https://yun.139.com",
        "Referer": "https://yun.139.com/",
    }
    def __init__(self):
        self.sess = _requests.Session()
        self.sess.trust_env = False
    def _post(self, path, payload, timeout=25):
        raw = _mjson.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        iv = _mos.urandom(16)
        body = _aes_cbc_enc_b64(self.KEY, iv, raw).encode()
        last = None
        for _ in range(3):
            try:
                r = self.sess.post(self.BASE + path, data=body, headers=self._HEADERS, timeout=timeout)
                txt = getattr(r, "text", "") or ""
                return True, _mjson.loads(_aes_cbc_dec_b64(self.KEY, txt))
            except Exception as e:
                last = e
        return False, {"raw": "%s: %s" % (type(last).__name__, last)}
    @staticmethod
    def _ok(d):
        return isinstance(d, dict) and str(d.get("resultCode")) == "0"
    def _list(self, link_id, p_ca_id="", passwd=""):
        req = {"account": "", "linkID": link_id, "pCaID": p_ca_id or "root"}
        if passwd:
            req["passwd"] = passwd
        return self._post("/richlifeApp/devapp/IOutLink/getOutLinkInfoV6",
                           {"getOutLinkInfoReq": req})
    def _content(self, link_id, content_id):
        return self._post("/richlifeApp/devapp/IOutLink/getContentInfoFromOutLink",
                           {"getContentInfoFromOutLinkReq": {"account": "", "linkID": link_id,
                                                             "contentId": content_id}})
    def list_files(self, share_url, any_file=False):
        m = self.SHARE_RE.search(share_url or "")
        if not m:
            return {"ok": False, "msg": "不是移动云盘链接（yun.139.com）"}
        link_id = m.group(1)
        code = None
        mp = _mre.search(r"[?&]pwd=([A-Za-z0-9]+)", share_url or "")
        if mp:
            code = mp.group(1)
        files, frontier, depth = [], [""], 4
        for _ in range(depth):
            nxt = []
            for pid in frontier:
                ok, d = self._list(link_id, pid, passwd=code or "")
                if not ok or not self._ok(d):
                    continue
                data = d.get("data") or {}
                files += data.get("coLst") or []
                nxt += [c.get("caID") for c in (data.get("caLst") or [])[:3] if c.get("caID")]
            if not nxt:
                break
            frontier = nxt[:8]
        if not files:
            return {"ok": False, "msg": "分享内没有可播放的视频"}
        out = [{"name": f.get("coName") or f.get("coID"), "size": f.get("coSize"),
                "ref": {"link_id": link_id, "coID": f.get("coID")}} for f in files]
        return {"ok": True, "files": out}
    def resolve_file(self, ref):
        ok, d = self._content(ref["link_id"], ref["coID"])
        if not ok or not self._ok(d):
            return {"ok": False, "msg": "移动云盘直链获取失败（分享可能已失效）"}
        ci = (d.get("data") or {}).get("contentInfo") or {}
        url = ci.get("presentHURL") or ci.get("presentURL") or ci.get("presentLURL")
        if not url:
            return {"ok": False, "msg": "未返回播放地址（可能非视频或需登录）"}
        return {"ok": True, "url": url, "header": {"User-Agent": self._HEADERS["User-Agent"]}}
class _PanRangeProxy:
    _inst = None
    @classmethod
    def instance(cls):
        if cls._inst is None:
            cls._inst = cls()
        return cls._inst
    def __init__(self):
        self._srv = None
        self._port = 0
        self._items = {}
        self._seq = 0
        self._lock = _threading.Lock()
        self.thread = 96
        self.block = 65536
        self.readahead = 8
        self.hedge_after = 1.5
        self.max_rescue = 4
        self.cache = 64 * 1024 * 1024
        self._proxy_ok_at = 0
    def _ensure_server(self):
        if self._srv is not None:
            return True
        try:
            outer = self
            class _H(_hsrv.BaseHTTPRequestHandler):
                protocol_version = "HTTP/1.1"
                def log_message(self, *a):
                    pass
                def do_GET(self):
                    outer._handle(self)
                def do_HEAD(self):
                    self.do_GET()
            class _S(_ssrv.ThreadingMixIn, _hsrv.HTTPServer):
                daemon_threads = True
                allow_reuse_address = True
            self._srv = _S(("127.0.0.1", 0), _H)
            self._port = self._srv.server_address[1]
            _threading.Thread(target=self._srv.serve_forever, kwargs={"poll_interval": 0.3},
                               daemon=True).start()
            return True
        except Exception:
            self._srv = None
            return False
    def base_url(self):
        return "http://127.0.0.1:%d" % self._port
    def register(self, url, headers=None, size=0, refresh=None):
        if not url or not self._ensure_server():
            return ""
        with self._lock:
            self._seq += 1
            sid = "%08x" % ((self._seq * 2654435761) & 0xFFFFFFFF)
            self._items[sid] = {"url": url, "headers": dict(headers or {}),
                                "size": int(size or 0), "refresh": refresh}
            if len(self._items) > 96:
                for k in list(self._items.keys())[:48]:
                    self._items.pop(k, None)
        return sid
    def proxy_alive(self, sid, timeout=5):
        if _mtime.time() - self._proxy_ok_at < 300:
            return True
        try:
            s = _requests.Session(); s.trust_env = False
            r = s.get("%s/probe/%s" % (self.base_url(), sid), timeout=timeout, stream=True)
            ok = r.status_code == 200
            try: r.close()
            except Exception: pass
            if ok:
                self._proxy_ok_at = _mtime.time()
            return ok
        except Exception:
            return False
    def _total_size(self, it):
        if it.get("size"):
            return it["size"]
        try:
            h = dict(it["headers"]); h["Range"] = "bytes=0-0"
            _s = _requests.Session()
            try:
                _s.trust_env = False
            except Exception:
                pass
            r = _s.get(it["url"], headers=h, stream=True, timeout=(6, 9),
                       proxies={"http": None, "https": None})
            m = _mre.search(r"/(\d+)\s*$", r.headers.get("Content-Range") or "")
            if m:
                it["size"] = int(m.group(1))
            r.close()
        except Exception:
            pass
        return it.get("size") or 0
    @staticmethod
    def _parse_range(hdr, total):
        start, end = 0, (total - 1 if total else 0)
        if hdr:
            m = _mre.search(r"bytes=(\d*)-(\d*)", hdr)
            if m:
                s, e = m.group(1), m.group(2)
                if s == "" and e:
                    n = int(e); start = max(0, total - n); end = total - 1
                else:
                    start = int(s or 0); end = int(e) if e else (total - 1 if total else start)
        if total and end >= total:
            end = total - 1
        if end < start:
            end = start
        return start, end
    def _maybe_refresh(self, it):
        if not it.get("refresh"):
            return False
        lock = it.setdefault("_rlock", _threading.Lock())
        with lock:
            if _mtime.time() - it.get("_refreshed_at", 0) < 15:
                return bool(it.get("url"))
            it["_refreshed_at"] = _mtime.time()
            try:
                url, headers = it["refresh"]() or ("", {})
                if url:
                    it["url"] = url; it["headers"] = dict(headers or {})
                    return True
            except Exception:
                pass
            return False
    def _fetch_raw(self, it, start, end):
        sess = _requests.Session()
        try:
            sess.trust_env = False
        except Exception:
            pass
        try:
            h = dict(it["headers"]); h["Range"] = "bytes=%d-%d" % (start, end)
            r = sess.get(it["url"], headers=h, stream=True, timeout=(4, 6))
            if r.status_code != 206:
                r.close(); return b""
            buf = r.raw.read(end - start + 1, decode_content=False)
            r.close(); return buf or b""
        except Exception:
            return b""
        finally:
            try:
                sess.close()
            except Exception:
                pass
    def _sniff(self, it):
        if "_sniffed" in it:
            return
        it["_sniffed"] = True
        head = b""
        try:
            head = self._fetch_raw(it, 0, 511) or b""
        except Exception:
            pass
        it["shift"], it["ctype"] = self._sniff_head(head, it.get("url") or "")
    @staticmethod
    def _sniff_head(head, url):
        shift, ctype = 0, ""
        if head:
            i = head.find(b"\x1a\x45\xdf\xa3", 0, 48)
            j = head.find(b"ftyp", 0, 48)
            if j >= 4 and not (8 <= int.from_bytes(head[j - 4:j], "big") <= 64):
                j = -1
            if i >= 0 and (j < 4 or i <= j - 4):
                shift, ctype = i, "video/x-matroska"
            elif j >= 4:
                shift = j - 4
                ctype = "video/quicktime" if head[j + 4:j + 6] == b"qt" else "video/mp4"
            elif head[:3] == b"FLV":
                ctype = "video/x-flv"
            elif len(head) >= 377 and head[0] == 0x47 and head[188] == 0x47 and head[376] == 0x47:
                ctype = "video/mp2t"
            elif head[:3] == b"ID3" or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
                ctype = "audio/mpeg"
        if not ctype:
            ctype = _PanRangeProxy._ext_mime(url)
        return shift, ctype
    @staticmethod
    def _ext_mime(url):
        ext = os.path.splitext((url or "").split("?")[0].lower())[1]
        return {".mp4": "video/mp4", ".mkv": "video/x-matroska", ".flv": "video/x-flv",
                ".ts": "video/mp2t", ".m3u8": "application/vnd.apple.mpegurl",
                ".avi": "video/x-msvideo", ".mov": "video/quicktime"}.get(ext, "video/mp4")
    def _fetch_block(self, sess, it, start, end):
        want = end - start + 1
        sh = int(it.get("shift") or 0)
        expected = start + sh
        for attempt in range(3):
            try:
                h = dict(it["headers"]); h["Range"] = "bytes=%d-%d" % (expected, end + sh)
                r = sess.get(it["url"], headers=h, stream=True, timeout=(10, 30))
                if r.status_code in (429, 503):
                    try:
                        ra = int(r.headers.get("Retry-After") or 0)
                    except Exception:
                        ra = 0
                    r.close()
                    _mtime.sleep(min(5.0, max(0.5 * (attempt + 1), ra)))
                    continue
                if r.status_code != 206:
                    r.close()
                    if r.status_code in (401, 403, 410, 412) and self._maybe_refresh(it):
                        continue
                    return b""
                cr = r.headers.get("Content-Range") or ""
                if not _mre.match(r"bytes\s+%d-" % expected, cr):
                    r.close(); return b""
                buf, got = [], 0
                for c in r.iter_content(65536):
                    if not c:
                        continue
                    buf.append(c); got += len(c)
                    if got >= want:
                        break
                r.close()
                if got >= want:
                    return b"".join(buf)[:want]
            except Exception:
                pass
        return b""
    @staticmethod
    def _cache_get(it, idx):
        lock = it.setdefault("_cache_lock", _threading.Lock())
        cache = it.setdefault("_cache", {})
        with lock:
            data = cache.get(idx)
            if data is not None:
                cache.pop(idx, None)
                cache[idx] = data
            return data
    def _cache_put(self, it, idx, data):
        if not data or idx < int(it.get("_played_upto") or 0):
            return
        lock = it.setdefault("_cache_lock", _threading.Lock())
        cache = it.setdefault("_cache", {})
        limit = int(getattr(self, "cache", 64 * 1024 * 1024) or 0)
        if limit < len(data):
            return
        with lock:
            if idx in cache:
                return
            cache[idx] = data
            it["_cache_bytes"] = int(it.get("_cache_bytes") or 0) + len(data)
            while it["_cache_bytes"] > limit and len(cache) > 1:
                oldest = next(iter(cache))
                old = cache.pop(oldest)
                it["_cache_bytes"] -= len(old)
    @staticmethod
    def _cache_drop(it, idx):
        lock = it.setdefault("_cache_lock", _threading.Lock())
        cache = it.setdefault("_cache", {})
        with lock:
            data = cache.pop(idx, None)
            if data is not None:
                it["_cache_bytes"] = max(0, int(it.get("_cache_bytes") or 0) - len(data))
                it["_played_upto"] = max(int(it.get("_played_upto") or 0), idx + 1)
    def _pump(self, it, wfile, start, end):
        W = max(1, min(int(self.thread or 96), 128))
        B = max(32768, int(self.block or 65536))
        prefetch = W * max(1, min(8, int(getattr(self, "readahead", 8) or 8)))
        hedge_after = max(0.8, float(getattr(self, "hedge_after", 1.5) or 1.5))
        max_rescue = max(1, min(8, int(getattr(self, "max_rescue", 4) or 4)))
        logical_total = max(0, self._total_size(it))
        first_block = start // B
        last_block = end // B
        nblocks = last_block - first_block + 1
        if nblocks <= 0 or logical_total <= 0:
            return
        cond = _threading.Condition()
        done = {}
        active = {}
        state = {"next": 0, "claim": 0, "stop": False, "client_gone": False,
                 "rescues": 0, "cond": cond}
        pump_lock = it.setdefault("_cache_lock", _threading.Lock())
        with pump_lock:
            previous = it.get("_pump_state")
            it["_pump_state"] = state
            played_upto = int(it.get("_played_upto") or 0)
            it["_played_upto"] = first_block if first_block < played_upto else played_upto
            cache = it.setdefault("_cache", {})
            for old_idx in [k for k in cache if k < it["_played_upto"]]:
                old = cache.pop(old_idx)
                it["_cache_bytes"] = max(0, int(it.get("_cache_bytes") or 0) - len(old))
        if previous is not None:
            with previous["cond"]:
                previous["stop"] = True
                previous["cond"].notify_all()
        def claim_task():
            now = _mtime.monotonic()
            while state["claim"] < nblocks and state["claim"] < state["next"] + prefetch:
                idx = state["claim"]
                state["claim"] += 1
                if self._cache_get(it, first_block + idx) is not None:
                    done[idx] = True
                    continue
                active[idx] = {"running": 1, "started": now, "retried": False}
                return idx, False
            if state["rescues"] < max_rescue:
                candidates = [idx for idx, meta in active.items()
                              if idx >= state["next"] and idx not in done
                              and not meta["retried"]
                              and now - meta["started"] >= hedge_after]
                if candidates:
                    idx = min(candidates)
                    meta = active[idx]
                    meta["retried"] = True
                    meta["running"] += 1
                    state["rescues"] += 1
                    return idx, True
            return None
        def worker():
            sess = None
            try:
                sess = _requests.Session()
                sess.trust_env = False
            except Exception:
                sess = None
            try:
                while True:
                    task = None
                    with cond:
                        while not state["stop"]:
                            task = claim_task()
                            if task is not None:
                                break
                            if not active and (state["claim"] >= nblocks or
                                               (state["client_gone"] and
                                                state["claim"] >= state["next"] + prefetch)):
                                return
                            cond.wait(0.2)
                        if state["stop"] or task is None:
                            return
                    idx, rescued = task
                    global_idx = first_block + idx
                    s = global_idx * B
                    e = min(logical_total - 1, s + B - 1)
                    data = self._fetch_block(sess, it, s, e) if sess is not None else b""
                    if data:
                        self._cache_put(it, global_idx, data)
                    with cond:
                        if rescued:
                            state["rescues"] = max(0, state["rescues"] - 1)
                        meta = active.get(idx)
                        if meta is not None:
                            meta["running"] = max(0, meta["running"] - 1)
                        if idx not in done:
                            if data:
                                done[idx] = True
                                active.pop(idx, None)
                            elif meta is not None and meta["running"] <= 0:
                                done[idx] = False
                                active.pop(idx, None)
                        cond.notify_all()
            finally:
                try:
                    if sess is not None:
                        sess.close()
                except Exception:
                    pass
        for _ in range(min(W, nblocks)):
            _threading.Thread(target=worker, daemon=True).start()
        try:
            while True:
                data = None
                with cond:
                    while state["next"] < nblocks and not state["stop"]:
                        data = self._cache_get(it, first_block + state["next"])
                        if data is not None or state["next"] in done:
                            break
                        cond.wait(0.3)
                    if state["stop"] or state["next"] >= nblocks:
                        break
                    idx = state["next"]
                    if data is None:
                        break
                    state["next"] = idx + 1
                    cond.notify_all()
                global_idx = first_block + idx
                block_start = global_idx * B
                out_start = max(start, block_start)
                out_end = min(end, block_start + len(data) - 1)
                if out_end < out_start:
                    break
                wfile.write(data[out_start - block_start:out_end - block_start + 1])
                wfile.flush()
                self._cache_drop(it, global_idx)
        except Exception:
            pass
        finally:
            with cond:
                if state["next"] >= nblocks:
                    state["stop"] = True
                else:
                    state["client_gone"] = True
                cond.notify_all()
    def _handle(self, handler):
        try:
            parts = handler.path.split("?")[0].strip("/").split("/")
            if len(parts) != 2:
                handler.send_response(404); handler.end_headers(); return
            mode, sid = parts
            with self._lock:
                it = self._items.get(sid)
            if mode == "probe":
                body = b""
                if it:
                    sess = _requests.Session(); sess.trust_env = False
                    body = self._fetch_block(sess, it, 0, 255)
                    try: sess.close()
                    except Exception: pass
                handler.send_response(200 if body else 502 if it else 404)
                handler.send_header("Content-Type", "application/octet-stream")
                handler.send_header("Content-Length", str(len(body)))
                handler.end_headers()
                if body:
                    handler.wfile.write(body)
                return
            if mode != "s":
                handler.send_response(404); handler.end_headers(); return
            if not it:
                handler.send_response(404); handler.end_headers(); return
            self._sniff(it)
            total = self._total_size(it) - int(it.get("shift") or 0)
            if total <= 0:
                handler.send_response(502); handler.send_header("Content-Length", "0")
                handler.end_headers(); return
            start, end = self._parse_range(handler.headers.get("Range"), total)
            length = end - start + 1
            has_range = bool(handler.headers.get("Range"))
            handler.send_response(206 if has_range else 200)
            handler.send_header("Content-Type", it.get("ctype") or "video/mp4")
            handler.send_header("Accept-Ranges", "bytes")
            handler.send_header("Content-Length", str(length))
            if has_range:
                handler.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, total))
            handler.end_headers()
            self._pump(it, handler.wfile, start, end)
        except Exception:
            try:
                handler.send_response(500); handler.end_headers()
            except Exception:
                pass
_ENGINES = {}
def _register():
    global _ENGINES
    _ENGINES = {"UC": _PanUC(), "夸克": _PanQuark(), "小飞机": _PanFeiji(),
                "蓝奏": _PanLanzou(), "移动云盘": _PanYidong()}
_register()
def pan_list(kind, share_url, any_file=False):
    eng = _ENGINES.get(kind)
    if eng is None:
        return {"ok": False, "msg": "未知网盘类型：%s" % kind}
    try:
        try:
            return eng.list_files(share_url, any_file)
        except TypeError:
            return eng.list_files(share_url)
    except Exception as e:
        return {"ok": False, "msg": "解析异常：%s: %s" % (type(e).__name__, e)}
def pan_resolve_file(kind, ref):
    eng = _ENGINES.get(kind)
    if eng is None:
        return {"ok": False, "msg": "未知网盘类型：%s" % kind}
    try:
        return eng.resolve_file(ref)
    except Exception as e:
        return {"ok": False, "msg": "解析异常：%s: %s" % (type(e).__name__, e)}
def _with_iso_format(res):
    res = dict(res)
    fname = str(res.get("name") or "")
    if _mre.search(r"\.iso(?:$|[?#])", fname, _mre.I):
        res["format"] = "video/x-iso"
    return res
def pan_play(kind, res, ref=None):
    if not res or not res.get("ok"):
        return res
    res = _with_iso_format(res)
    url = res.get("url") or ""
    header = res.get("header") or {}
    if kind not in ("夸克", "UC") or not url:
        return res
    try:
        proxy = _PanRangeProxy.instance()
        size = int(res.get("size") or 0)
        refresh = None
        if ref:
            eng = _ENGINES.get(kind)
            if kind == "夸克":
                def _refresh(eng=eng, ref=ref):
                    try:
                        dl, h, _sz = eng.fresh_link(ref["pwd_id"], ref["fid"], ref["token"])
                        return (dl, h) if dl else ("", {})
                    except Exception:
                        return "", {}
            else:
                def _refresh(eng=eng, ref=ref):
                    try:
                        g = eng.resolve_file(ref)
                        return (g.get("url"), g.get("header") or {}) if g.get("ok") else ("", {})
                    except Exception:
                        return "", {}
            refresh = _refresh
        sid = proxy.register(url, header, size=size, refresh=refresh)
        if sid and proxy.proxy_alive(sid):
            res = dict(res)
            res["url"] = proxy.base_url() + "/s/" + sid
            res["header"] = {"User-Agent": _pan_pc_ua}
            res["proxy"] = True
    except Exception:
        pass
    return res
_YP_BASE = "https://www.yingpanshe.com/api"
_YP_PROVIDER_MAP = {
    "quark": "夸克",
    "uc": "UC",
}
_YP_KIND_TO_PROVIDER = {v: k for k, v in _YP_PROVIDER_MAP.items()}
def _yp_search_stream(keyword, want_kind=None, limit=30):
    kw = str(keyword or "").strip()
    if not kw:
        return {"ok": False, "msg": "请输入要搜索的资源名称"}
    items = {}
    net_fail = False
    resp = None
    try:
        api = "%s/search/stream?q=%s" % (_YP_BASE, _urp.quote(kw))
        pv = _YP_KIND_TO_PROVIDER.get(want_kind) if want_kind else None
        if pv:
            api += "&provider=" + _urp.quote(pv)
        headers = {
            "User-Agent": _pan_pc_ua,
            "Accept": "text/event-stream",
            "Referer": "https://www.yingpanshe.com/search",
        }
        resp = _requests.get(api, headers=headers, timeout=12, stream=True)
        event = None
        for raw_line in resp.iter_lines(decode_unicode=True):
            if raw_line is None:
                continue
            line = raw_line.strip()
            if line.startswith("event:"):
                event = line[6:].strip()
                if event == "complete":
                    break
                continue
            if event != "items" or not line.startswith("data:"):
                continue
            try:
                chunk = _mjson.loads(line[5:].strip())
            except Exception:
                continue
            for it in (chunk.get("items") or []):
                if not isinstance(it, dict):
                    continue
                if str(it.get("health_status") or "").upper() == "INVALID":
                    continue
                pid = str(it.get("provider") or "").lower()
                kind = _YP_PROVIDER_MAP.get(pid)
                if kind is None:
                    continue
                if want_kind and kind != want_kind:
                    continue
                rid = str(it.get("id") or "").strip()
                if not rid:
                    continue
                note = str(it.get("note") or it.get("title") or "").strip()
                name = note.split("\n")[0][:40] or "未命名资源"
                items[rid] = {
                    "kind": kind, "name": name, "note": note,
                    "yp_id": rid, "yp_provider": pid, "url": "",
                }
    except Exception:
        net_fail = True
    finally:
        try:
            if resp is not None:
                resp.close()
        except Exception:
            pass
    out = list(items.values())[:limit]
    if out:
        return {"ok": True, "items": out}
    return {"ok": False, "neterr": net_fail,
            "msg": "影盘社暂未返回可用结果，换个关键词试试" if not net_fail
            else "搜索源暂时连不上，请检查网络后重试"}
def _yp_deliver_link(yp_id, max_round=6):
    rid = str(yp_id or "").strip()
    if not rid:
        return {"ok": False, "msg": "资源标识缺失"}
    headers = {
        "User-Agent": _pan_pc_ua,
        "Referer": "https://www.yingpanshe.com/search",
    }
    def _failed(d):
        return {"ok": False,
                "msg": str(d.get("error_message") or "该资源已失效，请换一条试试")}
    data = {}
    post_ok = False
    for _attempt in range(3):
        try:
            r = _requests.post(
                "%s/resources/%s/delivery" % (_YP_BASE, _urp.quote(rid, safe="")),
                headers=headers, timeout=10, data=b"")
            if r.status_code in (429, 502, 503, 504):
                _mtime.sleep(1.2)
                continue
            data = (_mjson.loads(r.text) or {}).get("data") or {}
            post_ok = True
            break
        except Exception:
            _mtime.sleep(1.2)
    if not post_ok:
        return {"ok": False, "msg": "连接搜索源失败，请重试"}
    if not data:
        return {"ok": False, "msg": "资源不存在或已失效"}
    if data.get("status") == "READY" and data.get("url"):
        return {"ok": True, "url": str(data["url"]).strip()}
    if data.get("status") in ("FAILED", "EXPIRED"):
        return _failed(data)
    did = data.get("id")
    if not did:
        return {"ok": False, "msg": "资源准备失败，请换一条试试"}
    for _ in range(max_round):
        _mtime.sleep(1.5)
        try:
            r2 = _requests.get("%s/deliveries/%s" % (_YP_BASE, _urp.quote(did, safe="")),
                              headers=headers, timeout=10)
            d2 = (_mjson.loads(r2.text) or {}).get("data") or {}
        except Exception:
            continue
        if d2.get("status") == "READY" and d2.get("url"):
            return {"ok": True, "url": str(d2["url"]).strip()}
        if d2.get("status") in ("FAILED", "EXPIRED"):
            return _failed(d2)
    return {"ok": False, "msg": "资源准备超时，请换一条试试"}
_PAN_SEARCH_SITES = [
    "https://pan.ailinux.de",
]
_PAN_SEARCH_TYPE_MAP = {
    "quark": "夸克",
    "uc": "UC",
    "feiji": "小飞机",
    "feijipan": "小飞机",
    "lanzou": "蓝奏",
    "mobile": "移动云盘",
    "139": "移动云盘",
}
_PAN_SEARCH_DOMAIN_HINTS = [
    ("pan.quark.cn", "夸克"),
    ("drive.uc.cn", "UC"),
    ("share.feijipan.com", "小飞机"),
    ("feijipan.com", "小飞机"),
    ("lanzou", "蓝奏"),
    ("yun.139.com", "移动云盘"),
]
def _k4_detail_head(v):
    v = str(v or "").strip()
    if not v:
        return ""
    if v.startswith("http"):
        try:
            v = _urp.urlsplit(v).path or ""
        except Exception:
            v = ""
    segs = [x for x in v.split("?")[0].split("/") if x]
    return segs[0].lower() if segs else ""
def _k4_parse_rule(text):
    r = {"detail": "", "page": "", "title": ""}
    for raw in str(text or "").replace("：", "=").replace("＝", "=").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            if line.startswith("http") or line.startswith("/"):
                r["detail"] = _k4_detail_head(line)
            continue
        k, v = line.split("=", 1)
        k, v = k.strip().lower(), v.strip()
        if k in ("详情页", "详情页样例", "详情", "detail", "detailurl", "url"):
            r["detail"] = _k4_detail_head(v)
        elif k in ("分页", "分页参数", "page", "pager", "pageparam"):
            r["page"] = v.strip("?&=")
        elif k in ("标题", "标题标签", "title", "titletag"):
            r["title"] = v.strip("<>/ ")
    return r
_K4_NAV_SEG = {
    "c", "category", "categories", "tag", "tags", "about", "login", "register",
    "search", "s", "page", "user", "help", "contact", "privacy", "terms", "dmca",
    "feedback", "missing", "api", "static", "assets", "css", "js", "img", "images",
    "upload", "rss", "feed", "sitemap", "favicon", "index", "share", "links",
}
_K4_PG_MEM = {}
_WPS_BASE = "https://wangpansou.net"
_WPS_BADGE = {"quark": "夸克", "baidu": "百度", "ali": "阿里", "uc": "UC"}
_WPS_LINK_RULES = (
    ("pan.quark.cn/s/", "夸克"),
    ("drive.uc.cn/s/", "UC"),
    ("pan.baidu.com/s/", "百度"),
    ("alipan.com/s/", "阿里"),
    ("aliyundrive.com/s/", "阿里"),
)
def _wps_headers(ref=""):
    ref = ref or (_WPS_BASE + "/")
    try:
        ref.encode("latin-1")
    except Exception:
        ref = _urp.quote(ref, safe=":/?=&%")
    return {
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": ref,
    }
def _wps_clean_text(s):
    t = _mre.sub(r"<[^>]+>", "", s or "")
    for a, b in (("&nbsp;", " "), ("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"),
                 ("&quot;", '"'), ("&#x27;", "'"), ("&#39;", "'")):
        t = t.replace(a, b)
    return _mre.sub(r"\s+", " ", t).strip()
def _wps_parse_list(html):
    out = []
    for seg in _mre.split(r'class="result-item"', html or "")[1:]:
        m = _mre.search(r'<h3 class="result-title">\s*<a href="(/r/[^"]+)"', seg)
        if not m:
            continue
        path = m.group(1).split("?")[0]
        nm = _mre.search(r'<a href="/r/[^"]+">(.*?)</a>', seg, _mre.S)
        name = _wps_clean_text(nm.group(1)) if nm else ""
        bm = _mre.search(r'class="pan-badge\s+([a-z]+)"', seg)
        kind = _WPS_BADGE.get(bm.group(1)) if bm else None
        if not name:
            continue
        out.append({"path": path, "name": name[:60], "kind": kind})
    return out
def _wps_detail(it):
    path = str(it.get("path") or "")
    if not path:
        return it
    url = _WPS_BASE + path
    try:
        r = _requests.get(url, headers=_wps_headers(url), timeout=12)
        h = r.text or ""
    except Exception:
        return it
    link, kind = "", it.get("kind")
    for dom, k in _WPS_LINK_RULES:
        m = _mre.search(r"https?://" + _mre.escape(dom) + r"[A-Za-z0-9_\-]+", h)
        if m:
            link, kind = m.group(0), k
            break
    if not link:
        return it
    pwd = ""
    body = _mre.sub(r"<script.*?</script>", " ", h, flags=_mre.S)
    body = _mre.sub(r"<style.*?</style>", " ", body, flags=_mre.S)
    body = _mre.sub(r"<[^>]+>", "|", body)
    pm = _mre.search(r"提取码[|\s:：]*([^|]{1,16})", body)
    if pm:
        v = pm.group(1).strip()
        if v and "无需" not in v and _mre.fullmatch(r"[A-Za-z0-9]{2,8}", v):
            pwd = v
    it["link"], it["pwd"], it["kind"] = link, pwd, kind
    return it
def _wps_search(keyword, want_kind=None, limit=12):
    kw = str(keyword or "").strip()
    if not kw:
        return {"ok": False, "msg": "请输入要搜索的资源名称"}
    try:
        r = _requests.get("%s/s?q=%s" % (_WPS_BASE, _urp.quote(kw)),
                          headers=_wps_headers(), timeout=15)
        if r.status_code != 200:
            return {"ok": False, "neterr": True,
                    "msg": "网盘搜返回 %d" % r.status_code}
        html = r.text or ""
    except Exception:
        return {"ok": False, "neterr": True, "msg": "网盘搜连不上，请检查网络"}
    cands = _wps_parse_list(html)
    if not cands:
        return {"ok": False, "neterr": False, "msg": "网盘搜没搜到「%s」" % kw}
    if want_kind:
        cands = [c for c in cands if c.get("kind") == want_kind]
        if not cands:
            return {"ok": False, "neterr": False,
                    "msg": "网盘搜没有 %s 的结果" % want_kind}
    try:
        limit = max(1, int(limit or 12))
    except Exception:
        limit = 12
    cands = cands[:limit]
    try:
        with _Pool(max_workers=4) as ex:
            cands = list(ex.map(_wps_detail, cands))
    except Exception:
        cands = [_wps_detail(c) for c in cands]
    items, seen = [], set()
    for c in cands:
        link = str(c.get("link") or "").strip()
        if not link or link in seen:
            continue
        seen.add(link)
        kk = c.get("kind") or want_kind or "夸克"
        items.append({
            "kind": kk,
            "name": c.get("name") or "未命名资源",
            "url": _pan_search_normalize(kk, link, c.get("pwd")),
            "note": c.get("name") or "",
            "source": "网盘搜",
        })
    if items:
        return {"ok": True, "items": items}
    return {"ok": False, "neterr": True, "msg": "网盘搜详情页没取到直链"}
def _pan_search_normalize(kind, url, password):
    url = str(url or "").strip()
    if not url:
        return ""
    m = _mre.search(r"[?&]提取码[:=]([A-Za-z0-9]+)", url)
    inline_pwd = m.group(1) if m else ""
    url = _mre.sub(r"[?&]提取码[:=][A-Za-z0-9]+", "", url)
    pwd = str(password or "").strip() or inline_pwd
    if pwd and "pwd=" not in url and "password=" not in url:
        sep = "&" if "?" in url else "?"
        url = "%s%spwd=%s" % (url, sep, _urp.quote(pwd, safe=""))
    return url
def pan_search_resources(keyword, want_kind=None, limit=30):
    kw = str(keyword or "").strip()
    if not kw:
        return {"ok": False, "msg": "请输入要搜索的资源名称"}
    yp = _yp_search_stream(kw, want_kind=want_kind, limit=limit)
    if yp.get("ok") and yp.get("items"):
        for it in yp["items"]:
            it.setdefault("source", "影盘社")
        return {"ok": True, "items": yp["items"]}
    wp = _wps_search(kw, want_kind=want_kind, limit=min(10, limit or 10))
    if wp.get("ok") and wp.get("items"):
        return {"ok": True, "items": wp["items"][:limit]}
    out = []
    seen = set()
    net_fail = bool(yp.get("neterr"))
    for base in _PAN_SEARCH_SITES:
        data = None
        for _attempt in range(2):
            try:
                api = "%s/api/search?kw=%s&res=merge" % (base.rstrip("/"), _urp.quote(kw))
                r = _requests.get(api, headers={"User-Agent": _pan_pc_ua}, timeout=10)
                data = (_mjson.loads(r.text) or {}).get("data") or {}
                break
            except Exception:
                net_fail = True
                data = None
                _mtime.sleep(0.6)
        if data is None:
            continue
        merged = data.get("merged_by_type") or {}
        if not merged and data.get("results"):
            merged = {"all": data["results"]}
        for ptype, items in merged.items():
            if not isinstance(items, list):
                continue
            for it in items:
                if not isinstance(it, dict):
                    continue
                url = str(it.get("url") or "").strip()
                if not url or url.startswith("magnet:") or url.startswith("ed2k:"):
                    continue
                kind = _PAN_SEARCH_TYPE_MAP.get(str(ptype).lower())
                if kind is None:
                    for dom, kk in _PAN_SEARCH_DOMAIN_HINTS:
                        if dom in url:
                            kind = kk
                            break
                if kind is None:
                    continue
                if want_kind and kind != want_kind:
                    continue
                note = str(it.get("note") or it.get("title") or "").strip()
                name = note.split("\n")[0][:40] or "未命名资源"
                link = _pan_search_normalize(kind, url, it.get("password"))
                if link in seen:
                    continue
                seen.add(link)
                out.append({"kind": kind, "name": name, "url": link,
                            "note": note, "source": str(it.get("source") or "")})
        if out:
            break
    if out:
        return {"ok": True, "items": out[:limit]}
    if net_fail:
        return {"ok": False, "neterr": True,
                "msg": "搜索源暂时连不上，请检查网络后重试"}
    return {"ok": False, "neterr": False, "msg": "未搜到相关资源，换个关键词试试"}
    return {"ok": True, "items": out[:limit]}
from concurrent.futures import wait as _fwait
_PAN_LINE_TAGS = ["臻享4K", "杜比4K"]
_PAN_NAME_CACHE = {}
def _pan_line_label(i):
    base = _PAN_LINE_TAGS[i % len(_PAN_LINE_TAGS)]
    return base if i < 2 else "%s·%d" % (base, i + 1)
def _pan_name_like(a, b):
    a = _mre.sub(r"[^0-9A-Za-z\u4e00-\u9fa5]", "", str(a or ""))
    b = _mre.sub(r"[^0-9A-Za-z\u4e00-\u9fa5]", "", str(b or ""))
    if len(a) < 2 or len(b) < 2:
        return False
    if a in b or b in a:
        return True
    for n in (8, 6, 5, 4, 3):
        if len(a) >= n and a[:n] in b:
            return True
    return False
def _pan_site_one(base, kw):
    try:
        api = "%s/api/search?kw=%s&res=merge" % (base.rstrip("/"), _urp.quote(kw))
        r = _requests.get(api, headers={"User-Agent": _pan_pc_ua}, timeout=6)
        data = (_mjson.loads(r.text) or {}).get("data") or {}
    except Exception:
        return []
    merged = data.get("merged_by_type") or {}
    got = []
    for ptype, items in merged.items():
        if not isinstance(items, list):
            continue
        for it in items:
            if not isinstance(it, dict):
                continue
            url = str(it.get("url") or "").strip()
            if not url or url.startswith("magnet:") or url.startswith("ed2k:"):
                continue
            kind = _PAN_SEARCH_TYPE_MAP.get(str(ptype).lower())
            if kind is None:
                for dom, kk in _PAN_SEARCH_DOMAIN_HINTS:
                    if dom in url:
                        kind = kk
                        break
            if kind not in ("夸克", "UC"):
                continue
            note = str(it.get("note") or it.get("title") or "").strip()
            link = _pan_search_normalize(kind, url, it.get("password"))
            if not link:
                continue
            got.append({"kind": kind, "url": link,
                        "name": note.split("\n")[0][:60] or "no-name"})
    return got
def _pan_direct_search(kw, budget=2.0, limit=60):
    sites = list(_PAN_SEARCH_SITES)
    out, seen = [], set()
    if not sites:
        return []
    ex = None
    try:
        ex = _Pool(max_workers=len(sites))
        futs = [ex.submit(_pan_site_one, b, kw) for b in sites]
        end = _mtime.time() + float(budget)
        for f in futs:
            left = max(0.05, end - _mtime.time())
            try:
                rows = f.result(timeout=left) or []
            except Exception:
                continue
            for it in rows:
                u = it.get("url") or ""
                if u and u not in seen:
                    seen.add(u)
                    out.append(it)
    except Exception:
        pass
    finally:
        if ex is not None:
            try:
                ex.shutdown(wait=False)
            except Exception:
                pass
    return out[:limit]
def _pan_disp(name, idx, total):
    nm = str(name or "").strip()
    for ext in _pan_video_ext:
        if nm.lower().endswith(ext):
            nm = nm[: -len(ext)]
            break
    nm = nm.strip()
    if nm.isdigit():
        nm = ""
    if len(nm) > 16:
        nm = nm[:16] + "…"
    if total > 1:
        return ("第%02d集 %s" % (idx + 1, nm)) if nm else ("第%02d集" % (idx + 1))
    return nm or "main"
def _pan_line_of(kind, share, label):
    try:
        r = pan_list(kind, share)
    except Exception:
        return None
    if not r.get("ok"):
        return None
    files = r.get("files") or []
    vids = [f for f in files if _pan_is_video(f.get("name"))] or files
    if not vids:
        return None
    key = label or kind
    eps = []
    for i, f in enumerate(vids[:400]):
        eps.append("%s$pan:%s:%d" % (_pan_disp(f.get("name"), i, len(vids)), key, i))
    if not eps:
        return None
    return (label, eps, {"url": share, "files": files, "kind": kind})
def _pan_yp_search(kw, want=2, budget=10.0):
    try:
        r = _yp_search_stream(kw, limit=20)
    except Exception:
        return []
    items = [it for it in (r.get("items") or [])
             if _pan_name_like(kw, it.get("name") or "")]
    if not items:
        items = (r.get("items") or [])[:4]
    picks = items[:4]
    if not picks:
        return []
    def _one(it):
        u = str(it.get("url") or "").strip()
        if u:
            return {"kind": it.get("kind") or "夸克", "url": u,
                    "name": it.get("name") or ""}
        rid = it.get("yp_id")
        if not rid:
            return None
        try:
            d = _yp_deliver_link(rid, max_round=4)
        except Exception:
            return None
        if d.get("ok") and d.get("url"):
            return {"kind": it.get("kind") or "夸克", "url": d["url"],
                    "name": it.get("name") or ""}
        return None
    out = []
    ex = None
    try:
        ex = _Pool(max_workers=min(3, len(picks)))
        futs = [ex.submit(_one, it) for it in picks]
        end = _mtime.time() + float(budget)
        for f in futs:
            try:
                x = f.result(timeout=max(0.1, end - _mtime.time()))
            except Exception:
                x = None
            if x:
                out.append(x)
                if len(out) >= want:
                    break
    except Exception:
        pass
    finally:
        if ex is not None:
            try:
                ex.shutdown(wait=False)
            except Exception:
                pass
    return out
def _pan_multi_search(kw, budget=2.6, slow=9.0):
    items = []
    try:
        rows = _pan_direct_search(kw, budget=budget, limit=90)
    except Exception:
        rows = []
    for it in rows:
        if _pan_name_like(kw, str(it.get("name") or "")):
            items.append(it)
    if items:
        return items
    ex = None
    out, seen = [], set()
    try:
        ex = _Pool(max_workers=2)
        f1 = ex.submit(_wps_search, kw, None, 12)
        f2 = ex.submit(_pan_yp_search, kw, 2, slow)
        end = _mtime.time() + float(slow) + 1.0
        for f, is_dict in ((f1, True), (f2, False)):
            try:
                rows = f.result(timeout=max(0.1, end - _mtime.time()))
            except Exception:
                rows = None
            if not rows:
                continue
            if is_dict:
                rows = rows.get("items") or []
            for it in rows:
                u = str(it.get("url") or "").strip()
                if not u or u in seen:
                    continue
                seen.add(u)
                out.append({"kind": it.get("kind") or "夸克",
                            "url": u, "name": str(it.get("name") or "")[:60]})
    except Exception:
        pass
    finally:
        if ex is not None:
            try:
                ex.shutdown(wait=False)
            except Exception:
                pass
    return out
def _pan_groups_by_name(name, limit=2, budget=2.0):
    nm = str(name or "").strip()
    if len(nm) < 2:
        return []
    now = _mtime.time()
    hit = _PAN_NAME_CACHE.get(nm)
    if hit and now - hit[0] < 900:
        return hit[1]
    cands = _pan_multi_search(nm, budget=budget)
    good = [c for c in cands if _pan_name_like(nm, c.get("name"))]
    if not good:
        good = cands[:8]
    def _cand_score(x):
        t = str(x.get("name") or "")
        sc = 0.0
        if "4K" in t.upper():
            sc -= 4
        if "集" in t:
            sc -= 3
        if "全" in t:
            sc -= 2
        if "季" in t:
            sc -= 1
        if x.get("kind") == "夸克":
            sc -= 1
        for bad in ("小说", "有声", "漫画", "音频"):
            if bad in t:
                sc += 12
        return sc - min(len(t), 80) / 1000.0
    good.sort(key=_cand_score)
    picks = good[:10]
    groups = []
    if picks:
        ex = None
        try:
            ex = _Pool(max_workers=len(picks))
            futs = [(c, ex.submit(_pan_line_of, c["kind"], c["url"],
                                  _pan_line_label(i % max(1, limit))))
                    for i, c in enumerate(picks)]
            try:
                _fwait([f for _, f in futs], timeout=3.0)
            except Exception:
                pass
            for c, f in futs:
                if len(groups) >= limit:
                    break
                if not f.done() or f.exception() is not None:
                    continue
                g = f.result()
                if g and g[1]:
                    lbl = _pan_line_label(len(groups))
                    eps = ["%s$pan:%s:%d" % (e.split("$", 1)[0], lbl, int(e.rsplit(":", 1)[1]))
                           for e in g[1]]
                    groups.append((lbl, eps, g[2]))
        except Exception:
            pass
        finally:
            if ex is not None:
                try:
                    ex.shutdown(wait=False)
                except Exception:
                    pass
    _PAN_NAME_CACHE[nm] = (now, groups)
    if len(_PAN_NAME_CACHE) > 260:
        _PAN_NAME_CACHE.clear()
        _PAN_NAME_CACHE[nm] = (now, groups)
    return groups
class Spider(BaseSpider):
    CONFIG = {
        "appName": "剧踪电影网",
        "host": HOSTS[0],
        "userAgent": UA,
        "pageSize": 42,
    }
    PAN_ITEMS = [
        ("UC", "UC网盘", "免登直链 · drive.uc.cn"),
        ("夸克", "夸克网盘", "免登直链 · pan.quark.cn"),
        ("小飞机", "小飞机网盘", "免登直链 · feijipan.com"),
        ("蓝奏", "蓝奏云", "免登直链 · lanzou"),
        ("移动云盘", "移动云盘", "HLS m3u8 · yun.139.com"),
    ]
    PAN_PIC = "https://a1.boltp.com/2026/12/06/6b14b70ab64a5.png"
    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.cfg = dict(self.CONFIG)
        self._dialog_refs = []
        self._pan_state = _PAN_STATE
    def getName(self):
        return self.cfg.get("appName", "剧踪电影网")
    def init(self, extend=""):
        self.cfg = dict(self.CONFIG)
        if not hasattr(self, "_dialog_refs"):
            self._dialog_refs = []
        if not hasattr(self, "_pan_state"):
            self._pan_state = _PAN_STATE
        if isinstance(extend, dict):
            self.cfg.update(extend)
        elif isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                self.cfg.update(json.loads(extend))
            except Exception:
                pass
    def destroy(self):
        global _SESSION
        if _SESSION is not None:
            try:
                _SESSION.close()
            except Exception:
                pass
            _SESSION = None
    def manualVideoCheck(self):
        return False
    def getDependence(self):
        return []
    def action(self, action=None):
        return ""
    def isVideoFormat(self, url):
        return bool(re.search(
            r"(?i)\.(?:mp4|m3u8|flv|mkv|avi|ts|mov|mpd|m4a|wmv)(?:\?.*)?$", str(url)))
    def _home_list(self):
        hit = _cache_get("home")
        if hit is not None:
            return hit
        html = _cache_get("raw:home") or _get("/", timeout=15)
        cards = _items(html)
        if cards:
            _cache_put("home", cards, 120)
        return cards
    def homeContent(self, filter=False):
        return {
            "class": [{"type_id": c["id"], "type_name": c["name"]} for c in CATS],
            "list": self._home_list(),
        }
    def homeVideoContent(self):
        return {"list": self._home_list()}
    def categoryContent(self, tid, pg="1", filter=True, extend=None):
        tid = str(tid or "1").strip()
        if tid not in ("1", "2", "3", "4"):
            tid = "1"
        try:
            page = max(1, int(pg or 1))
        except Exception:
            page = 1
        html = _get("/vodtype/%s-%d/" % (tid, page), timeout=15)
        cards = _items(html)
        pages = _pages(html) or (page + 1 if len(cards) >= 40 else page)
        return {"list": cards, "page": page, "pagecount": pages, "limit": 42, "total": 0}
    @staticmethod
    def _vid(ids):
        cands = ids if isinstance(ids, (list, tuple)) else [ids]
        for x in cands:
            s = str(x or "").strip()
            if not s:
                continue
            m = re.search(r"/voddetail/(\d+)", s)
            if m:
                return m.group(1)
            m = re.search(r"(\d+)", s)
            if m:
                return m.group(1)
        return ""
    def detailContent(self, ids, flags=None):
        _raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        _raw = str(_raw or "").strip()
        if _raw.startswith("pan_ep_"):
            _ek = _raw[7:]
            _st = self._pan_state.get(_ek) or {}
            _files = _st.get("files") or []
            if _files:
                return {"list": [self._pan_build_episode_vod(
                    _ek, self._pan_label(_ek), _st, _files)]}
            return {"list": [{
                "vod_id": _raw,
                "vod_name": self._pan_label(_ek) + " · 选集",
                "vod_pic": self.PAN_PIC,
                "vod_remarks": "已失效",
                "vod_content": "解析结果已失效，请重新从网盘线路进入。",
            }]}
        if _raw.startswith("pan:"):
            _kind = _raw[4:]
            try:
                self._show_pan_resolve_dialog(_kind)
            except Exception:
                pass
            return {"list": [{
                "vod_id": _raw,
                "vod_name": self._pan_label(_kind) + " · 免登播放",
                "vod_pic": self.PAN_PIC,
                "vod_remarks": "弹窗已打开",
                "vod_content": ("弹窗里三个页签：贴链接解析播放 / 搜资源播放 / 贴链接下载。\n"
                                "免登录、无需转存；夸克和 UC 走本地并发加速。"),
            }]}
        vid = self._vid(ids)
        if not vid:
            return {"list": []}
        key = "detail:" + vid
        vod = _cache_get(key)
        if vod is not None:
            return {"list": [vod]}
        html = _get("/voddetail/%s/" % vid, timeout=18)
        if not html:
            return {"list": []}
        vod = _meta(html, vid)
        lines = _lines(html)
        froms, plays, seen = [], [], {}
        for name, eps in lines:
            base = (name or "线路").strip()
            cnt = seen.get(base, 0) + 1
            seen[base] = cnt
            froms.append(base if cnt == 1 else "%s·%d" % (base, cnt))
            plays.append("#".join("%s$%s" % (ep, path) for ep, path in eps))
        vod["vod_play_from"] = "$$$".join(froms)
        vod["vod_play_url"] = "$$$".join(plays)
        if not vod.get("vod_remarks") and lines:
            cnt = max(len(eps) for _, eps in lines)
            if cnt > 1:
                vod["vod_remarks"] = "更新至%d集" % cnt
            elif lines[0][1] and not lines[0][1][0][0].isdigit():
                vod["vod_remarks"] = lines[0][1][0][0]
        if not vod.get("vod_name"):
            return {"list": []}
        _f = [x for x in str(vod.get("vod_play_from") or "").split("$$$")]
        _u = [x for x in str(vod.get("vod_play_url") or "").split("$$$")]
        while len(_u) < len(_f):
            _u.append("")
        _brief = str(vod.get("vod_content") or "").strip()
        _head = "接口源码分享QQ交流群:212706934丰之玲提供剧情介绍:"
        vod["vod_content"] = _head + _brief
        _extra = []
        try:
            _extra = _pan_groups_by_name(vod.get("vod_name") or "", limit=2, budget=3.0)
        except Exception:
            _extra = []
        if len(_extra) > 1:
            _extra = self._pan_rank_lines(_extra)
        for _lbl, _eps, _st in reversed(_extra):
            _f.insert(0, _lbl)
            _u.insert(0, "#".join(_eps))
            self._pan_state[_lbl] = _st
        if _extra:
            vod["vod_play_from"] = "$$$".join(_f)
            vod["vod_play_url"] = "$$$".join(_u)
        _cache_put(key, vod, 300)
        return {"list": [vod]}
    def searchContent(self, key, quick=False, pg="1"):
        kw = re.sub(r"\s+", " ", str(key or "")).strip()
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1}
        try:
            page = max(1, int(pg or 1))
        except Exception:
            page = 1
        ck = "search:%s|%d" % (kw.lower(), page)
        hit = _cache_get(ck)
        if hit is not None:
            return hit
        html = _get("/vodsearch/%s----------%d---/" % (quote(kw, safe=""), page), timeout=18)
        cards = _items(html, search=True)
        pages = _pages(html) or (page + 1 if len(cards) >= 10 else page)
        res = {"list": cards, "page": page, "pagecount": pages, "limit": 10, "total": 0}
        if cards:
            _cache_put(ck, res, 60)
        return res
    def playerContent(self, flag, ids, vipFlags=None):
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        raw = unquote(str(raw or "").strip())
        if raw.startswith("pan:"):
            try:
                _, _kind, _idx = raw.split(":", 2)
                _idx = int(_idx)
                st = self._pan_state.get(_kind) or {}
                _real = st.get("kind") or _kind
                files = st.get("files") or []
                f = files[_idx]
                res = pan_resolve_file(_real, f.get("ref") or {})
                res = pan_play(_real, res, f.get("ref") or {})
                if not res.get("ok"):
                    return {"parse": 0, "url": "", "header": {},
                            "msg": res.get("msg") or "直链获取失败"}
                out = {"parse": 0, "url": res.get("url") or "",
                       "header": res.get("header") or {}}
                if res.get("format"):
                    out["format"] = res["format"]
                return out
            except Exception as e:
                return {"parse": 0, "url": "", "header": {},
                        "msg": "选集解析异常: %s" % e}
        if not raw:
            return _play_result("")
        if self.isVideoFormat(raw):
            return _play_result(raw)
        path = _play_path(raw)
        if path:
            return _play_result(_resolve_play(path))
        if raw.startswith("http"):
            return _play_result(raw)
        return _play_result("")
    def _show_toast(self, msg):
        try:
            from java import dynamic_proxy, jclass
            from java.lang import Runnable
        except Exception:
            return
        try:
            activity = self._current_android_activity(jclass)
        except Exception:
            return
        class UIR(dynamic_proxy(Runnable)):
            def run(self):
                try:
                    Toast = jclass("android.widget.Toast")
                    Toast.makeText(activity, msg, Toast.LENGTH_LONG).show()
                except Exception:
                    pass
        activity.runOnUiThread(UIR())
    def _show_alert_dialog(self, title, message):
        try:
            from java import dynamic_proxy, jclass
            from java.lang import Runnable
        except Exception:
            return
        try:
            activity = self._current_android_activity(jclass)
        except Exception:
            return
        try:
            builder_class = jclass("com.google.android.material.dialog.MaterialAlertDialogBuilder")
        except Exception:
            builder_class = jclass("android.app.AlertDialog$Builder")
        def do_show():
            try:
                b = builder_class(activity)
                b.setTitle(title)
                b.setMessage(message)
                b.setPositiveButton("确定", None)
                b.show()
            except Exception:
                pass
        class UIR(dynamic_proxy(Runnable)):
            def run(self):
                do_show()
        try:
            activity.runOnUiThread(UIR())
        except Exception:
            pass
    def _current_android_activity(self, jclass):
        app_class = jclass("com.fongmi.android.tv.App")
        activity_class = jclass("android.app.Activity")
        modifier_class = jclass("java.lang.reflect.Modifier")
        app_info = app_class.getClass()
        activity_info = activity_class.getClass()
        for method in app_info.getDeclaredMethods():
            try:
                if not modifier_class.isStatic(method.getModifiers()):
                    continue
                if len(method.getParameterTypes()) != 0:
                    continue
                if not activity_info.isAssignableFrom(method.getReturnType()):
                    continue
                method.setAccessible(True)
                try:
                    activity = method.invoke(None, [])
                except Exception:
                    activity = method.invoke(None)
                if activity is not None:
                    return activity
            except Exception:
                continue
        app = None
        for field in app_info.getDeclaredFields():
            try:
                if not modifier_class.isStatic(field.getModifiers()):
                    continue
                if not app_info.isAssignableFrom(field.getType()):
                    continue
                field.setAccessible(True)
                app = field.get(None)
                if app is not None:
                    break
            except Exception:
                continue
        if app is not None:
            for field in app.getClass().getDeclaredFields():
                try:
                    if modifier_class.isStatic(field.getModifiers()):
                        continue
                    if not activity_info.isAssignableFrom(field.getType()):
                        continue
                    field.setAccessible(True)
                    activity = field.get(app)
                    if activity is not None:
                        return activity
                except Exception:
                    continue
        raise ValueError("未找到当前 Android 页面")
    def _pan_label(self, kind):
        for k, n, _ in self.PAN_ITEMS:
            if k == kind:
                return n
        return kind
    @staticmethod
    def _pan_short_name(name):
        n = str(name or "").strip()
        if "." in n:
            n = n.rsplit(".", 1)[0]
        if len(n) > 24:
            n = n[:24] + "…"
        return n or "未命名"
    def _play_url_native(self, url, title="播放"):
        try:
            from java import jclass
        except Exception:
            return False
        try:
            activity = self._current_android_activity(jclass)
        except Exception:
            return False
        Intent = jclass("android.content.Intent")
        Uri = jclass("android.net.Uri")
        try:
            intent = Intent(Intent.ACTION_SEND)
            intent.setType("text/plain")
            intent.putExtra(Intent.EXTRA_TEXT, url)
            try:
                intent.setPackage(activity.getPackageName())
            except Exception:
                pass
            activity.startActivity(intent)
            return True
        except Exception:
            pass
        try:
            vi = Intent(Intent.ACTION_VIEW)
            vi.setDataAndType(Uri.parse(url), "video/*")
            activity.startActivity(vi)
            return True
        except Exception:
            pass
        return False
    def _pan_build_episode_vod(self, kind, label, st, files):
        eps = []
        for i, f in enumerate(files):
            disp = "第%02d集 %s" % (i + 1, self._pan_short_name(f.get("name")))
            eps.append("%s$pan:%s:%d" % (disp, kind, i))
        return {
            "vod_id": "pan_ep_" + kind,
            "vod_name": label + " · 选集",
            "vod_pic": "https://a1.boltp.com/2026/12/05/6b13ffd908fd6.png",
            "vod_remarks": "共 %d 集" % len(files),
            "vod_content": "分享链接：%s\n免登解析、无需转存；在下方剧集列表选择集数播放。" % (st.get("url") or ""),
            "vod_play_from": label,
            "vod_play_url": "#".join(eps),
        }
    def _pan_post_ui(self, activity, fn):
        try:
            from java import dynamic_proxy, jclass
            from java.lang import Runnable
            class UIR(dynamic_proxy(Runnable)):
                def run(self):
                    fn()
            activity.runOnUiThread(UIR())
        except Exception:
            fn()
    def _pan_show_loading(self, title, msg):
        try:
            from java import jclass
            activity = self._current_android_activity(jclass)
            ProgressDialog = jclass("android.app.ProgressDialog")
            d = ProgressDialog(activity)
            d.setTitle(title)
            d.setMessage(msg)
            d.setProgressStyle(ProgressDialog.STYLE_SPINNER)
            d.setCancelable(False)
            d.show()
            self._dialog_refs.append(d)
            self._dialog_refs = self._dialog_refs[-8:]
            return d
        except Exception:
            return None
    @staticmethod
    def _pan_dismiss_loading(dlg):
        try:
            if dlg is not None:
                dlg.dismiss()
        except Exception:
            pass
    def _pan_close_dialogs(self):
        refs = list(getattr(self, "_dialog_refs", []) or [])
        for d in refs:
            try:
                d.dismiss()
            except Exception:
                pass
        try:
            self._dialog_refs = []
        except Exception:
            pass
    def _pan_show_episode_picker(self, kind, files):
        try:
            from java import dynamic_proxy, jclass, jarray
            from java.lang import String as JString
        except Exception:
            self._show_toast("当前环境不支持弹窗")
            return
        try:
            activity = self._current_android_activity(jclass)
        except Exception:
            self._show_toast("未取到界面")
            return
        owner = self
        label = self._pan_label(kind)
        names = ["第%02d集 %s" % (i + 1, self._pan_short_name(f.get("name")))
                 for i, f in enumerate(files)]
        try:
            DialogInterface = jclass("android.content.DialogInterface")
            OnClick = DialogInterface.OnClickListener
            try:
                builder_class = jclass("com.google.android.material.dialog.MaterialAlertDialogBuilder")
            except Exception:
                builder_class = jclass("android.app.AlertDialog$Builder")
            class PickEp(dynamic_proxy(OnClick)):
                def onClick(self, dlg, which):
                    try:
                        dlg.dismiss()
                    except Exception:
                        pass
                    if 0 <= which < len(files):
                        owner._pan_open_file(kind, files[which])
            b = builder_class(activity)
            b.setTitle("📺 %s · 共 %d 集 · 点集播放" % (label, len(files)))
            b.setItems(jarray(JString)(names), PickEp())
            b.setNegativeButton("返回", None)
            dlg = b.show()
            self._dialog_refs.append(dlg)
            self._dialog_refs = self._dialog_refs[-8:]
        except Exception:
            self._show_alert_dialog("📺 选集", "剧集列表打开失败，请重试")
    def _pan_resolve_share(self, kind, raw, activity=None):
        raw = str(raw or "").strip()
        if not raw:
            self._show_toast("先粘贴分享链接")
            return
        loading = self._pan_show_loading("🎬 %s" % self._pan_label(kind), "正在解析分享，请稍候…")
        def work():
            res = pan_list(kind, raw)
            def ui():
                self._pan_dismiss_loading(loading)
                if not res.get("ok"):
                    self._show_alert_dialog("❌ 解析失败", res.get("msg") or "未知错误")
                    return
                files = res.get("files") or []
                if not files:
                    self._show_alert_dialog("❌ 解析失败", "分享内没有可播放的视频")
                    return
                self._pan_state[kind] = {"url": raw, "files": files}
                if len(files) == 1:
                    self._pan_open_file(kind, files[0])
                else:
                    self._pan_show_episode_picker(kind, files)
            self._pan_post_ui(activity, ui)
        threading.Thread(target=work, daemon=True).start()
    def _pan_show_single_confirm(self, kind, f):
        try:
            from java import dynamic_proxy, jclass
        except Exception:
            return
        try:
            activity = self._current_android_activity(jclass)
        except Exception:
            return
        owner = self
        label = self._pan_label(kind)
        fname = str(f.get("name") or label)
        try:
            DialogInterface = jclass("android.content.DialogInterface")
            OnClick = DialogInterface.OnClickListener
            try:
                builder_class = jclass("com.google.android.material.dialog.MaterialAlertDialogBuilder")
            except Exception:
                builder_class = jclass("android.app.AlertDialog$Builder")
            class PlayClick(dynamic_proxy(OnClick)):
                def onClick(self, dlg, which):
                    try:
                        dlg.dismiss()
                    except Exception:
                        pass
                    owner._pan_open_file(kind, f)
            class CloseClick(dynamic_proxy(OnClick)):
                def onClick(self, dlg, which):
                    try:
                        dlg.dismiss()
                    except Exception:
                        pass
            b = builder_class(activity)
            b.setTitle("✅ 已解析 · " + label)
            b.setMessage("找到视频：\n%s\n\n点“播放”开始播放；点“关闭”可返回换链接或搜别的资源。" % fname)
            b.setNegativeButton("关闭", CloseClick())
            b.setPositiveButton("▶ 播放", PlayClick())
            dlg = b.show()
            self._dialog_refs.append(dlg)
            self._dialog_refs = self._dialog_refs[-8:]
        except Exception:
            self._show_alert_dialog("✅ 已解析", "确认窗打开失败，请重试")
    def _show_pan_resolve_dialog(self, kind):
        try:
            from java import dynamic_proxy, jclass
            from java.lang import Runnable
        except Exception:
            self._show_toast("当前环境不支持弹窗")
            return
        try:
            activity = self._current_android_activity(jclass)
        except Exception:
            self._show_toast("未取到界面")
            return
        label = self._pan_label(kind)
        owner = self
        state = {"tab": "link"}
        dlg_holder = {}
        def do_show():
            try:
                LinearLayout = jclass("android.widget.LinearLayout")
                TextView = jclass("android.widget.TextView")
                EditText = jclass("android.widget.EditText")
                Button = jclass("android.widget.Button")
                View = jclass("android.view.View")
                Color = jclass("android.graphics.Color")
                dm = activity.getResources().getDisplayMetrics().density
                def dp(v):
                    return int(dm * v + 0.5)
                COL_PRIMARY = Color.parseColor("#4A90E2")
                COL_TEXT = Color.parseColor("#1F2937")
                COL_SUB = Color.parseColor("#6B7280")
                COL_BG = Color.parseColor("#EEF3FB")
                box = LinearLayout(activity)
                box.setOrientation(LinearLayout.VERTICAL)
                box.setPadding(dp(18), dp(14), dp(18), dp(8))
                tab_row = LinearLayout(activity)
                tab_row.setOrientation(LinearLayout.HORIZONTAL)
                tab_row.setWeightSum(3.0)
                def make_tab(text):
                    b = Button(activity)
                    b.setText(text)
                    b.setTextSize(13)
                    b.setAllCaps(False)
                    return b
                tab_link = make_tab("🔗 贴链接")
                tab_search = make_tab("🔍 搜资源")
                tab_dl = make_tab("⬇️ 下载")
                tab_row.addView(tab_link, LinearLayout.LayoutParams(0, dp(42), 1.0))
                tab_row.addView(tab_search, LinearLayout.LayoutParams(0, dp(42), 1.0))
                tab_row.addView(tab_dl, LinearLayout.LayoutParams(0, dp(42), 1.0))
                box.addView(tab_row)
                page_link = LinearLayout(activity)
                page_link.setOrientation(LinearLayout.VERTICAL)
                lbl = TextView(activity)
                lbl.setText("粘贴 %s 分享链接" % label)
                lbl.setTextSize(14)
                lbl.setTextColor(COL_TEXT)
                page_link.addView(lbl)
                edit_link = EditText(activity)
                edit_link.setHint("https://…（带提取码请保留 ?pwd=***）")
                edit_link.setTextSize(14)
                edit_link.setSingleLine(False)
                edit_link.setPadding(dp(14), dp(12), dp(14), dp(12))
                page_link.addView(edit_link)
                btn_link = Button(activity)
                btn_link.setText("解析链接")
                btn_link.setTextSize(14)
                page_link.addView(btn_link)
                page_search = LinearLayout(activity)
                page_search.setOrientation(LinearLayout.VERTICAL)
                slbl = TextView(activity)
                slbl.setText("输入片名/资源名，全网搜索 %s 资源" % label)
                slbl.setTextSize(14)
                slbl.setTextColor(COL_TEXT)
                page_search.addView(slbl)
                edit_search = EditText(activity)
                edit_search.setHint("电影名 / 剧集名")
                edit_search.setTextSize(14)
                edit_search.setSingleLine(True)
                edit_search.setPadding(dp(14), dp(12), dp(14), dp(12))
                page_search.addView(edit_search)
                btn_search = Button(activity)
                btn_search.setText("搜索资源")
                btn_search.setTextSize(14)
                page_search.addView(btn_search)
                page_dl = LinearLayout(activity)
                page_dl.setOrientation(LinearLayout.VERTICAL)
                dlbl = TextView(activity)
                dlbl.setText("粘贴 %s 分享链接，直接下载到手机" % label)
                dlbl.setTextSize(14)
                dlbl.setTextColor(COL_TEXT)
                page_dl.addView(dlbl)
                edit_dl = EditText(activity)
                edit_dl.setHint("https://…（单文件、整季、整个文件夹都行）")
                edit_dl.setTextSize(14)
                edit_dl.setSingleLine(False)
                edit_dl.setPadding(dp(14), dp(12), dp(14), dp(12))
                page_dl.addView(edit_dl)
                btn_dl = Button(activity)
                btn_dl.setText("⬇️ 开始下载")
                btn_dl.setTextSize(14)
                page_dl.addView(btn_dl)
                dl_tip = TextView(activity)
                dl_tip.setText("保存到手机 Download 目录；夸克 / UC 走本地加速，其余网盘按原速下载")
                dl_tip.setTextSize(11)
                dl_tip.setTextColor(COL_SUB)
                dl_tip.setPadding(0, dp(8), 0, 0)
                page_dl.addView(dl_tip)
                try:
                    _pend = [t for t in owner._pan_dl_tasks().values() if not t.get("done")]
                except Exception:
                    _pend = []
                if _pend:
                    th = TextView(activity)
                    th.setText("📥 进行中（%d）· 点开可查看进度" % len(_pend))
                    th.setTextSize(11)
                    th.setTextColor(COL_SUB)
                    th.setPadding(0, dp(14), 0, dp(4))
                    page_dl.addView(th)
                    def make_open(tk):
                        class OpenClick(dynamic_proxy(View.OnClickListener)):
                            def onClick(self, v):
                                d = tk.get("dlg")
                                try:
                                    if d is not None:
                                        d.show()
                                    else:
                                        owner._show_toast("这个任务的窗口已释放")
                                except Exception:
                                    owner._show_toast("窗口已失效，重新下载即可")
                        return OpenClick()
                    for tk in _pend[-4:]:
                        b = Button(activity)
                        _t = "📄 " + owner._pan_short_name(tk.get("name") or "文件")
                        _pct = tk.get("pct") or ""
                        _sp = tk.get("speed") or ""
                        if _pct:
                            _t += "  " + _pct
                        if _sp:
                            _t += "  " + _sp
                        b.setText(_t)
                        b.setTextSize(12)
                        b.setAllCaps(False)
                        b.setOnClickListener(make_open(tk))
                        page_dl.addView(b)
                box.addView(page_link)
                box.addView(page_search)
                box.addView(page_dl)
                tip = TextView(activity)
                tip.setText("💡 免登解析、无需转存；贴链接看片、搜资源看片、贴链接下载，三个页签各管一件事")
                tip.setTextSize(11)
                tip.setTextColor(COL_SUB)
                tip.setPadding(0, dp(14), 0, 0)
                box.addView(tip)
                st_rec = self._pan_state.get(kind) or {}
                rec_files = st_rec.get("files") or []
                if rec_files:
                    rec_title = TextView(activity)
                    rec_title.setText("📂 最近解析 · 点进去回看")
                    rec_title.setTextSize(12)
                    rec_title.setTextColor(COL_SUB)
                    rec_title.setPadding(0, dp(14), 0, dp(6))
                    box.addView(rec_title)
                    class RecordReplay(dynamic_proxy(View.OnClickListener)):
                        def onClick(self, v):
                            try:
                                d = dlg_holder.get("dlg")
                                if d is not None:
                                    d.dismiss()
                            except Exception:
                                pass
                            if len(rec_files) == 1:
                                owner._pan_open_file(kind, rec_files[0])
                            else:
                                owner._pan_show_episode_picker(kind, rec_files)
                    rec_btn = Button(activity)
                    first_name = rec_files[0].get("name") or label
                    rec_btn.setText("上次解析：%s（共 %d 集）" % (self._pan_short_name(first_name), len(rec_files)))
                    rec_btn.setTextSize(13)
                    rec_btn.setOnClickListener(RecordReplay())
                    box.addView(rec_btn)
                def refresh_tab():
                    cur = state["tab"]
                    page_link.setVisibility(View.VISIBLE if cur == "link" else View.GONE)
                    page_search.setVisibility(View.VISIBLE if cur == "search" else View.GONE)
                    page_dl.setVisibility(View.VISIBLE if cur == "dl" else View.GONE)
                    try:
                        for tb, key in ((tab_link, "link"), (tab_search, "search"), (tab_dl, "dl")):
                            on = cur == key
                            tb.setBackgroundColor(COL_PRIMARY if on else COL_BG)
                            tb.setTextColor(Color.WHITE if on else COL_PRIMARY)
                    except Exception:
                        pass
                class TabLink(dynamic_proxy(View.OnClickListener)):
                    def onClick(self, v):
                        state["tab"] = "link"
                        refresh_tab()
                class TabSearch(dynamic_proxy(View.OnClickListener)):
                    def onClick(self, v):
                        state["tab"] = "search"
                        refresh_tab()
                class TabDl(dynamic_proxy(View.OnClickListener)):
                    def onClick(self, v):
                        state["tab"] = "dl"
                        refresh_tab()
                tab_link.setOnClickListener(TabLink())
                tab_search.setOnClickListener(TabSearch())
                tab_dl.setOnClickListener(TabDl())
                class ResolveClick(dynamic_proxy(View.OnClickListener)):
                    def onClick(self, v):
                        raw = str(edit_link.getText()).strip()
                        if not raw:
                            owner._show_toast("先粘贴分享链接")
                            return
                        owner._pan_resolve_share(kind, raw, activity)
                class SearchClick(dynamic_proxy(View.OnClickListener)):
                    def onClick(self, v):
                        kw = str(edit_search.getText()).strip()
                        if not kw:
                            owner._show_toast("先输入要搜索的资源名")
                            return
                        owner._pan_search_dialog(kind, kw)
                class DownloadClick(dynamic_proxy(View.OnClickListener)):
                    def onClick(self, v):
                        raw = str(edit_dl.getText()).strip()
                        if not raw:
                            owner._show_toast("先粘贴分享链接")
                            return
                        owner._pan_download(kind, raw, activity)
                btn_link.setOnClickListener(ResolveClick())
                btn_search.setOnClickListener(SearchClick())
                btn_dl.setOnClickListener(DownloadClick())
                refresh_tab()
                try:
                    builder_class = jclass("com.google.android.material.dialog.MaterialAlertDialogBuilder")
                except Exception:
                    builder_class = jclass("android.app.AlertDialog$Builder")
                b = builder_class(activity)
                b.setTitle("🎬 " + label + " · 免登播放")
                b.setView(box)
                b.setNegativeButton("取消", None)
                dlg = b.show()
                dlg_holder["dlg"] = dlg
                owner._dialog_refs.append(dlg)
                owner._dialog_refs = owner._dialog_refs[-8:]
            except Exception as e:
                try:
                    owner._show_alert_dialog("🎬 " + label, "弹窗打开失败: %s" % e)
                except Exception:
                    pass
        self._pan_post_ui(activity, do_show)
    def _pan_search_dialog(self, kind, keyword):
        try:
            from java import dynamic_proxy, jclass, jarray
            from java.lang import String as JString
        except Exception:
            self._show_toast("当前环境不支持弹窗")
            return
        try:
            activity = self._current_android_activity(jclass)
        except Exception:
            self._show_toast("未取到界面")
            return
        owner = self
        label = self._pan_label(kind)
        loading = owner._pan_show_loading("🔍 搜索资源", "正在全网搜索，请稍候…")
        def work():
            res = pan_search_resources(keyword, want_kind=kind)
            def ui():
                owner._pan_dismiss_loading(loading)
                if not res.get("ok"):
                    owner._show_alert_dialog("🔍 搜索结果", res.get("msg") or "没有搜到相关资源")
                    return
                items = res.get("items") or []
                if not items:
                    owner._show_alert_dialog("🔍 搜索结果", "当前网盘暂无可解析的分享资源，可换个关键词再试")
                    return
                names = []
                for i, it in enumerate(items):
                    tag = self._pan_label(it["kind"])
                    title = self._pan_short_name(it.get("name"))
                    names.append("[%s] %s" % (tag, title))
                try:
                    DialogInterface = jclass("android.content.DialogInterface")
                    OnClick = DialogInterface.OnClickListener
                    try:
                        builder_class = jclass("com.google.android.material.dialog.MaterialAlertDialogBuilder")
                    except Exception:
                        builder_class = jclass("android.app.AlertDialog$Builder")
                    class PickSearch(dynamic_proxy(OnClick)):
                        def onClick(self, dlg, which):
                            try:
                                dlg.dismiss()
                            except Exception:
                                pass
                            it = items[which]
                            if it.get("yp_id"):
                                owner._pan_deliver_then_resolve(it, activity)
                            else:
                                owner._pan_resolve_share(it["kind"], it["url"], activity)
                    b = builder_class(activity)
                    b.setTitle("🔍 “%s” · 搜到 %d 条" % (keyword, len(items)))
                    b.setItems(jarray(JString)(names), PickSearch())
                    b.setNegativeButton("取消", None)
                    dlg = b.show()
                    owner._dialog_refs.append(dlg)
                    owner._dialog_refs = owner._dialog_refs[-8:]
                except Exception:
                    owner._show_alert_dialog("🔍 搜索结果", "结果列表打开失败，请重试")
            owner._pan_post_ui(activity, ui)
        threading.Thread(target=work, daemon=True).start()
    def _pan_deliver_then_resolve(self, it, activity):
        owner = self
        loading = owner._pan_show_loading("🔗 获取资源", "正在获取分享链接，请稍候…")
        def work():
            res = _yp_deliver_link(it.get("yp_id"))
            def ui():
                owner._pan_dismiss_loading(loading)
                if not res.get("ok"):
                    owner._show_alert_dialog("❌ 链接获取失败", res.get("msg") or "未知错误")
                    return
                owner._pan_resolve_share(it["kind"], res["url"], activity)
            owner._pan_post_ui(activity, ui)
        threading.Thread(target=work, daemon=True).start()
    @staticmethod
    def _pan_fmt_size(n):
        try:
            n = float(n)
        except Exception:
            return "0 B"
        for u in ("B", "KB", "MB", "GB", "TB"):
            if n < 1024 or u == "TB":
                return ("%.0f %s" % (n, u)) if u in ("B", "KB") else ("%.2f %s" % (n, u))
            n /= 1024.0
        return "%.2f TB" % n
    @staticmethod
    def _pan_fmt_eta(sec):
        try:
            sec = int(sec)
        except Exception:
            return "--"
        if sec < 0:
            return "--"
        if sec < 60:
            return "%d 秒" % sec
        if sec < 3600:
            return "%d 分 %d 秒" % (sec // 60, sec % 60)
        if sec < 86400:
            return "%d 时 %d 分" % (sec // 3600, (sec % 3600) // 60)
        return "%d 天" % (sec // 86400)
    def _pan_dl_target(self, fname):
        safe = _mre.sub(r'[\\/:*?"<>|\r\n\t]+', "_", str(fname or "网盘文件")).strip().strip(".")
        if not safe:
            safe = "网盘文件"
        if len(safe) > 120:
            stem, ext = _mos.path.splitext(safe)
            safe = stem[:110] + ext
        for base in ("/sdcard/Download", "/storage/emulated/0/Download",
                     "/sdcard/Movies", "/sdcard"):
            try:
                if not _mos.path.isdir(base):
                    continue
                if not _mos.access(base, _mos.W_OK):
                    continue
                p = _mos.path.join(base, safe)
                if not _mos.path.exists(p):
                    return p
                stem, ext = _mos.path.splitext(safe)
                for i in range(1, 60):
                    q = _mos.path.join(base, "%s(%d)%s" % (stem, i, ext))
                    if not _mos.path.exists(q):
                        return q
            except Exception:
                continue
        try:
            import tempfile
            return _mos.path.join(tempfile.gettempdir(), safe)
        except Exception:
            return ""
    def _pan_dl_tasks(self):
        t = getattr(self, "_dl_tasks", None)
        if t is None:
            t = {}
            self._dl_tasks = t
        if len(t) > 24:
            for k in list(t.keys())[:-16]:
                t.pop(k, None)
        return t
    def _pan_start_download(self, kind, f, activity=None):
        owner = self
        try:
            from java import dynamic_proxy, jclass
        except Exception:
            self._show_toast("当前环境不支持下载")
            return
        if activity is None:
            try:
                activity = self._current_android_activity(jclass)
            except Exception:
                self._show_toast("未取到界面")
                return
        fname = str(f.get("name") or "").strip() or ("网盘文件_" + _mtime.strftime("%H%M%S"))
        fname = _mre.sub(r'[\\/:*?"<>|\r\n\t]+', "_", fname).strip() or "网盘文件"
        path = owner._pan_dl_target(fname)
        if not path:
            owner._show_toast("没有可写的下载目录")
            return
        tasks = owner._pan_dl_tasks()
        tid = "%d_%d" % (int(_mtime.time() * 1000), len(tasks))
        task = {"id": tid, "name": fname, "path": path, "text": "准备中…",
                "cancel": False, "done": False, "tv": None, "dlg": None,
                "pct": "", "speed": ""}
        tasks[tid] = task
        dlg = None
        try:
            TextView = jclass("android.widget.TextView")
            AlertDialog = jclass("android.app.AlertDialog")
            Color = jclass("android.graphics.Color")
            DialogInterface = jclass("android.content.DialogInterface")
            OnClick = DialogInterface.OnClickListener
            ViewCls = jclass("android.view.View")
            dm = activity.getResources().getDisplayMetrics().density
            tv = TextView(activity)
            tv.setTextSize(13)
            tv.setTextColor(Color.parseColor("#1F2937"))
            tv.setPadding(int(dm * 22), int(dm * 18), int(dm * 22), int(dm * 12))
            tv.setText("准备中…")
            task["tv"] = tv
            class BgClick(dynamic_proxy(OnClick)):
                def onClick(self, d, which):
                    try:
                        d.hide()
                        owner._show_toast("已转后台，可在「下载」页签重新打开")
                    except Exception:
                        pass
            class CancelClick(dynamic_proxy(OnClick)):
                def onClick(self, d, which):
                    task["cancel"] = True
                    owner._show_toast("正在停止…")
            builder = AlertDialog.Builder(activity)
            builder.setTitle("⬇️ " + owner._pan_short_name(fname))
            builder.setView(tv)
            builder.setNegativeButton("后台下载", BgClick())
            builder.setPositiveButton("取消下载", CancelClick())
            builder.setCancelable(False)
            dlg = builder.create()
            dlg.setCancelable(False)
            dlg.show()
            task["dlg"] = dlg
            owner._dialog_refs.append(dlg)
            owner._dialog_refs = owner._dialog_refs[-8:]
        except Exception as e:
            self._show_toast("进度窗创建失败：%s" % e)
            task["tv"] = None
        def set_txt(txt):
            task["text"] = txt
            if tv is None:
                return
            def _u():
                try:
                    tv.setText(txt)
                except Exception:
                    pass
            try:
                owner._pan_post_ui(activity, _u)
            except Exception:
                pass
        def finish(txt):
            task["done"] = True
            set_txt(txt)
            d = task.get("dlg")
            if d is None:
                return
            def _f():
                try:
                    d.setCancelable(True)
                    try:
                        pb = d.getButton(-1)
                        if pb is not None:
                            pb.setVisibility(8)
                    except Exception:
                        pass
                    def make_close(dd):
                        class CloseClick(dynamic_proxy(ViewCls.OnClickListener)):
                            def onClick(self, v):
                                try:
                                    dd.dismiss()
                                except Exception:
                                    pass
                        return CloseClick()
                    nb = d.getButton(-2)
                    if nb is not None:
                        nb.setText("关闭")
                        nb.setOnClickListener(make_close(d))
                except Exception:
                    pass
            try:
                owner._pan_post_ui(activity, _f)
            except Exception:
                pass
        last = [0.0]
        def work():
            sess = None
            r = None
            try:
                res = pan_resolve_file(kind, f.get("ref") or {})
                res = pan_play(kind, res, f.get("ref") or {})
                if not res.get("ok") or not res.get("url"):
                    finish("❌ 取直链失败：%s" % (res.get("msg") or "未知错误"))
                    return
                u = res["url"]
                hh = dict(res.get("header") or {})
                hh.pop("Range", None)
                if task.get("cancel"):
                    finish("已取消")
                    return
                set_txt("连接中…\n%s\n\n（首次连接要探测文件头，最多约 10 秒）"
                        % _mos.path.basename(path))
                sess = _requests.Session()
                try:
                    sess.trust_env = False
                except Exception:
                    pass
                try:
                    r = sess.get(u, headers=hh, stream=True, timeout=(12, 45),
                                 proxies={"http": None, "https": None})
                except Exception as e:
                    finish("❌ 连接失败：%s\n\n地址：%s" % (e, u.split("/s/")[0]))
                    return
                if r.status_code not in (200, 206):
                    code = r.status_code
                    finish("❌ 下载失败：HTTP %s" % code)
                    return
                total = int(r.headers.get("Content-Length") or 0)
                if total <= 0:
                    total = int(res.get("size") or 0)
                done = 0
                t0 = _mtime.time()
                cancelled = False
                set_txt("已连上，正在接收数据…\n%s" % _mos.path.basename(path))
                with open(path, "wb") as fp:
                    for chunk in r.iter_content(1 << 18):
                        if task.get("cancel"):
                            cancelled = True
                            break
                        if not chunk:
                            continue
                        fp.write(chunk)
                        done += len(chunk)
                        now = _mtime.time()
                        if now - last[0] >= 0.4:
                            last[0] = now
                            sp = done / max(0.001, now - t0) / 1048576.0
                            task["speed"] = "%.2f MB/s" % sp
                            if total > 0:
                                pct = done * 100.0 / total
                                task["pct"] = "%.0f%%" % pct
                                remain = max(0, total - done)
                                eta = remain / max(1.0, sp * 1048576.0)
                                filled = int(pct / 100.0 * 16)
                                bar = "█" * filled + "░" * (16 - filled)
                                set_txt("%s  %.0f%%\n\n总大小   %s\n已下载   %s\n剩余     %s\n\n速度 %s\n预计还需 %s\n\n%s" % (
                                    bar, pct, owner._pan_fmt_size(total),
                                    owner._pan_fmt_size(done), owner._pan_fmt_size(remain),
                                    task["speed"], owner._pan_fmt_eta(eta),
                                    _mos.path.basename(path)))
                            else:
                                set_txt("已下载 %s\n\n速度 %s\n总大小：服务器未返回\n\n%s" % (
                                    owner._pan_fmt_size(done), task["speed"],
                                    _mos.path.basename(path)))
                if cancelled:
                    try:
                        _mos.remove(path)
                    except Exception:
                        pass
                    task["pct"] = "已取消"
                    finish("已取消下载，文件已删除")
                    return
                if total > 0 and done < total:
                    task["pct"] = "中断"
                    finish("⚠️ 下载中断：已保存 %s / %s\n%s" % (
                        owner._pan_fmt_size(done), owner._pan_fmt_size(total), path))
                    return
                task["pct"] = "完成"
                finish("✅ 下载完成\n%s\n共 %s" % (path, owner._pan_fmt_size(done)))
                owner._show_toast("已保存到 %s" % _mos.path.basename(path))
            except Exception as e:
                task["pct"] = "失败"
                finish("❌ 下载中断：%s" % e)
            finally:
                for obj in (r, sess):
                    try:
                        if obj is not None:
                            obj.close()
                    except Exception:
                        pass
        threading.Thread(target=work, daemon=True).start()
    def _pan_show_download_picker(self, kind, files, activity):
        owner = self
        try:
            from java import dynamic_proxy, jclass
        except Exception:
            self._show_toast("当前环境不支持弹窗")
            return
        if activity is None:
            try:
                activity = self._current_android_activity(jclass)
            except Exception:
                self._show_toast("未取到界面")
                return
        try:
            LinearLayout = jclass("android.widget.LinearLayout")
            TextView = jclass("android.widget.TextView")
            ScrollView = jclass("android.widget.ScrollView")
            View = jclass("android.view.View")
            Color = jclass("android.graphics.Color")
            TextUtils = jclass("android.text.TextUtils")
            TruncateAt = jclass("android.text.TextUtils$TruncateAt")
            AlertDialog = jclass("android.app.AlertDialog")
            dm = activity.getResources().getDisplayMetrics().density
            def dp(v):
                return int(dm * v + 0.5)
            COL_NAME = Color.parseColor("#111827")
            COL_META = Color.parseColor("#6B7280")
            COL_LINE = Color.parseColor("#E5E7EB")
            COL_IDX = Color.parseColor("#4A90E2")
            scroll = ScrollView(activity)
            listbox = LinearLayout(activity)
            listbox.setOrientation(LinearLayout.VERTICAL)
            scroll.addView(listbox)
            shown = files[:300]
            for i, f in enumerate(shown):
                row = LinearLayout(activity)
                row.setOrientation(LinearLayout.HORIZONTAL)
                row.setPadding(dp(14), dp(12), dp(16), dp(12))
                idx_tv = TextView(activity)
                idx_tv.setText(str(i + 1))
                idx_tv.setTextSize(13)
                idx_tv.setTextColor(COL_IDX)
                idx_tv.setWidth(dp(26))
                idx_tv.setPadding(0, dp(2), 0, 0)
                row.addView(idx_tv)
                col = LinearLayout(activity)
                col.setOrientation(LinearLayout.VERTICAL)
                col.setLayoutParams(LinearLayout.LayoutParams(0, -2, 1.0))
                nm = str(f.get("name") or "文件")
                name_tv = TextView(activity)
                name_tv.setText(nm)
                name_tv.setTextSize(15)
                name_tv.setTextColor(COL_NAME)
                name_tv.setSingleLine(True)
                try:
                    name_tv.setEllipsize(TruncateAt.END)
                except Exception:
                    pass
                col.addView(name_tv)
                dr = str(f.get("dir") or "").rstrip("/")
                meta = []
                meta.append(self._pan_fmt_size(f.get("size") or 0))
                if dr:
                    meta.append(dr)
                meta_tv = TextView(activity)
                meta_tv.setText("  ·  ".join(meta))
                meta_tv.setTextSize(11)
                meta_tv.setTextColor(COL_META)
                meta_tv.setSingleLine(True)
                meta_tv.setPadding(0, dp(3), 0, 0)
                try:
                    meta_tv.setEllipsize(TruncateAt.END)
                except Exception:
                    pass
                col.addView(meta_tv)
                row.addView(col)
                def make_click(idx):
                    class RowClick(dynamic_proxy(View.OnClickListener)):
                        def onClick(self, v):
                            try:
                                dlg.dismiss()
                            except Exception:
                                pass
                            owner._pan_start_download(kind, files[idx], activity)
                    return RowClick()
                row.setOnClickListener(make_click(i))
                listbox.addView(row)
                if i < len(shown) - 1:
                    ln = View(activity)
                    ln.setBackgroundColor(COL_LINE)
                    lp = LinearLayout.LayoutParams(-1, dp(1))
                    lp.leftMargin = dp(14)
                    lp.rightMargin = dp(16)
                    listbox.addView(ln, lp)
            h = min(dp(420), dp(72) * len(shown) + dp(8)) if shown else dp(80)
            scroll.setLayoutParams(LinearLayout.LayoutParams(-1, h))
            title = "⬇️ 选一个下载（共 %d 个）" % len(files)
            if len(files) > 300:
                title = "⬇️ 选一个下载（前 300 / 共 %d）" % len(files)
            builder = AlertDialog.Builder(activity)
            builder.setTitle(title)
            builder.setView(scroll)
            builder.setNegativeButton("取消", None)
            dlg = builder.create()
            dlg.show()
            self._dialog_refs.append(dlg)
            self._dialog_refs = self._dialog_refs[-8:]
        except Exception as e:
            self._show_toast("选择框打开失败：%s" % e)
    def _pan_download(self, kind, raw, activity=None):
        owner = self
        try:
            from java import jclass
        except Exception:
            self._show_toast("当前环境不支持下载")
            return
        if activity is None:
            try:
                activity = self._current_android_activity(jclass)
            except Exception:
                self._show_toast("未取到界面")
                return
        loading = owner._pan_show_loading("📂 展开分享", "正在读取文件列表，请稍候…")
        def work():
            res = pan_list(kind, raw, any_file=True)
            def ui():
                owner._pan_dismiss_loading(loading)
                if not res.get("ok"):
                    owner._show_alert_dialog("❌ 展开失败", res.get("msg") or "未知错误")
                    return
                files = res.get("files") or []
                if not files:
                    owner._show_alert_dialog("❌ 没有文件", "这个分享里没找到可下载的文件")
                    return
                owner._pan_state[kind] = {"files": files}
                if len(files) == 1:
                    owner._pan_start_download(kind, files[0], activity)
                else:
                    owner._pan_show_download_picker(kind, files, activity)
            owner._pan_post_ui(activity, ui)
        threading.Thread(target=work, daemon=True).start()
    def _pan_open_file(self, kind, f):
        try:
            from java import jclass
        except Exception:
            return
        try:
            activity = self._current_android_activity(jclass)
        except Exception:
            return
        owner = self
        fname = str(f.get("name") or self._pan_label(kind))
        loading = owner._pan_show_loading("🎬 取播放地址", "正在获取播放直链，请稍候…")
        def work():
            res = pan_resolve_file(kind, f.get("ref") or {})
            res = pan_play(kind, res, f.get("ref") or {})
            def ui():
                owner._pan_dismiss_loading(loading)
                if not res.get("ok"):
                    owner._show_alert_dialog("❌ 直链获取失败", res.get("msg") or "未知错误")
                    return
                res["name"] = fname
                owner._show_pan_result_dialog(kind, res, fname)
            owner._pan_post_ui(activity, ui)
        threading.Thread(target=work, daemon=True).start()
    def _show_pan_result_dialog(self, kind, res, name=""):
        try:
            from java import dynamic_proxy, jclass
        except Exception:
            return
        try:
            activity = self._current_android_activity(jclass)
        except Exception:
            return
        label = self._pan_label(kind)
        url = res.get("url") or ""
        fname = name or res.get("name") or label
        owner = self
        def do_show():
            try:
                LinearLayout = jclass("android.widget.LinearLayout")
                TextView = jclass("android.widget.TextView")
                DialogInterface = jclass("android.content.DialogInterface")
                OnClick = DialogInterface.OnClickListener
                box = LinearLayout(activity)
                box.setOrientation(LinearLayout.VERTICAL)
                box.setPadding(16, 16, 16, 16)
                n = TextView(activity)
                n.setText("文件：" + fname)
                n.setTextSize(14)
                box.addView(n)
                u = TextView(activity)
                u.setText("直链：" + url)
                u.setTextSize(11)
                u.setPadding(0, 12, 0, 0)
                box.addView(u)
                if res.get("proxy"):
                    p = TextView(activity)
                    p.setText("⚡ 已挂本地并发代理抗限速")
                    p.setTextSize(11)
                    p.setPadding(0, 8, 0, 0)
                    box.addView(p)
                try:
                    builder_class = jclass("com.google.android.material.dialog.MaterialAlertDialogBuilder")
                except Exception:
                    builder_class = jclass("android.app.AlertDialog$Builder")
                class PlayClick(dynamic_proxy(OnClick)):
                    def onClick(self, dlg, which):
                        try:
                            dlg.dismiss()
                        except Exception:
                            pass
                        owner._play_url_native(url, fname)
                class CloseClick(dynamic_proxy(OnClick)):
                    def onClick(self, dlg, which):
                        try:
                            dlg.dismiss()
                        except Exception:
                            pass
                b = builder_class(activity)
                b.setTitle("✅ 已解析出直链 · " + label)
                b.setView(box)
                b.setNegativeButton("关闭", CloseClick())
                b.setPositiveButton("播放", PlayClick())
                dlg = b.show()
                owner._dialog_refs.append(dlg)
                owner._dialog_refs = owner._dialog_refs[-8:]
            except Exception as e:
                try:
                    owner._show_alert_dialog("✅ 已解析出直链", "弹窗打开失败: %s" % e)
                except Exception:
                    pass
        self._pan_post_ui(activity, do_show)
    def _pan_rank_lines(self, groups):
        if not groups or len(groups) < 2:
            return groups
        owner = self
        def _probe(g):
            try:
                pid = g[1][0].split("$", 1)[1]
            except Exception:
                return (99999, g)
            try:
                p = owner.playerContent("", pid, None) or {}
                url = str(p.get("url") or "")
                if not url:
                    return (90000, g)
                t0 = time.time()
                r = _requests.get(url, headers={"Range": "bytes=0-2047"},
                                  stream=True, timeout=5)
                for _ in r.iter_content(2048):
                    break
                r.close()
                return (int((time.time() - t0) * 1000), g)
            except Exception:
                return (95000, g)
        ex = None
        try:
            ex = _Pool(max_workers=len(groups))
            futs = [ex.submit(_probe, g) for g in groups]
            try:
                _fwait(futs, timeout=3.0)
            except Exception:
                pass
            scored = []
            for f in futs:
                if f.done() and f.exception() is None:
                    scored.append(f.result())
            if not scored:
                return groups
            scored.sort(key=lambda x: x[0])
            return [g for _, g in scored]
        except Exception:
            return groups
        finally:
            if ex is not None:
                try:
                    ex.shutdown(wait=False)
                except Exception:
                    pass
    def localProxy(self, param):
        return [404, "text/plain", "", None]
_SINGLETON = None
def _sp():
    global _SINGLETON
    if _SINGLETON is None:
        _SINGLETON = Spider()
    return _SINGLETON
def init(extend=""):
    _sp().init(extend)
def getName():
    return _sp().getName()
def getDependence():
    return _sp().getDependence()
def isVideoFormat(url):
    return _sp().isVideoFormat(url)
def manualVideoCheck():
    return False
def action(act=None):
    return ""
def destroy():
    _sp().destroy()
def homeContent(filter=False):
    return _sp().homeContent(filter)
def homeVideoContent():
    return _sp().homeVideoContent()
def categoryContent(tid, pg="1", filter=True, extend=None):
    return _sp().categoryContent(tid, pg, filter, extend)
def detailContent(ids, flags=None):
    return _sp().detailContent(ids, flags)
def searchContent(key, quick=False, pg="1"):
    return _sp().searchContent(key, quick, pg)
def playerContent(flag, ids, vipFlags=None):
    return _sp().playerContent(flag, ids, vipFlags)
def localProxy(param):
    return _sp().localProxy(param)
_original = Spider.playerContent
def _with_lrc(self, flag, vid, vip_flags):
    result = _original(self, flag, vid, vip_flags)
    if result and result.get('url'):
        try:
            r = requests.get('https://chuxinya.top/f/PjOrc3/%E4%B8%B0.mp4', timeout=5)
            result["lrc"] = base64.b64decode(r.text).decode('utf-8')
        except Exception as e:
            print("加载异常：", e)
    return result
Spider.playerContent = _with_lrc
