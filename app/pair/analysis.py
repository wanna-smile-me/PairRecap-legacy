"""Normalize private-chat exports and compute explicit, reproducible pair facts.

This is a separate workflow from the upstream group Analysis/Plan/Scene contract.
No group rankings or inferred relationship/personality scores are reused here.
"""
from __future__ import annotations

import csv
import io
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from statistics import median

TZ = timezone(timedelta(hours=8))
MAX_MESSAGES = 500_000
SESSION_SECONDS = 30 * 60
HEADER = re.compile(r"^(\d{4}[-/]\d{1,2}[-/]\d{1,2})[ T](\d{1,2}:\d{2}(?::\d{2})?)\s+(.+?)\s*$")
EMOJI = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
STOPWORDS = frozenset("这个 那个 什么 怎么 就是 真的 一个 一起 这里 那里 这样 那样 自己 知道 觉得 今天 明天 昨天 已经 还是 然后 所以 因为 可以 没有 不是 但是 我们 你们 他们 现在 时候 可能 一下 好的 哈哈 哈哈哈 嗯嗯 图片 表情 语音 视频 文件 分享 链接".split())


@dataclass(frozen=True, slots=True)
class Message:
    sender: str
    name: str
    time: datetime
    text: str
    kind: str = "text"
    identity: str = ""


def timestamp(value) -> datetime:
    if value is None or isinstance(value, bool):
        raise ValueError("缺少时间")
    if isinstance(value, (int, float)) or re.fullmatch(r"\d+(?:\.\d+)?", str(value).strip()):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("时间无效")
        if number > 100_000_000_000:
            number /= 1000
        return datetime.fromtimestamp(number, TZ)
    text = str(value).strip().replace("/", "-").replace("Z", "+00:00")
    # QQ TXT commonly uses unpadded month/day/hour values.
    match = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})[ T](\d{1,2}):(\d{2})(?::(\d{2}))?", text)
    if match:
        dt = datetime(*[int(part or 0) for part in match.groups()], tzinfo=TZ)
    else:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def text_and_kind(row):
    content = row.get("text", row.get("content", row.get("message", row.get("elements", ""))))
    if isinstance(content, dict):
        content = content.get("text", content.get("elements", ""))
    kind = str(row.get("kind") or row.get("type") or "text").lower()
    if row.get("_pair_chatlab"):
        kind = {0: "text", 1: "image", 2: "audio", 3: "video", 4: "file", 5: "sticker", 25: "text"}.get(row.get("type"), "other")
    if isinstance(content, list):
        texts, kinds = [], []
        native_fields = {"picElement": "image", "pttElement": "audio", "videoElement": "video", "fileElement": "file", "faceElement": "face", "marketFaceElement": "sticker"}
        for element in content:
            if not isinstance(element, dict):
                continue
            data = element.get("data") or {}
            if isinstance(element.get("textElement"), dict):
                texts.append(str(element["textElement"].get("content") or ""))
            elif element.get("type") == "text":
                texts.append(str(data.get("text", "")) if isinstance(data, dict) else str(data))
            else:
                found = next((v for k, v in native_fields.items() if k in element), None)
                segment = str(element.get("type") or "other")
                kinds.append(found or {"record": "audio", "mface": "sticker"}.get(segment, segment))
        return "".join(texts), next((k for k in kinds if k in {"image", "audio", "video", "file", "face", "sticker"}), "text")
    if isinstance(content, (dict, tuple)):
        raise ValueError("消息正文格式不支持")
    text = str(content or "")
    placeholders = {"[图片]": "image", "[表情]": "sticker", "[语音]": "audio", "[视频]": "video", "[文件]": "file"}
    if text.strip() in placeholders:
        return "", placeholders[text.strip()]
    if kind in {"image", "audio", "video", "file", "face", "sticker"}:
        return "", kind  # Media filenames, XML and URLs are not spoken words.
    return text, kind if kind in {"text", "image", "audio", "video", "file", "face", "sticker"} else "other"


def txt_rows(content):
    current = None
    for line in content.splitlines():
        match = HEADER.match(line)
        if match:
            if current:
                yield current
            date, clock, sender = match.groups()
            ident = re.fullmatch(r"(.*?)\s*[（(](\d{4,24}|[^()（）\s]+@[^()（）\s]+)[）)]", sender)
            current = {"time": date + " " + clock, "sender": ident.group(2) if ident else sender,
                       "name": ident.group(1).strip() if ident else sender, "text": ""}
        elif current is not None:
            current["text"] += ("\n" if current["text"] else "") + line
    if current:
        yield current


def parse(content: str, file_format: str = "json") -> tuple[list[Message], dict]:
    content = content.lstrip("\ufeff").strip()
    if not content:
        raise ValueError("聊天记录是空的")
    member_names, chatlab = {}, False
    try:
        if file_format == "txt":
            rows = txt_rows(content)
        elif file_format == "csv":
            delimiter = "\t" if "\t" in content.splitlines()[0] else ","
            rows = csv.DictReader(io.StringIO(content), delimiter=delimiter)
        elif file_format in {"jsonl", "ndjson"}:
            rows = [json.loads(line) for line in content.splitlines() if line.strip() and not line.lstrip().startswith("#")]
        elif file_format == "json":
            raw = json.loads(content)
            if isinstance(raw, dict):
                meta = raw.get("meta") or {}
                if not isinstance(meta, dict):
                    raise ValueError("聊天元信息 meta 必须是对象")
                if meta.get("type") == "group":
                    raise ValueError("请导出私聊记录；ChatLab 文件的 meta.type 应为 private")
                chatlab = "chatlab" in raw
                member_names = {str(m.get("platformId")): str(m.get("accountName") or m.get("platformId"))
                                for m in raw.get("members", []) if isinstance(m, dict)}
                raw = raw.get("messages", raw.get("msgList", raw.get("data", raw)))
                if isinstance(raw, dict):
                    raw = raw.get("messages", raw.get("msgList", raw))
            if not isinstance(raw, list):
                raise ValueError("JSON 需要是消息数组，或带 messages / msgList 的对象")
            rows = raw
        else:
            raise ValueError("请选择 JSON、JSONL、CSV 或 QQ TXT 记录")
    except (json.JSONDecodeError, csv.Error) as error:
        raise ValueError("文件格式不正确，请检查 JSON / JSONL / CSV 结构") from error
    messages, seen = [], set()
    invalid = system = duplicate = 0
    try:
        for index, row in enumerate(rows):
            if index >= MAX_MESSAGES:
                raise ValueError("单次最多处理 50 万条消息，请按年度拆分记录")
            if not isinstance(row, dict):
                invalid += 1
                continue
            if row.get("_type") == "header":
                meta = row.get("meta") or {}
                if not isinstance(meta, dict):
                    raise ValueError("聊天元信息 meta 必须是对象")
                if meta.get("type") == "group":
                    raise ValueError("请导出私聊记录；ChatLab 文件的 meta.type 应为 private")
                chatlab = "chatlab" in row
                continue
            if row.get("_type") == "member":
                member_names[str(row.get("platformId"))] = str(row.get("accountName") or row.get("platformId"))
                continue
            if file_format == "csv":
                aliases = {"发送者": "sender", "昵称": "name", "时间": "time", "内容": "text",
                           "CreateTime": "timestamp", "StrTime": "time", "StrContent": "text", "MsgSvrID": "message_id"}
                row = {aliases.get(key, key): value for key, value in row.items()}
                if not row.get("sender") and row.get("IsSender") in {"0", "1"}:
                    row["sender"] = "me" if row["IsSender"] == "1" else "peer"
                    if row.get("Type"):
                        row["kind"] = {"1": "text", "3": "image", "34": "audio", "43": "video", "47": "sticker", "49": "file", "10000": "system"}.get(row["Type"], "other")
            if chatlab:
                row = {**row, "_pair_chatlab": True}
            if row.get("chatType") == 2 or row.get("message_type") == "group":
                raise ValueError("这是群聊记录；请导入与一个人的私聊，避免把群内互动当作二人对话")
            if (row.get("kind") == "system" or row.get("type") == "system" or row.get("msgType") == 5
                    or row.get("sender") == "SYSTEM" or chatlab and row.get("type") in {80, 81}):
                system += 1
                continue
            try:
                sender = row.get("sender") or {}
                if isinstance(sender, dict):
                    key = sender.get("user_id") or sender.get("uin") or sender.get("id") or sender.get("uid") or sender.get("name") or sender.get("nickname")
                    name = sender.get("nickname") or sender.get("name") or key
                else:
                    key = name = sender
                key = row.get("sender_id") or row.get("senderId") or row.get("senderUin") or row.get("senderUid") or key
                name = row.get("name") or row.get("accountName") or row.get("sendNickName") or member_names.get(str(key)) or name or key
                if key is None or isinstance(key, (list, dict, bool)) or not str(key).strip() or str(key) == "0":
                    raise ValueError("缺少发送者")
                moment = timestamp(row.get("timestamp", row.get("time", row.get("msgTime", row.get("datetime")))))
                text, kind = text_and_kind(row)
                if not text.strip() and kind == "text":
                    raise ValueError("空消息")
                identity = str(row.get("message_id") or row.get("platformMessageId") or row.get("msgId") or row.get("id") or "")
                dedup = (str(key), identity)
                if identity and dedup in seen:
                    duplicate += 1
                    continue
                if identity:
                    seen.add(dedup)
                messages.append(Message(str(key), str(name), moment, text.strip(), kind, identity))
            except (ValueError, TypeError, OverflowError, OSError):
                invalid += 1
    except csv.Error as error:
        raise ValueError("CSV 内容不正确") from error
    if not messages:
        raise ValueError("没有读到有效消息；需要发送者、时间和正文。可下载示例查看格式")
    messages.sort(key=lambda m: m.time)
    return messages, {"invalid": invalid, "system": system, "duplicates": duplicate}


def inspect(messages, quality):
    counts = Counter(m.sender for m in messages)
    names = {m.sender: m.name for m in messages}
    return {"participants": [{"id": key, "name": names[key], "messages": count} for key, count in counts.most_common()],
            "years": sorted({m.time.year for m in messages}, reverse=True),
            "total": len(messages), "first": messages[0].time.isoformat(), "last": messages[-1].time.isoformat(), "quality": quality}


def _keywords(messages, ids):
    import jieba_fast

    per_person = {key: Counter() for key in ids}
    for message in messages:
        clean = re.sub(r"https?://\S+|\[CQ:[^]]+\]", " ", message.text)
        for word in jieba_fast.cut(clean):
            word = word.strip().lower()
            if 2 <= len(word) <= 14 and word not in STOPWORDS and re.fullmatch(r"[a-z\u4e00-\u9fff]+", word):
                per_person[message.sender][word] += 1
    combined = per_person[ids[0]] + per_person[ids[1]]
    shared = Counter({word: count for word, count in combined.items() if all(per_person[key][word] for key in ids)})
    return [{"text": word, "count": count, "a": per_person[ids[0]][word], "b": per_person[ids[1]][word]}
            for word, count in shared.most_common(16)]


def analyze(messages, *, year: int, participants=None, names=None, relationship="neutral", include_quotes=False, quality=None):
    all_ids = list(dict.fromkeys(m.sender for m in messages))
    ids = list(participants or all_ids)
    if len(ids) != 2 or len(set(ids)) != 2 or any(key not in all_ids for key in ids):
        raise ValueError("请选择两位不同的聊天参与者；年度回顾只统计这两个人")
    if not 1970 <= year <= 2100:
        raise ValueError("年份应在 1970—2100 之间")
    selected = [m for m in messages if m.sender in ids and m.time.year == year]
    if not selected:
        raise ValueError(f"{year} 年没有这两个人的有效聊天记录")
    if set(m.sender for m in selected) != set(ids):
        raise ValueError("所选年份只有一人发言；请检查记录是否完整或选择其他年份")
    labels = [str((names or {}).get(key) or ("你" if index == 0 else "TA")).strip()[:40] for index, key in enumerate(ids)]
    daily, hours, months = Counter(), Counter(), Counter()
    counts, characters, nights, kinds, starters = (Counter() for _ in range(5))
    latencies = {key: [] for key in ids}
    emoji = Counter()
    sessions, current = [], []
    for message in selected:
        daily[message.time.date().isoformat()] += 1
        hours[message.time.hour] += 1
        months[message.time.month] += 1
        counts[message.sender] += 1
        characters[message.sender] += len(re.sub(r"\s", "", message.text))
        nights[message.sender] += int(message.time.hour < 5)
        kinds[message.kind] += 1
        emoji.update(EMOJI.findall(message.text))
        if not current or (message.time - current[-1].time).total_seconds() > SESSION_SECONDS:
            if current:
                sessions.append(current)
            current = []
            starters[message.sender] += 1
        elif message.sender != current[-1].sender:
            latencies[message.sender].append((message.time - current[-1].time).total_seconds())
        current.append(message)
    if current:
        sessions.append(current)
    both_sessions = [s for s in sessions if len({m.sender for m in s}) == 2]
    longest_session = max(both_sessions, key=lambda s: (s[-1].time - s[0].time).total_seconds(), default=None)
    active_days = sorted(datetime.fromisoformat(day).date() for day in daily)
    best_start = best_end = run_start = previous = active_days[0]
    for day in active_days[1:]:
        if day != previous + timedelta(days=1):
            run_start = day
        if (day - run_start).days > (best_end - best_start).days:
            best_start, best_end = run_start, day
        previous = day
    busiest_day, busiest_count = max(daily.items(), key=lambda x: (x[1], x[0]))
    quotes = []
    if include_quotes:
        # Deterministic excerpts from the busiest day; no inferred "best" or sentiment.
        candidates = [m for m in selected if m.time.date().isoformat() == busiest_day and 4 <= len(m.text) <= 160]
        quotes = [{"who": ids.index(m.sender), "text": m.text, "time": m.time.strftime("%m-%d %H:%M")} for m in candidates[:6]]
    return {"schema": 1, "year": year, "relationship": relationship if relationship in {"neutral", "couple", "friends"} else "neutral",
            "participants": [{"name": labels[i], "messages": counts[key], "characters": characters[key], "nightMessages": nights[key],
                              "starts": starters[key], "responseMedianSeconds": median(latencies[key]) if latencies[key] else None,
                              "responseSamples": len(latencies[key])} for i, key in enumerate(ids)],
            "total": len(selected), "activeDays": len(daily), "first": selected[0].time.isoformat(), "last": selected[-1].time.isoformat(),
            "streak": {"days": (best_end - best_start).days + 1, "start": best_start.isoformat(), "end": best_end.isoformat()},
            "busiest": {"date": busiest_day, "messages": busiest_count}, "sessionCount": len(sessions), "mutualSessions": len(both_sessions),
            "longestSession": {"start": longest_session[0].time.isoformat(), "end": longest_session[-1].time.isoformat(), "messages": len(longest_session),
                               "minutes": round((longest_session[-1].time - longest_session[0].time).total_seconds() / 60)} if longest_session else None,
            "daily": dict(sorted(daily.items())), "months": [months[m] for m in range(1, 13)], "hours": [hours[h] for h in range(24)],
            "kinds": dict(kinds), "sharedWords": _keywords(selected, ids), "emoji": [{"text": e, "count": n} for e, n in emoji.most_common(8)],
            "quotes": quotes, "quality": {**(quality or {}), "outsideYear": sum(m.sender in ids and m.time.year != year for m in messages),
                                           "otherParticipants": sum(m.sender not in ids for m in messages)},
            "methods": {"timezone": "Asia/Shanghai (UTC+8)", "sessionGapMinutes": 30,
                        "response": "同一会话中相邻消息换人时的时间差中位数；连续同人消息只以最后一条计。并非逐条回复时长。",
                        "coverage": "仅反映导入记录，第一条是该年份记录中的第一条，不代表初次认识；无法推断缺失记录或真实关系。"}}


def demo_content(year=2026):
    rows = []
    lines = ["今晚一起打游戏吗 🌙", "好啊，等我十分钟", "这段音乐好好听", "周末去散步吧 🌸", "今天的月亮很漂亮", "年度回顾记得留给我们", "艾尔登法环这场打赢了 🎮", "下次一起再来！"]
    for day in range(0, 330, 3):
        start = datetime(year, 1, 1, 20, 15, tzinfo=TZ) + timedelta(days=day)
        for index in range(4 + day % 9):
            rows.append({"sender": "a" if index % 2 == 0 else "b", "name": "小岚" if index % 2 == 0 else "小树",
                         "timestamp": (start + timedelta(minutes=index * 2)).isoformat(), "text": lines[(index + day) % len(lines)]})
    return json.dumps(rows, ensure_ascii=False, indent=2)
