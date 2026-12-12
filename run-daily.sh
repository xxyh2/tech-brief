#!/usr/bin/env bash
# 科技简报抓取入口：cron 与手动执行都走这里
set -u
cd "$(dirname "$0")" || exit 1
mkdir -p logs
python3 fetch-tech.py "$@" >> logs/cron.log 2>&1