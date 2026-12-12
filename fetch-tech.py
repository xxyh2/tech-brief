#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""科技简报生成器

三个公开接口，都不涉及新闻转载，可对外发布：
  1. GitHub Search API —— 近 7 天新建、star 最高的开源项目
  2. Hacker News 官方 API —— 当前热帖
  3. arXiv API —— AI / 机器学习 / 自然语言处理最新论文

产出：daily/YYYY-MM-DD.md、table/科技简报.csv、logs/run.log
用法：
  python fetch-tech.py                # 今天
  python fetch-tech.py --force        # 覆盖已存在
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CST = timezone(timedelta(hours=8))

CONFIG = {
    "github_days": 7,
    "github_limit": 8,
    "hn_scan": 15,
    "hn_min_score": 80,
    "hn_limit": 8,
    "arxiv_categories": ["cs.AI", "cs.LG", "cs.CL"],
    "arxiv_limit": 8,
    "arxiv_abstract_chars": 240,
    "webhook": "",
    "dirs": {"daily": "daily", "table": "table", "logs": "logs"},
}

UA = {"User-Agent": "tech-brief/1.0 (+local)", "Accept": "*/*"}
CSV_HEADER = ["日期", "分类", "标题", "链接", "备注"]

DIRS = CONFIG["dirs"]
LOG_FILE = ""


def now_str() -> str:
    return datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S")


def today_str() -> str:
    return datetime.now(CST).strftime("%Y-%m-%d")


def abs_path(rel: str) -> str:
    return os.path.join(BASE_DIR, rel)


def log(msg: str, level: str = "INFO") -> None:
    line = f"[{now_str()}] [{level}] {msg}"
    print(line, flush=True)
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def http_get(url: str, timeout: int = 25) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def clean(text: str | None, limit: int | None = None) -> str:
    text = re.sub(r"<[^>]+>", "", text or "")
    text = re.sub(r"\s+", " ", text).strip()
    if limit and len(text) > limit:
        text = text[:limit].rstrip() + "…"
    return text


# ---------------- 三个数据源 ----------------

def get_github(since: str) -> tuple[list[dict], str]:
    q = urllib.parse.quote(f"created:>{since}", safe="")
    url = (f"https://api.github.com/search/repositories"
           f"?q={q}&sort=stars&order=desc&per_page={CONFIG['github_limit'] * 2}")
    try:
        data = json.loads(http_get(url).decode("utf-8"))
    except Exception as e:
        return [], f"GitHub：{type(e).__name__}: {e}"
    items = []
    for it in data.get("items", []):
        name = it.get("full_name", "")
        if name.lower().split("/")[-1].startswith("awesome"):
            continue          # 跳过 awesome 列表，信息量低
        items.append({
            "title": name,
            "url": it.get("html_url", ""),
            "stars": it.get("stargazers_count", 0),
            "lang": it.get("language") or "",
            "desc": clean(it.get("description")),
        })
        if len(items) >= CONFIG["github_limit"]:
            break
    return items, ""


def get_hn() -> tuple[list[dict], str]:
    try:
        ids = json.loads(http_get("https://hacker-news.firebaseio.com/v0/topstories.json").decode())
    except Exception as e:
        return [], f"HN：{type(e).__name__}: {e}"
    out, errs = [], 0
    for sid in ids[: CONFIG["hn_scan"]]:
        try:
            it = json.loads(http_get(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json", 15).decode())
        except Exception:
            errs += 1
            continue
        if not it or it.get("type") != "story" or it.get("deleted"):
            continue
        out.append({
            "title": clean(it.get("title")),
            "url": it.get("url") or f"https://news.ycombinator.com/item?id={sid}",
            "score": it.get("score", 0),
            "comments": it.get("descendants", 0),
            "hn": f"https://news.ycombinator.com/item?id={sid}",
        })
    out.sort(key=lambda x: x["score"], reverse=True)
    out = [x for x in out if x["score"] >= CONFIG["hn_min_score"]][: CONFIG["hn_limit"]]
    return out, (f"HN：{errs} 条详情拉取失败" if errs else "")


NS = {"a": "http://www.w3.org/2005/Atom"}


def get_arxiv() -> tuple[list[dict], str]:
    cats = "+OR+".join(f"cat:{c}" for c in CONFIG["arxiv_categories"])
    url = (f"https://export.arxiv.org/api/query?search_query={cats}"
           f"&sortBy=submittedDate&sortOrder=descending&max_results={CONFIG['arxiv_limit']}")
    try:
        root = ET.fromstring(http_get(url))
    except Exception as e:
        return [], f"arXiv：{type(e).__name__}: {e}"
    items = []
    for e in root.findall("a:entry", NS):
        title = clean(e.findtext("a:title", default="", namespaces=NS))
        summary = clean(e.findtext("a:summary", default="", namespaces=NS),
                        CONFIG["arxiv_abstract_chars"])
        link = e.findtext("a:id", default="", namespaces=NS)
        authors = [clean(a.findtext("a:name", default="", namespaces=NS))
                   for a in e.findall("a:author", NS)][:4]
        published = clean(e.findtext("a:published", default="", namespaces=NS))
        items.append({"title": title, "summary": summary, "url": link,
                      "authors": authors, "published": published})
    return items, ""


# ---------------- 渲染 ----------------

def build_github(items: list[dict]) -> list[str]:
    if not items:
        return ["（本节暂无数据）", ""]
    lines = []
    for i, it in enumerate(items, 1):
        meta = f"★{it['stars']:,}"
        if it["lang"]:
            meta += f" · {it['lang']}"
        lines.append(f"{i}. **[{it['title']}]({it['url']})** {meta}")
        if it["desc"]:
            lines.append(f"   {it['desc']}")
    lines.append("")
    return lines


def build_hn(items: list[dict]) -> list[str]:
    if not items:
        return ["（本节暂无数据）", ""]
    lines = []
    for i, it in enumerate(items, 1):
        lines.append(f"{i}. **[{it['title']}]({it['url']})** ⬆{it['score']} · "
                     f"[{it['comments']} 条讨论]({it['hn']})")
    lines.append("")
    return lines


def build_arxiv(items: list[dict]) -> list[str]:
    if not items:
        return ["（本节暂无数据）", ""]
    lines = []
    for i, it in enumerate(items, 1):
        authors = "、".join(it["authors"])
        lines.append(f"{i}. **[{it['title']}]({it['url']})**")
        if authors:
            lines.append(f"   作者：{authors}")
        if it["summary"]:
            lines.append(f"   摘要：{it['summary']}")
    lines.append("")
    return lines


def render(gh: list[dict], hn: list[dict], ax: list[dict], problems: list[str]) -> str:
    lines = [f"# 科技简报 · {today_str()}", ""]
    lines += ["## 一、开源新项目（GitHub 近 7 天新建，按 star 排序）", ""]
    lines += build_github(gh)
    lines += ["## 二、技术热帖（Hacker News）", ""]
    lines += build_hn(hn)
    lines += ["## 三、AI 新论文（arXiv）", ""]
    lines += build_arxiv(ax)
    lines += ["---", ""]
    if problems:
        lines.append(f"- 部分数据获取失败：{'；'.join(problems)}")
    lines.append("- 数据来源：GitHub Search API、Hacker News API、arXiv API")
    lines.append("- 说明：仅聚合公开接口返回的标题、链接与摘要，内容版权归原作者；"
                 "不含时政、经济等新闻信息")
    lines.append(f"- 生成时间：{now_str()}")
    return "\n".join(lines) + "\n"


def write_csv(date_str: str, rows: list[tuple[str, str, str, str]]) -> None:
    path = abs_path(f"{DIRS['table']}/科技简报.csv")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    existing: list[list[str]] = []
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            for r in reader:
                if r and r[0] != date_str:
                    existing.append(r)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(CSV_HEADER)
        for r in existing:
            w.writerow(r + [""] * (5 - len(r)))
        for cat, title, url, note in rows:
            w.writerow([date_str, cat, title, url, note])


def send_webhook(text: str) -> None:
    url = (CONFIG.get("webhook") or "").strip()
    if not url:
        return
    payload = ({"msg_type": "text", "content": {"text": text}}
               if "feishu" in url else {"msgtype": "text", "text": {"content": text}})
    try:
        req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=15).read()
    except Exception as e:
        log(f"webhook 推送失败：{e}", "WARN")


def main() -> int:
    global LOG_FILE
    parser = argparse.ArgumentParser(description="生成科技简报")
    parser.add_argument("--date", default=today_str())
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    for d in DIRS.values():
        os.makedirs(abs_path(d), exist_ok=True)
    LOG_FILE = abs_path(f"{DIRS['logs']}/run.log")

    md_rel = f"{DIRS['daily']}/{args.date}.md"
    if os.path.exists(abs_path(md_rel)) and not args.force:
        log(f"{args.date} 简报已存在，跳过")
        return 0

    since = (datetime.now(CST) - timedelta(days=CONFIG["github_days"])).strftime("%Y-%m-%d")
    log(f"开始生成 {args.date} 科技简报")

    gh, e1 = get_github(since)
    log(f"GitHub：{len(gh)} 条")
    hn, e2 = get_hn()
    log(f"Hacker News：{len(hn)} 条")
    ax, e3 = get_arxiv()
    log(f"arXiv：{len(ax)} 条")

    problems = [e for e in (e1, e2, e3) if e]
    if not (gh or hn or ax):
        log("三个源全部失败", "ERROR")
        send_webhook(f"【科技简报生成失败】{args.date}\n" + "；".join(problems))
        return 2
    for p in problems:
        log(p, "WARN")

    content = render(gh, hn, ax, problems)
    with open(abs_path(md_rel), "w", encoding="utf-8") as f:
        f.write(content)
    log(f"已写入 {md_rel}")

    rows = []
    rows += [("开源新项目", it["title"], it["url"],
              f"★{it['stars']} {it['lang']}".strip()) for it in gh]
    rows += [("技术热帖", it["title"], it["url"], f"{it['score']} 分") for it in hn]
    rows += [("AI 论文", it["title"], it["url"], "、".join(it["authors"][:2])) for it in ax]
    write_csv(args.date, rows)
    log(f"已写入表格 {len(rows)} 行")
    return 0


if __name__ == "__main__":
    sys.exit(main())