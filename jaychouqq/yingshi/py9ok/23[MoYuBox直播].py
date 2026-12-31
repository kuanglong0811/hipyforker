# -*- coding: utf-8 -*-
import gzip
import zlib
import http.client
import http.cookiejar
import json
import re
import ssl
import time
import urllib.parse
import urllib.request

try:
    import requests
except Exception:
    requests = None

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

HOST = "https://myds.momo.xx.kg/box/"
UA = ("Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36")
SKIP_GROUPS = {"自定义源", "testtmp1", "testtmp2", "testtmp3", "我的源"}
PAGE_SIZE = 60


class Spider(BaseSpider):
    def __init__(self):
        self.password = ""
        self._cache = None
        self._cache_at = 0
        self._unlocked = {}
        self._opener = None
        self._session = None

    def getName(self):
        return "MoYuBox直播"

    def init(self, extend=""):
        self.password = ""
        if isinstance(extend, dict):
            for k in ("pass", "password", "pwd"):
                if extend.get(k):
                    self.password = str(extend[k])
                    break
        elif extend:
            text = str(extend).strip()
            try:
                obj = json.loads(text)
                if isinstance(obj, dict):
                    for k in ("pass", "password", "pwd"):
                        if obj.get(k):
                            self.password = str(obj[k])
                            break
                elif obj:
                    self.password = str(obj)
            except Exception:
                self.password = text
        return None

    def _get_opener(self):
        if self._opener is None:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            self._opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
                urllib.request.HTTPSHandler(context=ctx))
        return self._opener

    def _request(self, url, data=None, timeout=25):
        headers = {"User-Agent": UA, "Referer": HOST + "index.php"}
        if requests is not None:
            if self._session is None:
                self._session = requests.Session()
            if data is not None:
                resp = self._session.post(url, data=data, headers=headers,
                                          timeout=timeout, verify=False)
            else:
                resp = self._session.get(url, headers=headers,
                                         timeout=timeout, verify=False)
            resp.encoding = "utf-8"
            return resp.text
        headers["Accept-Encoding"] = "gzip"
        if data is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        req = urllib.request.Request(url, data=data, headers=headers)
        try:
            with self._get_opener().open(req, timeout=timeout) as resp:
                raw = resp.read()
        except http.client.IncompleteRead as exc:
            raw = exc.partial or b""
        if raw[:2] == b"\x1f\x8b":
            try:
                raw = zlib.decompressobj(31).decompress(raw)
            except Exception:
                pass
        return raw.decode("utf-8", "ignore")

    @staticmethod
    def _parse_array(text, key):
        idx = text.find(key + ":")
        if idx < 0:
            return []
        start = text.find("[", idx)
        if start < 0:
            return []
        try:
            value, _ = json.JSONDecoder().raw_decode(text[start:])
            return value if isinstance(value, list) else []
        except Exception:
            return []

    def _load(self):
        now = time.time()
        if self._cache is not None and now - self._cache_at < 300:
            return self._cache
        try:
            text = self._request(HOST + "index.php")
        except Exception:
            text = ""
        groups = self._parse_array(text, "groups")
        channels = self._parse_array(text, "channels")
        self._cache = (groups, channels)
        self._cache_at = now
        return self._cache

    def _unlock_group(self, gid):
        if gid in self._unlocked:
            return self._unlocked[gid]
        result = []
        if self.password:
            try:
                body = urllib.parse.urlencode(
                    {"action": "unlock_group", "gid": gid,
                     "pass": self.password}).encode()
                text = self._request(HOST + "api.php", data=body)
                obj = json.loads(text)
                if obj.get("ok") and isinstance(obj.get("channels"), list):
                    result = obj["channels"]
            except Exception:
                result = []
        self._unlocked[gid] = result
        return result

    def _groups(self):
        groups, _ = self._load()
        locked = [g for g in groups if g.get("locked")]
        normal = [g for g in groups
                  if not g.get("locked") and g.get("name") not in SKIP_GROUPS]
        return normal + locked

    def _channels_of(self, gid):
        groups, channels = self._load()
        group = next((g for g in groups if g.get("id") == gid), None)
        if group and group.get("locked"):
            return self._unlock_group(gid)
        return [c for c in channels if c.get("groupId") == gid]

    @staticmethod
    def _vod(group, channel):
        return {
            "vod_id": "%s|%s" % (group.get("id", ""), channel.get("id", "")),
            "vod_name": channel.get("name", ""),
            "vod_pic": channel.get("logo", "") or "",
            "vod_remarks": group.get("name", ""),
        }

    def homeContent(self, filter=False):
        classes = [{"type_id": g.get("id", ""), "type_name": g.get("name", "")}
                   for g in self._groups()]
        return {"class": classes, "filters": {},
                "list": self.homeVideoContent()["list"]}

    def homeVideoContent(self):
        groups = self._groups()
        result = []
        for group in groups:
            if group.get("locked"):
                continue
            for channel in self._channels_of(group.get("id", ""))[:10]:
                result.append(self._vod(group, channel))
            if result:
                break
        return {"list": result}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1
        groups, _ = self._load()
        group = next((g for g in groups if g.get("id") == tid),
                     {"id": tid, "name": ""})
        channels = self._channels_of(tid)
        if group.get("locked") and not channels:
            hint = ("需要在配置 ext 中填写解锁密码"
                    if not self.password else "解锁失败，密码不正确")
            return {"list": [{"vod_id": tid + "|__locked__",
                              "vod_name": hint, "vod_pic": "",
                              "vod_remarks": group.get("name", "")}],
                    "page": 1, "pagecount": 1, "limit": PAGE_SIZE, "total": 1}
        total = len(channels)
        pagecount = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        start = (page - 1) * PAGE_SIZE
        items = [self._vod(group, c)
                 for c in channels[start:start + PAGE_SIZE]]
        return {"list": items, "page": page, "pagecount": pagecount,
                "limit": PAGE_SIZE, "total": total}

    def detailContent(self, ids):
        result = []
        groups, _ = self._load()
        group_map = {g.get("id"): g for g in groups}
        if isinstance(ids, str):
            ids = [x for x in ids.split(",") if x]
        for vod_id in ids or []:
            parts = str(vod_id).split("|", 1)
            if len(parts) != 2:
                continue
            gid, ch_id = parts
            group = group_map.get(gid, {"id": gid, "name": ""})
            if ch_id == "__locked__":
                result.append({
                    "vod_id": vod_id, "vod_name": group.get("name", ""),
                    "vod_pic": "", "type_name": "直播",
                    "vod_content": "在配置 ext 中填写 {\"pass\":\"密码\"} 后刷新",
                    "vod_play_from": "MoYuBox", "vod_play_url": "提示$"})
                continue
            channel = next((c for c in self._channels_of(gid)
                            if c.get("id") == ch_id), None)
            if not channel:
                continue
            plays = []
            for src in channel.get("sources") or []:
                url = src.get("play_url") or src.get("ext_url") or ""
                if url:
                    name = re.sub(r"[$#]", " ", src.get("name") or "线路")
                    plays.append("%s$%s" % (name, url))
            result.append({
                "vod_id": vod_id,
                "vod_name": channel.get("name", ""),
                "vod_pic": channel.get("logo", "") or "",
                "type_name": group.get("name", ""),
                "vod_remarks": "直播",
                "vod_content": channel.get("name", ""),
                "vod_play_from": "MoYuBox",
                "vod_play_url": "#".join(plays),
            })
        return {"list": result}

    def searchContent(self, key, quick, pg="1"):
        keyword = str(key or "").lower()
        result = []
        for group in self._groups():
            for channel in self._channels_of(group.get("id", "")):
                if keyword in str(channel.get("name", "")).lower():
                    result.append(self._vod(group, channel))
                    if len(result) >= 100:
                        return {"list": result}
        return {"list": result}

    def playerContent(self, flag, id, vipFlags):
        return {"parse": 0, "playUrl": "", "url": id or "",
                "header": {"User-Agent": UA, "Referer": HOST + "index.php"}}

    def liveContent(self, url):
        return {}

    def localProxy(self, param):
        return [404, "text/plain", b"", None]

    def action(self, action):
        return {}

    def getDependence(self):
        return []

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|ts)(\?|$)", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        self._cache = None
        self._unlocked = {}
        return None
