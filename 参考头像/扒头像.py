#!/usr/bin/env python
# 从蝉妈妈公开达人页抽取抖音头像CDN直链并下载到本地 参考头像/
import html
import os
import re
import urllib.request

OUT = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

PAGES = {
    "剧荒不慌": "https://chanmama.com/open/authorRank/Q5hiz2JxKh7ZmyGsYQocRSiS6ksALq9W.html",
    "随心追剧": "https://chanmama.com/open/authorRank/6eXPfx6IxJsRHiEiOFhqoZyHAakuvwpk.html",
    "剧星来咯": "https://chanmama.com/open/authorRank/IiTWFPGkCiFdubtmlX3bmJi6kb2-g7Nh.html",
    "偷点闲蛋黄追剧": "https://chanmama.com/open/authorRank/LddAqZqHR_ASLtJjAwThfw.html",
    "文姬追剧": "https://chanmama.com/open/authorRank/N6qsw9RMPatoKU7lxjKi4g.html",
    "梨大谱追剧": "https://chanmama.com/open/authorRank/W-TiNKNv32maOoVdiSeRQ-2qlxW3gXiS.html",
}

PAT = re.compile(r"https://cdn-images\.chanmama\.com/douyin/avatar/[^\"'\s<>]+")


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def main():
    for name, page in PAGES.items():
        dest = os.path.join(OUT, "%s_头像.jpg" % name)
        if os.path.exists(dest):
            print(name, "已存在, 跳过")
            continue
        try:
            page_html = fetch(page).decode("utf-8", "ignore")
            m = PAT.search(html.unescape(page_html))
            if not m:
                print(name, "未找到头像CDN")
                continue
            img_url = m.group(0)
            data = fetch(img_url)
            with open(dest, "wb") as f:
                f.write(data)
            print(name, "OK", len(data), img_url[:90])
        except Exception as e:
            print(name, "失败:", e)


if __name__ == "__main__":
    main()
