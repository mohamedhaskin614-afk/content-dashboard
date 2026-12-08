# 业务情报看板

1. 将 Grok 收集的条目 JSON 数组存到 `incoming/items.json`，将包含 `weekly_actions`、`cross_business` 和 `weekly_summary` 的周报 JSON 对象存到 `incoming/weekly.json`。
2. 在仓库根目录运行 `python3 scripts/merge.py`。已处理文件会移入 `incoming/archive/`，解析失败的文件会留在原处。
3. 运行 `git add data.json && git commit -m "Update dashboard" && git push`，由 GitHub Pages 从根目录发布更新。

`data.json` 中的 `https://example.com/...` 都是示例占位链接。正式使用前将 `items` 设为 `[]`，再导入正式条目和周报。
