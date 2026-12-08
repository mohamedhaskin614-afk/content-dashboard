"""Merge Grok exports into the dashboard and archive the processed exports."""

import json
import re
import sys
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = ("id", "line", "section", "title", "source_url")
WEEKLY_FIELDS = ("weekly_actions", "cross_business", "weekly_summary")
FENCE = re.compile(r"^[ \t]*```(?:json)?[ \t]*\r?\n(.*?)^[ \t]*```[ \t]*\r?$", re.I | re.M | re.S)


def read_export(path, expected_type):
    body = path.read_text(encoding="utf-8-sig")
    decoder = json.JSONDecoder()
    try:
        payload = decoder.decode(body.strip())
    except ValueError:
        for match in FENCE.finditer(body):
            try:
                payload = decoder.decode(match.group(1).strip())
            except ValueError:
                continue
            if isinstance(payload, expected_type):
                return payload

        # Skip over complete JSON values so a nested array or object is never
        # mistaken for the top-level payload inside otherwise valid JSON.
        offset = 0
        while match := re.search(r"[\[{]", body[offset:]):
            start = offset + match.start()
            try:
                payload, offset = decoder.raw_decode(body, start)
            except ValueError:
                offset = start + 1
                continue
            if isinstance(payload, expected_type):
                return payload
        raise ValueError("找不到符合格式的 JSON") from None
    if not isinstance(payload, expected_type):
        raise ValueError("顶层 JSON 类型不符合预期")
    return payload


def summary_key(summary):
    if not isinstance(summary, dict):
        return None
    week, line = summary.get("week"), summary.get("line")
    if all(isinstance(value, str) and value.strip() for value in (week, line)):
        return week, line
    return None


def save_data(path, data):
    file = NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    temporary = Path(file.name)
    try:
        with file:
            json.dump(data, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.write("\n")
        temporary.chmod(path.stat().st_mode & 0o777)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def archive_export(path, today):
    folder = path.parent / "archive"
    folder.mkdir(exist_ok=True)
    base = f"{path.stem}-{today}"
    backup = folder / f"{base}{path.suffix}"
    serial = 2
    while backup.exists():
        backup = folder / f"{base}-{serial}{path.suffix}"
        serial += 1
    path.rename(backup)


def main():
    added = skipped = warnings = 0
    failed = False
    processed = []
    today = date.today().isoformat()
    data_path = ROOT / "data.json"

    def warn(message):
        nonlocal warnings
        warnings += 1
        print(f"警告：{message}", file=sys.stderr)

    try:
        data = json.loads(data_path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or any(
            not isinstance(data.get(key, []), list) for key in ("items", *WEEKLY_FIELDS)
        ):
            raise ValueError("data.json 必须是对象，items 和周报字段必须为数组")

        items = data.setdefault("items", [])
        seen = {item["id"] for item in items if isinstance(item, dict) and isinstance(item.get("id"), str)}
        items_path = ROOT / "incoming" / "items.json"
        if items_path.exists():
            try:
                incoming = read_export(items_path, list)
            except (OSError, ValueError) as error:
                warn(f"items.json：{error}，已保留原文件")
                failed = True
            else:
                for position, item in enumerate(incoming, 1):
                    missing = [key for key in REQUIRED if not isinstance(item, dict)
                               or not isinstance(item.get(key), str) or not item[key].strip()]
                    if missing:
                        warn(f"items.json 第 {position} 条缺少有效必填字段：{', '.join(missing)}")
                        skipped += 1
                    elif item["id"] in seen:
                        skipped += 1
                    else:
                        items.append(item)
                        seen.add(item["id"])
                        added += 1
                processed.append(items_path)

        weekly_path = ROOT / "incoming" / "weekly.json"
        if weekly_path.exists():
            try:
                weekly = read_export(weekly_path, dict)
                if any(not isinstance(weekly.get(key), list) for key in WEEKLY_FIELDS):
                    raise ValueError("周报必须包含 weekly_actions、cross_business 和 weekly_summary 数组")
            except (OSError, ValueError) as error:
                warn(f"weekly.json：{error}，已保留原文件")
                failed = True
            else:
                for key in ("weekly_actions", "cross_business"):
                    data[key] = weekly[key]
                history = data.setdefault("weekly_summary", [])
                positions = {key: index for index, summary in enumerate(history) if (key := summary_key(summary))}
                for position, summary in enumerate(weekly["weekly_summary"], 1):
                    key = summary_key(summary)
                    if key is None:
                        warn(f"weekly.json 第 {position} 条综述缺少 week 或 line")
                    elif key in positions:
                        history[positions[key]] = summary
                    else:
                        positions[key] = len(history)
                        history.append(summary)
                processed.append(weekly_path)

        if processed or not failed:
            data["updated_at"] = today
            save_data(data_path, data)
    except (OSError, ValueError) as error:
        warn(f"data.json：{error}，导入文件未归档")
        added = 0
        failed = True
    else:
        for path in processed:
            try:
                archive_export(path, today)
            except OSError as error:
                warn(f"{path.name} 已合并，归档失败：{error}")
                failed = True

    print(f"新增 {added} 条，跳过 {skipped} 条，警告 {warnings} 条。")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
