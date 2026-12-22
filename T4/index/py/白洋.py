# -*- coding: utf-8 -*-
"""
白羊影院 (https://www.cnbaoyuan.com/) — OK影视 / 影视仓 通用 Python Spider
适用于 OK影视 / FongMi / 影视仓 base.spider 规范
"""

import json
import re
from urllib.parse import quote

from base.spider import Spider


HOST = "https://www.cnbaoyuan.com"
UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"


# ---------------- 正则 ----------------
_RE_CARD_BLOCK = re.compile(
    r'<a\b[^>]*?\bhref="/cnbvod/(?P<vid>\d+)\.html"(?P<attrs>[^>]*)>((?:(?!<a\b).)*?)</a>',
    re.I | re.S,
)
_RE_TITLE_ATTR = re.compile(r'\btitle="([^"]+)"')
_RE_PIC_ATTR = re.compile(r'\bdata-original="([^"]+)"')
_RE_REMARK = re.compile(r'<span[^>]*class="[^"]*pic-text[^"]*"[^>]*>([^<]+)</span>')

_RE_H1 = re.compile(r'<h1[^>]*>([^<]+)</h1>')
_RE_OG_IMAGE = re.compile(r'<meta\s+property="og:image"\s+content="([^"]+)"')
_RE_META_DESC = re.compile(r'<meta\s+name="description"\s+content="([^"]+)"')
_RE_TYPE = re.compile(r'分类：</span>\s*<a[^>]*>([^<]+)</a>')
_RE_AREA = re.compile(r'地区：</span>\s*<a[^>]*>([^<]+)</a>')
_RE_YEAR = re.compile(r'年份：</span>\s*<a[^>]*>([^<]+)</a>')
_RE_ACTOR = re.compile(r'主演：</span>(.*?)</p>', re.S)
_RE_DIRECTOR = re.compile(r'导演：</span>(.*?)</p>', re.S)
_RE_CONTENT = re.compile(r'<span[^>]*class="[^"]*sketch content[^"]*"[^>]*>(.*?)</span>', re.S)

_RE_TAB = re.compile(r'<a\s+href="#(playlist\d+)"[^>]*data-toggle="tab"[^>]*>([^<]+)</a>')
_RE_PLAYLIST_BLOCK = re.compile(r'<div\s+id="(playlist\d+)"[^>]*>(.*?)</div>', re.S)
_RE_EPISODE = re.compile(
    r'<a\b[^>]*?\bhref="(/cnbplayer/\d+-\d+-\d+\.html)"[^>]*?>((?:(?!<a\b).)*?)</a>',
    re.I | re.S,
)
_RE_TITLE_IN_TAG = re.compile(r'\btitle="([^"]+)"')

_RE_NOW = re.compile(r'var\s+now\s*=\s*"([^"]+)"')
_RE_M3U8 = re.compile(r'(https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*)', re.I)
_RE_MP4 = re.compile(r'(https?://[^\s"\'<>]+\.mp4[^\s"\'<>]*)', re.I)

_RE_STRIP = re.compile(r'<[^>]+>')
_RE_SPACE = re.compile(r'\s+')


# ---------------- 分类 ----------------
CLASSES = [
    {"type_id": "0",  "type_name": "精选"},
    {"type_id": "1",  "type_name": "电影"},
    {"type_id": "2",  "type_name": "电视剧"},
    {"type_id": "3",  "type_name": "综艺"},
    {"type_id": "4",  "type_name": "动漫"},
    {"type_id": "30", "type_name": "短剧"},
    {"type_id": "5",  "type_name": "动作片"},
    {"type_id": "6",  "type_name": "爱情片"},
    {"type_id": "7",  "type_name": "科幻片"},
    {"type_id": "8",  "type_name": "恐怖片"},
    {"type_id": "9",  "type_name": "战争片"},
    {"type_id": "10", "type_name": "喜剧片"},
    {"type_id": "11", "type_name": "纪录片"},
    {"type_id": "12", "type_name": "剧情片"},
    {"type_id": "13", "type_name": "国产剧"},
    {"type_id": "14", "type_name": "港剧"},
    {"type_id": "15", "type_name": "欧美剧"},
    {"type_id": "16", "type_name": "韩剧"},
    {"type_id": "28", "type_name": "悬疑片"},
    {"type_id": "29", "type_name": "犯罪片"},
    {"type_id": "32", "type_name": "台湾剧"},
    {"type_id": "33", "type_name": "日本剧"},
    {"type_id": "34", "type_name": "海外剧"},
    {"type_id": "42", "type_name": "泰剧"},
    {"type_id": "45", "type_name": "国产综艺"},
    {"type_id": "46", "type_name": "日韩综艺"},
    {"type_id": "47", "type_name": "港台综艺"},
    {"type_id": "48", "type_name": "欧美综艺"},
    {"type_id": "49", "type_name": "国产动漫"},
    {"type_id": "50", "type_name": "日韩动漫"},
    {"type_id": "51", "type_name": "欧美动漫"},
    {"type_id": "52", "type_name": "动漫电影"},
    {"type_id": "53", "type_name": "港台动漫"},
    {"type_id": "54", "type_name": "海外动漫"},
    {"type_id": "55", "type_name": "预告"},
    {"type_id": "60", "type_name": "亚洲剧"},
    {"type_id": "61", "type_name": "有声动漫"},
    {"type_id": "62", "type_name": "女频恋爱"},
    {"type_id": "63", "type_name": "反转爽剧"},
    {"type_id": "64", "type_name": "脑洞悬疑"},
    {"type_id": "65", "type_name": "年代穿越"},
    {"type_id": "66", "type_name": "古装仙侠"},
    {"type_id": "67", "type_name": "现代都市"},
    {"type_id": "69", "type_name": "爽文短剧"},
]


class Spider(Spider):

    def init(self, extend=""):
        self.extend = extend or ""
        self.headers = {
            "User-Agent": UA,
            "Referer": HOST + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }

    # ================= 网络 =================
    def _fetch(self, url, timeout=8000, referer=None):
        h = dict(self.headers)
        if referer:
            h["Referer"] = referer
        opts = {"timeout": timeout, "headers": h}
        try:
            r = self.net.req(url, opts)
        except Exception:
            return ""
        if r.get("error"):
            return ""
        code = r.get("code", 0)
        if not (200 <= code < 300):
            return ""
        content = r.get("content", "")
        if isinstance(content, bytes):
            try:
                content = content.decode("utf-8", "ignore")
            except Exception:
                content = ""
        return content or ""

    # ================= 工具 =================
    def _strip(self, s):
        return _RE_SPACE.sub(' ', _RE_STRIP.sub('', s or '')).strip()

    def _fix_pic(self, url):
        if not url:
            return ""
        url = url.strip()
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("http"):
            return url
        if url.startswith("/"):
            return HOST + url
        return HOST + "/" + url

    def _proxy_img(self, url):
        if not url:
            return ""
        return self._fix_pic(url) + "@Referer=" + HOST + "/"

    def _list_url(self, tid, page):
        if page <= 1:
            return f"{HOST}/cnblist/{tid}.html"
        return f"{HOST}/cnblist/{tid}-{page}.html"

    def _is_verify(self, html):
        if not html:
            return False
        if "系统安全验证" in html or "验证码不正确" in html:
            return True
        if "vdimgck" in html:
            return True
        return False

    def _ep_num(self, name):
        m = re.search(r'(\d+)', name or '')
        if m:
            try:
                return int(m.group(1))
            except Exception:
                pass
        return 99999

    # ================= 卡片解析 =================
    def _parse_cards(self, html):
        if not html:
            return []
        vods = []
        seen = set()
        for m in _RE_CARD_BLOCK.finditer(html):
            vid = m.group("vid")
            attrs = m.group("attrs") or ""
            inner = m.group(3) or ""
            if vid in seen:
                continue
            tm = _RE_TITLE_ATTR.search(attrs)
            pm = _RE_PIC_ATTR.search(attrs)
            if not tm or not pm:
                continue
            seen.add(vid)
            remark = "HD"
            rm = _RE_REMARK.search(inner)
            if rm:
                r = rm.group(1).strip()
                if r:
                    remark = r
            vods.append({
                "vod_id": vid,
                "vod_name": tm.group(1).strip(),
  
