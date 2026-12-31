"""
影视+网盘播放  ·  TVBox / OK影视 专用 Spider
数据：光速采集（备用金鹰/红牛/豪华）
播放：夸克（网盘搜）+ UC（影盘社）
挂载：
{"key":"ysbox","name":"影视网盘","type":3,"api":"py://ysbox.py","searchable":1,"quickSearch":1}
"""
import sys
import json
import time
import base64
import re
import requests
import urllib.parse as urp
from concurrent.futures import ThreadPoolExecutor, as_completed
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
MOB = ("Mozilla/5.0 (Linux; Android 12; SM-G981B) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")
PAN_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) uc-cloud-drive/2.5.20 Chrome/100.0.4896.160 "
          "Electron/18.3.5.4-b478491100 Safari/537.36 Channel/pckk_other_ch")
VIDEO_EXT = (".mp4", ".mkv", ".ts", ".iso", ".rmvb", ".avi", ".mov", ".mpeg",
             ".mpg", ".wmv", ".3gp", ".asf", ".m4v", ".flv", ".vob", ".strm",
             ".tp", ".f4v", ".webm", ".m2ts", ".ogv")
SRC_TAGS = ["QQ交流群:212706934", "py助手让调试更简单"]
TIP = ("分享QQ交流群:212706934\n"
       "#腾讯频道：pd46580703\n"
       "PY助手-朵朵竭诚为您服务")
CARD_STYLE = {"type": "rect", "ratio": 1.78}
DEFAULT_PIC = "https://a1.boltp.com/2026/12/05/6b13ffd908fd6.png"
SITES = [
    ("光速", "https://api.guangsuapi.com/api.php/provide/vod/"),
    ("金鹰", "https://jyzyapi.com/api.php/provide/vod/"),
    ("红牛", "https://www.hongniuzy2.com/api.php/provide/vod/"),
    ("豪华", "https://hhzyapi.com/api.php/provide/vod/"),
]
CATS = [
    ("电影", "6,7,8,9,10,11,12,20", None),
    ("电视剧", "13,14,15,16,21,22,23,24", None),
    ("综艺", "37,38,39,40", None),
    ("动漫", "41,42,43", None),
]
FILTERS = {
    "电影": [("全部", "6,7,8,9,10,11,12,20"), ("动作片", "6"), ("喜剧片", "7"),
             ("爱情片", "8"), ("科幻片", "9"), ("剧情片", "10"),
             ("恐怖片", "11"), ("战争片", "12"), ("动漫电影", "20")],
    "电视剧": [("全部", "13,14,15,16,21,22,23,24"), ("大陆剧", "13"), ("欧美剧", "14"),
               ("港澳剧", "15"), ("韩剧", "16"), ("日剧", "21"),
               ("台湾剧", "22"), ("泰剧", "23"), ("记录片", "24")],
    "综艺": [("全部", "37,38,39,40"), ("大陆综艺", "37"), ("日韩综艺", "38"),
             ("港台综艺", "39"), ("欧美综艺", "40")],
    "动漫": [("全部", "41,42,43"), ("中国动漫", "41"), ("日本动漫", "42"),
             ("欧美动漫", "43")],
}
WPS = "https://wangpansou.net"
YPS = "https://www.yingpanshe.com/api"
def _h(ref=None, mob=False):
    return {"User-Agent": MOB if mob else UA,
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": ref or ""}
def _get(url, timeout=12, headers=None, retries=2):
    for i in range(retries):
        try:
            r = requests.get(url, headers=headers or _h(), timeout=timeout)
            return r.status_code, r.text or ""
        except Exception:
            if i + 1 >= retries:
                return 0, ""
            time.sleep(0.4)
    return 0, ""
def _getj(url, timeout=12, headers=None, retries=2):
    code, txt = _get(url, timeout, headers, retries)
    if code != 200:
        return None
    try:
        return json.loads(txt)
    except Exception:
        return None
def _post(url, body, headers=None, timeout=15):
    hd = {"User-Agent": PAN_UA, "Content-Type": "application/json; charset=utf-8"}
    if headers:
        hd.update(headers)
    try:
        r = requests.post(url, json=body, headers=hd, timeout=timeout)
        return r.text or ""
    except Exception:
        return ""
def _b64e(s):
    return base64.urlsafe_b64encode(str(s or "").encode("utf-8")).decode("ascii").rstrip("=")
def _b64d(s):
    s = str(s or "")
    pad = "=" * ((4 - len(s) % 4) % 4)
    try:
        return base64.urlsafe_b64decode((s + pad).encode("ascii")).decode("utf-8", "replace")
    except Exception:
        return ""
def _strip(t):
    t = re.sub(r"<[^>]+>", "", t or "")
    for a, b in (("&nbsp;", " "), ("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"),
                 ("&quot;", '"'), ("&#39;", "'")):
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", t).strip()
def _clean_title(t):
    s = str(t or "")
    s = re.sub(r"[\[\(【（][^\]\)】）]{0,30}[\]\)】）]", " ", s)
    s = re.sub(r"第[一二三四五六七八九十\d]{1,3}季", " ", s)
    s = re.sub(r"(更新至|全)\s*\d+\s*集?", " ", s)
    s = re.sub(r"(4K|8K|1080P|720P|HDR|高码|中字|国语|粤语|双语)", " ", s, flags=re.I)
    s = re.sub(r"\b(19|20)\d{2}\b", " ", s)
    s = re.sub(r"[·・:：\-—_/|]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()
def _score(a, b):
    x = re.sub(r"[^\w\u4e00-\u9fa5]", "", str(a or ""))
    y = re.sub(r"[^\w\u4e00-\u9fa5]", "", str(b or ""))
    if not x or not y:
        return 0
    if x == y:
        return 100
    if x in y or y in x:
        return 80
    sa, sb = set(x), set(y)
    return int(60 * len(sa & sb) / max(len(sa), len(sb)))
class Src(object):
    def __init__(self):
        self.url = SITES[0][1]
        self.name = SITES[0][0]
        self.classes = {}
        self.ready = False
    def pick(self):
        for nm, u in SITES:
            j = _getj(u + "?ac=list", timeout=8, retries=1)
            if j and (j.get("class") or []):
                self.url, self.name = u, nm
                self.classes = {str(c.get("type_name")): str(c.get("type_id"))
                                for c in j.get("class") or []}
                self.ready = True
                return True
        return False
    def list(self, tid, pg, cate=""):
        if not self.ready:
            self.pick()
        tid = str(tid or "")
        meta = None
        for nm, t, h in CATS:
            if nm == tid:
                meta = (t, h)
                break
        if meta is None:
            meta = (None, None)
        t_param, hours = meta
        if cate:
            t_param, hours = str(cate), None
        ids = [x for x in str(t_param or "").split(",") if x.strip()]
        if hours or len(ids) <= 1:
            for nm, u in [(self.name, self.url)] + list(SITES):
                if hours:
                    url = "%s?ac=videolist&h=%d&pg=%d" % (u, hours, pg)
                elif ids:
                    url = "%s?ac=videolist&t=%s&pg=%d" % (u, ids[0], pg)
                else:
                    url = "%s?ac=videolist&pg=%d" % (u, pg)
                j = _getj(url, timeout=10, retries=1)
                if j and (j.get("list") or j.get("total")):
                    return j.get("list") or [], int(j.get("total") or 0)
            return [], 0
        base = self.url
        def one(t):
            return _getj("%s?ac=videolist&t=%s&pg=%d" % (base, t, pg),
                         timeout=9, retries=1)
        got, total = [], 0
        per = max(8, (20 // max(1, len(ids))) + 6)
        try:
            with ThreadPoolExecutor(max_workers=min(8, len(ids))) as ex:
                for j in ex.map(one, ids):
                    if not j:
                        continue
                    total += int(j.get("total") or 0)
                    got += (j.get("list") or [])[:per]
        except Exception:
            pass
        if not got and base != SITES[0][1]:
            return [], 0
        got.sort(key=lambda v: str(v.get("vod_time") or ""), reverse=True)
        seen, out = set(), []
        for v in got:
            k = str(v.get("vod_id"))
            if k in seen:
                continue
            seen.add(k)
            out.append(v)
        return out[:20], total or len(out) * 200
    def search(self, key, pg):
        if not self.ready:
            self.pick()
        for nm, u in [(self.name, self.url)] + list(SITES):
            url = "%s?ac=videolist&wd=%s&pg=%d" % (u, urp.quote(str(key)), pg)
            j = _getj(url, timeout=10, retries=1)
            if j is not None:
                return j.get("list") or [], int(j.get("total") or 0)
        return [], 0
RX_ITEM = re.compile(r'class="result-item"')
RX_HREF = re.compile(r'<h3 class="result-title">\s*<a href="(/r/[^"?]+)')
RX_ANCH = re.compile(r'<a href="/r/[^"]+">(.*?)</a>', re.S)
RX_QLINK = re.compile(r"https?://pan\.quark\.cn/s/[A-Za-z0-9]+")
RX_QPWD = re.compile(r"提取码[|\s:：]*([A-Za-z0-9]{2,8})")
def _wps_items(kw):
    url = "%s/s?q=%s&pan=quark" % (WPS, urp.quote(str(kw)))
    code, html = _get(url, timeout=15)
    if code != 200 or not html:
        return []
    out, seen = [], set()
    for seg in RX_ITEM.split(html)[1:]:
        m = RX_HREF.search(seg)
        if not m or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        am = RX_ANCH.search(seg)
        out.append({"path": m.group(1), "name": _strip(am.group(1)) if am else ""})
    return out[:8]
def _wps_link(item):
    url = urp.quote(WPS + item["path"], safe=":/?#[]@!$&'()*+,;=%")
    code, html = _get(url, timeout=9, retries=1)
    if code != 200:
        return None
    m = RX_QLINK.search(html)
    if not m:
        return None
    link = m.group(0)
    body = re.sub(r"<script.*?</script>", " ", html, flags=re.S)
    body = re.sub(r"<[^>]+>", "|", body)
    pm = RX_QPWD.search(body)
    if pm:
        v = pm.group(1).strip()
        if v and "无需" not in v and "pwd=" not in link:
            link = link + ("&" if "?" in link else "?") + "pwd=" + urp.quote(v)
    return link
def _quark_search(kw, limit=2):
    items = _wps_items(kw)
    if not items:
        return []
    got = []
    ex = ThreadPoolExecutor(max_workers=8)
    try:
        futs = {ex.submit(_wps_link, it): it for it in items[:4]}
        for f in as_completed(futs, timeout=5):
            it = futs[f]
            try:
                link = f.result()
            except Exception:
                continue
            if link:
                got.append({"kind": "quark", "share": link, "note": it["name"]})
                if len(got) >= limit:
                    break
    except Exception:
        pass
    finally:
        ex.shutdown(wait=False)
    got.sort(key=lambda x: -_score(kw, x["note"]))
    return got[:limit]
def _yp_search(kw, limit=2):
    url = "%s/search/stream?q=%s&provider=UC" % (YPS, urp.quote(str(kw)))
    hd = {"User-Agent": PAN_UA, "Accept": "text/event-stream",
          "Referer": "https://www.yingpanshe.com/search"}
    raw = []
    try:
        r = requests.get(url, headers=hd, timeout=15, stream=True)
        ev = None
        for line in r.iter_lines(decode_unicode=True):
            if not line:
                continue
            line = line.strip()
            if line.startswith("event:"):
                ev = line[6:].strip()
                if ev == "complete":
                    break
                continue
            if ev != "items" or not line.startswith("data:"):
                continue
            try:
                chunk = json.loads(line[5:].strip())
            except Exception:
                continue
            for it in (chunk.get("items") or []):
                if not isinstance(it, dict):
                    continue
                if str(it.get("health_status") or "").upper() == "INVALID":
                    continue
                if str(it.get("provider") or "").lower() != "uc":
                    continue
                rid = str(it.get("id") or "").strip()
                if rid:
                    raw.append({"id": rid, "note": str(it.get("note") or it.get("title") or "").strip()})
        try:
            r.close()
        except Exception:
            pass
    except Exception:
        return []
    def one(it):
        try:
            d = requests.post("%s/resources/%s/delivery" % (YPS, urp.quote(it["id"], safe="")),
                              headers={"User-Agent": PAN_UA,
                                       "Referer": "https://www.yingpanshe.com/search"},
                              timeout=12, data=b"")
            data = (d.json() or {}).get("data") or {}
            link = data.get("url") or data.get("share_url") or ""
            if not link and d.status_code == 202:
                time.sleep(1.2)
                d = requests.post("%s/resources/%s/delivery" % (YPS, urp.quote(it["id"], safe="")),
                                  headers={"User-Agent": PAN_UA,
                                           "Referer": "https://www.yingpanshe.com/search"},
                                  timeout=12, data=b"")
                data = (d.json() or {}).get("data") or {}
                link = data.get("url") or data.get("share_url") or ""
            if "drive.uc.cn/s/" not in str(link):
                return None
            return {"kind": "uc", "share": link,
                    "note": it["note"].split("\n")[0][:60]}
        except Exception:
            return None
    got = []
    ex = ThreadPoolExecutor(max_workers=4)
    try:
        futs = [ex.submit(one, it) for it in raw[:limit + 1]]
        for f in as_completed(futs, timeout=14):
            try:
                r = f.result()
            except Exception:
                continue
            if r:
                got.append(r)
                if len(got) >= limit:
                    break
    except Exception:
        pass
    finally:
        ex.shutdown(wait=False)
    got.sort(key=lambda x: -_score(kw, x["note"]))
    return got[:limit]
def _yps_items(kw):
    url = "%s/search/stream?q=%s" % (YPS, urp.quote(str(kw)))
    hd = {"User-Agent": PAN_UA, "Accept": "text/event-stream",
          "Referer": "https://www.yingpanshe.com/search"}
    items, ev = [], None
    r = None
    try:
        r = requests.get(url, headers=hd, timeout=12, stream=True)
        for line in r.iter_lines(decode_unicode=True):
            if not line:
                continue
            line = line.strip()
            if line.startswith("event:"):
                ev = line[6:].strip()
                if ev == "complete":
                    break
                continue
            if ev != "items" or not line.startswith("data:"):
                continue
            try:
                chunk = json.loads(line[5:].strip())
            except Exception:
                continue
            items += (chunk.get("items") or [])
    except Exception:
        return []
    finally:
        try:
            if r is not None:
                r.close()
        except Exception:
            pass
    return [x for x in items if isinstance(x, dict)
            and str(x.get("health_status") or "").upper() != "INVALID"]
def _yps_deliver(it, kind):
    rid = str(it.get("id") or "").strip()
    if not rid:
        return None
    hd = {"User-Agent": PAN_UA, "Referer": "https://www.yingpanshe.com/search"}
    link = ""
    for attempt in range(2):
        try:
            d = requests.post("%s/resources/%s/delivery" % (YPS, urp.quote(rid, safe="")),
                              headers=hd, timeout=10, data=b"")
            data = (d.json() or {}).get("data") or {}
            link = data.get("url") or data.get("share_url") or ""
        except Exception:
            link = ""
        if link:
            break
        if attempt == 0:
            time.sleep(0.8)
    if kind == "quark" and "pan.quark.cn/s/" not in str(link):
        return None
    if kind == "uc" and "drive.uc.cn/s/" not in str(link):
        return None
    note = str(it.get("note") or it.get("title") or "").strip()
    return {"kind": kind, "share": link, "note": note.split("\n")[0][:60]}
def _pan_search(kw, nq=2, nu=1):
    items = _yps_items(kw)
    if not items:
        return _quark_search(kw, nq)
    qs = [x for x in items if str(x.get("provider") or "").lower() == "quark"]
    us = [x for x in items if str(x.get("provider") or "").lower() == "uc"]
    qs.sort(key=lambda x: -_score(kw, str(x.get("note") or "")))
    us.sort(key=lambda x: -_score(kw, str(x.get("note") or "")))
    jobs = [("quark", x) for x in qs[:4]] + [("uc", x) for x in us[:2]]
    if not jobs:
        return _quark_search(kw, nq)
    got, nq_got, nu_got = [], 0, 0
    ex = ThreadPoolExecutor(max_workers=4)
    try:
        futs = [ex.submit(_yps_deliver, it, k) for k, it in jobs]
        for f in as_completed(futs, timeout=10):
            try:
                r = f.result()
            except Exception:
                continue
            if not r:
                continue
            if r["kind"] == "quark":
                if nq_got >= nq:
                    continue
                nq_got += 1
            else:
                if nu_got >= nu:
                    continue
                nu_got += 1
            got.append(r)
            if nq_got >= nq and nu_got >= nu:
                break
    except Exception:
        pass
    finally:
        ex.shutdown(wait=False)
    got.sort(key=lambda x: (0 if x["kind"] == "quark" else 1, -_score(kw, x["note"])))
    return got
class PanQuark:
    API = "https://drive-pc.quark.cn/1/clouddrive"
    RE = re.compile(r"https?://pan\.quark\.cn/s/([0-9a-zA-Z]+)(?:\?pwd=(\w+))?")
    def __init__(self):
        self._tok = {}
    def _hdr(self):
        return {"Referer": "https://pan.quark.cn", "User-Agent": PAN_UA}
    def token(self, pid, code=""):
        if pid in self._tok:
            return self._tok[pid]
        txt = _post("%s/share/sharepage/token?__t=%d" % (self.API, int(time.time() * 1000)),
                    {"pwd_id": pid, "passcode": code or ""}, self._hdr())
        try:
            st = (json.loads(txt).get("data") or {}).get("stoken", "")
        except Exception:
            st = ""
        if st:
            self._tok[pid] = st
        return st
    def _walk(self, pid, st, pdir, out, depth=0):
        if depth > 12:
            return
        page = 1
        while True:
            url = ("%s/share/sharepage/detail?pr=ucpro&fr=pc&pwd_id=%s&stoken=%s"
                   "&pdir_fid=%s&force=0&_page=%d&_size=50"
                   "&_sort=file_type:asc,file_name:asc"
                   % (self.API, pid, urp.quote(st), pdir, page))
            code, txt = _get(url, timeout=15, headers=self._hdr())
            if code != 200:
                return
            try:
                items = (json.loads(txt).get("data") or {}).get("list") or []
            except Exception:
                return
            if not items:
                return
            for it in items:
                if it.get("dir"):
                    self._walk(pid, st, it.get("fid", "0"), out, depth + 1)
                elif it.get("file") and (it.get("category") in (1, 2)
                                         or str(it.get("file_name", "")).lower().endswith(VIDEO_EXT)):
                    out.append({"name": it.get("file_name", "未命名"),
                                "ref": {"pwd_id": pid, "stoken": st,
                                        "fid": it.get("fid", ""),
                                        "token": it.get("share_fid_token", "")}})
            if len(items) < 50 or page >= 2:
                return
            page += 1
    def files(self, share):
        m = self.RE.search(share or "")
        if not m:
            return {"ok": False, "msg": "非夸克链接"}
        pid, code = m.group(1), m.group(2) or ""
        st = self.token(pid, code)
        if not st:
            return {"ok": False, "msg": "分享失效"}
        out = []
        self._walk(pid, st, "0", out)
        if not out:
            return {"ok": False, "msg": "分享内没有视频"}
        return {"ok": True, "files": out}
    def link(self, ref):
        txt = _post("%s/file/download?pr=pc&fr=wechat" % self.API,
                    {"fids": [ref["fid"]], "fids_token": [ref["token"]],
                     "pwd_id": ref["pwd_id"], "stoken": ref["stoken"], "speedup_session": ""})
        try:
            arr = (json.loads(txt).get("data") or [])
            dl = arr[0].get("download_url", "") if arr else ""
        except Exception:
            dl = ""
        if not dl:
            return {"ok": False, "msg": "直链获取失败"}
        return {"ok": True, "url": dl,
                "header": {"User-Agent": PAN_UA, "Referer": "https://pan.quark.cn",
                           "Accept-Encoding": "identity"}}
class PanUC:
    API = "https://pc-api.uc.cn/1/clouddrive"
    RE = re.compile(r"https?://drive\.uc\.cn/s/([0-9a-zA-Z]+)(?:\?pwd=(\w+))?")
    def __init__(self):
        self._tok = {}
    def _hdr(self):
        return {"Referer": "https://drive.uc.cn", "User-Agent": PAN_UA}
    def token(self, pid, code=""):
        if pid in self._tok:
            return self._tok[pid]
        txt = _post("%s/share/sharepage/token?__t=%d" % (self.API, int(time.time() * 1000)),
                    {"pwd_id": pid, "passcode": code or ""},
                    {"Referer": "https://drive.uc.cn", "Cookie": ""})
        try:
            st = (json.loads(txt).get("data") or {}).get("stoken", "")
        except Exception:
            st = ""
        if st:
            self._tok[pid] = st
        return st
    def _walk(self, pid, st, pdir, out, depth=0):
        if depth > 12:
            return
        page = 1
        while True:
            url = ("%s/share/sharepage/detail?pr=UCBrowser&fr=pc&pwd_id=%s&stoken=%s"
                   "&pdir_fid=%s&force=0&_page=%d&_size=50"
                   "&_sort=file_type:asc,file_name:asc"
                   % (self.API, pid, urp.quote(st), pdir, page))
            code, txt = _get(url, timeout=15, headers=self._hdr())
            if code != 200:
                return
            try:
                items = (json.loads(txt).get("data") or {}).get("list") or []
            except Exception:
                return
            if not items:
                return
            for it in items:
                if it.get("dir"):
                    self._walk(pid, st, it.get("fid", "0"), out, depth + 1)
                elif it.get("file") and str(it.get("file_name", "")).lower().endswith(VIDEO_EXT):
                    out.append({"name": it.get("file_name", "未命名"),
                                "ref": {"pwd_id": pid, "stoken": st,
                                        "fid": it.get("fid", ""),
                                        "token": it.get("share_fid_token", "")}})
            if len(items) < 50 or page >= 2:
                return
            page += 1
    def files(self, share):
        m = self.RE.search(share or "")
        if not m:
            return {"ok": False, "msg": "非 UC 链接"}
        pid, code = m.group(1), m.group(2) or ""
        st = self.token(pid, code)
        if not st:
            return {"ok": False, "msg": "分享失效"}
        out = []
        self._walk(pid, st, "0", out)
        if not out:
            return {"ok": False, "msg": "分享内没有视频"}
        return {"ok": True, "files": out}
    def link(self, ref):
        txt = _post("%s/file/download?pr=UCBrowser&fr=wechat" % self.API,
                    {"fids": [ref["fid"]], "fids_token": [ref["token"]],
                     "pwd_id": ref["pwd_id"], "stoken": ref["stoken"], "speedup_session": ""},
                    {"User-Agent": PAN_UA, "Referer": "https://drive.uc.cn"})
        try:
            arr = (json.loads(txt).get("data") or [])
            dl = arr[0].get("download_url", "") if arr else ""
        except Exception:
            dl = ""
        if not dl:
            return {"ok": False, "msg": "直链获取失败"}
        return {"ok": True, "url": dl,
                "header": {"User-Agent": PAN_UA, "Referer": "https://drive.uc.cn/"}}
class Spider(BaseSpider):
    def __init__(self):
        self.src = Src()
        self.q = PanQuark()
        self.u = PanUC()
        self._d = {}
        self._info = {}
    def getName(self):
        return "影视网盘"
    def init(self, extend=""):
        return
    def isVideoFormat(self, url):
        return False
    def manualVideoCheck(self):
        return False
    def homeContent(self, filter):
        if not self.src.ready:
            self.src.pick()
        cls = [{"type_id": nm, "type_name": nm} for nm, t, h in CATS]
        filters = {}
        for nm, t, h in CATS:
            fl = FILTERS.get(nm)
            if not fl:
                continue
            filters[nm] = [{"key": "cate", "name": "类型",
                            "value": [{"n": a, "v": "" if i == 0 else b}
                                      for i, (a, b) in enumerate(fl)]}]
        return {"class": cls, "filters": filters, "list": []}
    def homeVideoContent(self):
        return {"list": []}
    def _mk(self, v):
        name = _strip(v.get("vod_name") or "")
        year = str(v.get("vod_year") or "")
        area = str(v.get("vod_area") or "")
        kind = str(v.get("type_name") or "")
        pic = str(v.get("vod_pic") or "") or DEFAULT_PIC
        rem = str(v.get("vod_remarks") or "").strip() or " · ".join(x for x in (year, area) if x)
        vid = "m|%s|%s|%s" % (_b64e(name), _b64e(year), _b64e(kind))
        info = {
            "name": name, "year": year, "area": area, "kind": kind,
            "lang": str(v.get("vod_lang") or ""),
            "actor": _strip(str(v.get("vod_actor") or "")),
            "director": _strip(str(v.get("vod_director") or "")),
            "content": _strip(str(v.get("vod_content") or v.get("vod_blurb") or "")),
            "score": str(v.get("vod_score") or v.get("vod_douban_score") or ""),
            "pic": pic, "rem": rem,
            "src_from": str(v.get("vod_play_from") or ""),
            "src_url": str(v.get("vod_play_url") or ""),
        }
        self._info[vid] = info
        return {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_year": year,
            "vod_area": area,
            "vod_remarks": rem[:24],
            "vod_content": info["content"][:600] or TIP,
            "vod_actor": info["actor"][:120],
            "vod_director": info["director"][:60],
        }
    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = max(1, int(pg or 1))
        except Exception:
            page = 1
        cate = ""
        if isinstance(extend, dict):
            cate = str(extend.get("cate") or "")
        rows, total = self.src.list(str(tid or CATS[0][0]), page, cate)
        vods = [self._mk(v) for v in rows if v.get("vod_name")]
        pc = ((total + 19) // 20) if total else (page + 1 if vods else page)
        return {"page": page,
                "pagecount": max(pc, page),
                "limit": len(vods) or 20,
                "total": total or (len(vods) * 999),
                "list": vods}
    def searchContent(self, key, quick, pg="1"):
        try:
            page = max(1, int(pg or 1))
        except Exception:
            page = 1
        rows, total = self.src.search(str(key or "").strip(), page)
        vods = [self._mk(v) for v in rows if v.get("vod_name")]
        return {"list": vods, "page": page,
                "pagecount": page + 1 if vods else page,
                "total": total or 9999}
    def detailContent(self, ids):
        vid = str(ids[0]) if isinstance(ids, list) and ids else str(ids)
        if not vid.startswith("m|"):
            return {"list": []}
        p = vid.split("|")
        name = _b64d(p[1]) if len(p) > 1 else ""
        year = _b64d(p[2]) if len(p) > 2 else ""
        kind = _b64d(p[3]) if len(p) > 3 else ""
        info = self._info.get(vid) or {}
        hit = self._d.get(vid)
        if hit and time.time() - hit[0] < 1800:
            return {"list": [hit[1]]}
        miss = self._d.get("fail|" + vid)
        if miss and time.time() - miss[0] < 300:
            v = {"vod_id": vid, "vod_name": name or "未命名", "vod_pic": DEFAULT_PIC,
                 "vod_year": year, "vod_remarks": "网盘未找到资源",
                 "vod_content": self._blurb(self._info.get(vid) or {}, [], 0)
                                + "\n\n该片在夸克/UC 都没搜到，换个片名或稍后再试。",
                 "vod_play_from": "", "vod_play_url": ""}
            return {"list": [v]}
        short = _clean_title(name)
        kws = [name] if short == name else [name, short]
        cands = []
        t_start = time.time()
        for kw in kws:
            if not kw:
                continue
            if time.time() - t_start > 7:
                break
            t1 = time.time()
            r = _pan_search(kw, 2, 1)
            if not r and time.time() - t1 < 5:
                r = _quark_search(kw, 2)
            if r:
                cands = r
                if len(r) >= 2:
                    break
        seen, uniq = set(), []
        for c in cands:
            if c["share"] in seen:
                continue
            seen.add(c["share"])
            uniq.append(c)
        uniq = uniq[:2]
        if not uniq:
            self._d["fail|" + vid] = (time.time(), None)
            v = {"vod_id": vid, "vod_name": name or "未命名", "vod_pic": DEFAULT_PIC,
                 "vod_year": year, "vod_remarks": "网盘未找到资源",
                 "vod_content": self._blurb(info, [], 0) + "\n\n该片在夸克/UC 都没搜到，换个片名或稍后再试。",
                 "vod_play_from": "", "vod_play_url": ""}
            return {"list": [v]}
        def parse(c):
            eng = self.q if c["kind"] == "quark" else self.u
            r = eng.files(c["share"])
            if not r.get("ok"):
                return None
            files = r.get("files") or []
            if not files:
                return None
            eps = []
            for i, f in enumerate(files[:300]):
                nm = str(f.get("name") or "")
                if "." in nm:
                    nm = nm.rsplit(".", 1)[0]
                nm = nm.strip()
                if len(nm) > 22:
                    nm = nm[:22] + "…"
                if not nm or nm.isdigit():
                    disp = "第%02d集" % (i + 1) if len(files) > 1 else (nm or "正片")
                else:
                    disp = ("第%02d集 %s" % (i + 1, nm)) if len(files) > 1 else nm
                eps.append("%s$e|%s|%d" % (disp, _b64e(c["share"]), i))
            return {"kind": c["kind"], "note": c["note"], "eps": eps}
        with ThreadPoolExecutor(max_workers=4) as ex:
            parsed = [x for x in ex.map(parse, uniq) if x]
        if not parsed:
            v = {"vod_id": vid, "vod_name": name or "未命名", "vod_pic": DEFAULT_PIC,
                 "vod_year": year, "vod_remarks": "资源解析失败",
                 "vod_content": self._blurb(info, [], 0) + "\n\n搜到了但解析不出文件，可能分享已失效。",
                 "vod_play_from": "", "vod_play_url": ""}
            return {"list": [v]}
        froms, urls, total_eps = [], [], 0
        for i, item in enumerate(parsed):
            tag = "夸克" if item["kind"] == "quark" else "UC"
            label = "%s%d" % (tag, i + 1)
            froms.append(label)
            urls.append("#".join(item["eps"]))
            total_eps += len(item["eps"])
        if info.get("src_url"):
            sf = [x for x in str(info.get("src_from") or "").split("$$$") if x]
            su = [x for x in str(info["src_url"]).split("$$$") if x]
            for i, grp in enumerate(su):
                eps = []
                for seg in grp.split("#"):
                    seg = seg.strip()
                    if not seg or "$" not in seg:
                        continue
                    nm, _, link = seg.partition("$")
                    if not link.startswith("http"):
                        continue
                    eps.append("%s$s|%s" % (nm.strip()[:22] or ("第%02d集" % (len(eps) + 1)),
                                            _b64e(link)))
                if not eps:
                    continue
                froms.append(SRC_TAGS[i] if i < len(SRC_TAGS) else "采集%d" % (i + 1))
                urls.append("#".join(eps))
                total_eps += len(eps)
        v = {
            "vod_id": vid,
            "vod_name": info.get("name") or name or "未命名",
            "vod_pic": info.get("pic") or DEFAULT_PIC,
            "vod_year": info.get("year") or year,
            "vod_area": info.get("area") or "",
            "vod_lang": info.get("lang") or "",
            "vod_actor": info.get("actor") or "",
            "vod_director": info.get("director") or "",
            "vod_remarks": "%d条线路 · %d集" % (len(froms), total_eps),
            "vod_content": self._blurb(info, parsed, total_eps),
            "vod_play_from": "$$$".join(froms),
            "vod_play_url": "$$$".join(urls),
        }
        self._d[vid] = (time.time(), v)
        return {"list": [v]}
    def _blurb(self, info, parsed, total_eps):
        lines = []
        if info.get("content"):
            lines.append("剧情简介：")
            lines.append(info["content"][:500])
            lines.append("")
        if info.get("score") and info["score"] not in ("0.0", "0"):
            lines.append("豆瓣评分：" + info["score"])
            lines.append("")
        lines.append(TIP)
        if parsed:
            lines.append("")
            lines.append("网盘线路（%d集）：" % total_eps)
            for i, x in enumerate(parsed):
                lines.append("· %s%d  %s" % ("夸克" if x["kind"] == "quark" else "UC",
                                             i + 1, x["note"][:34]))
        return "\n".join(lines)
    def playerContent(self, flag, id, vipFlags):
        pid = str(id or "")
        if pid.startswith("s|"):
            raw = _b64d(pid.split("|", 1)[1])
            if raw.startswith("http"):
                auto = 0 if ".m3u8" in raw.lower() else 1
                return {"parse": auto, "url": raw, "header": {}, "msg": "", "flag": flag}
            return {"parse": 0, "url": "", "header": {}, "msg": "采集地址无效"}
        if not pid.startswith("e|"):
            return {"parse": 0, "url": "", "header": {}, "msg": "无播放内容"}
        p = pid.split("|")
        if len(p) < 3:
            return {"parse": 0, "url": "", "header": {}, "msg": "参数错误"}
        share = _b64d(p[1])
        try:
            idx = int(p[2])
        except Exception:
            idx = 0
        eng = self.q if "quark" in share else self.u
        r = eng.files(share)
        if not r.get("ok"):
            return {"parse": 0, "url": "", "header": {}, "msg": r.get("msg") or "解析失败"}
        files = r.get("files") or []
        if idx < 0 or idx >= len(files):
            return {"parse": 0, "url": "", "header": {}, "msg": "集数超出范围"}
        got = eng.link(files[idx]["ref"])
        if not got.get("ok"):
            return {"parse": 0, "url": "", "header": {}, "msg": got.get("msg") or "取直链失败"}
        return {"parse": 0, "url": got["url"], "header": got.get("header") or {},
                "msg": "", "flag": flag}


_OrigSpider = Spider
class Spider(_OrigSpider):
    def getDependence(self):
        return []
    def destroy(self):
        pass
    def localProxy(self, param):
        return None
    def action(self, action):
        return None
