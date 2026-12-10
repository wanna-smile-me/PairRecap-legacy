"""Pair-specific import, statistics, privacy, persistence and HTTP boundaries."""
import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.pair.analysis import TZ, analyze, inspect, parse, timestamp
from app.pair.report import render
from app.server import create_app


def row(sender, time, text="一起散步", **extra):
    return {"sender": sender, "time": "2026-" + time, "text": text, **extra}


def analysis(rows, **kwargs):
    messages, quality = parse(json.dumps(rows))
    return analyze(messages, year=2026, quality=quality, **kwargs)


def test_year_filter_uses_beijing_time_and_preserves_repeated_messages_without_ids():
    rows = [
        {"sender": "a", "time": "2025-12-31T16:00:00Z", "text": "新年快乐"},
        {"sender": "b", "time": "2026-01-01T00:01:00+08:00", "text": "新年快乐"},
        row("b", "01-01 00:01:00", "新年快乐"),
        row("a", "12-31 23:59:59", "下一年见"),
        {"sender": "a", "time": "2026-12-31T16:00:00Z", "text": "这是2027年"},
    ]
    report = analysis(rows)
    assert report["total"] == 4
    assert report["first"] == "2026-01-01T00:00:00+08:00"
    assert report["quality"]["outsideYear"] == 1
    assert report["months"][0] == 3
    assert timestamp(1767196800000) == datetime(2026, 1, 1, tzinfo=TZ)


def test_chatlab_private_json_handles_members_media_systems_and_message_ids():
    data = {"chatlab": {"version": "0.0.2"}, "meta": {"type": "private", "platform": "wechat"},
            "members": [{"platformId": "wx_a", "accountName": "一号"}, {"platformId": "wx_b", "accountName": "二号"}],
            "messages": [
                {"sender": "wx_a", "timestamp": 1767196800, "type": 0, "content": "一起散步", "platformMessageId": "m1"},
                {"sender": "wx_a", "timestamp": 1767196800, "type": 0, "content": "一起散步", "platformMessageId": "m1"},
                {"sender": "wx_b", "timestamp": 1767196860, "type": 1, "content": None},
                {"sender": "SYSTEM", "timestamp": 1767196900, "type": 80, "content": "系统通知"},
            ]}
    messages, quality = parse(json.dumps(data))
    assert [(m.name, m.kind) for m in messages] == [("一号", "text"), ("二号", "image")]
    assert quality == {"invalid": 0, "system": 1, "duplicates": 1}


def test_chatlab_jsonl_header_members_and_comments_are_not_counted_as_bad_messages():
    rows = [{"_type": "header", "chatlab": {"version": "0.0.2"}, "meta": {"type": "private"}},
            {"_type": "member", "platformId": "a", "accountName": "朋友"},
            {"_type": "message", "sender": "a", "timestamp": 1767196800, "type": 0, "content": "一起散步"},
            {"_type": "message", "sender": "b", "timestamp": 1767196810, "type": 5, "content": None}]
    messages, quality = parse("# example\n" + "\n".join(json.dumps(r) for r in rows), "jsonl")
    assert len(messages) == 2 and messages[0].name == "朋友" and messages[1].kind == "sticker"
    assert quality["invalid"] == 0


def test_qq_txt_multiline_names_and_unpadded_dates():
    messages, quality = parse("消息对象：朋友\n2026/1/2 9:00:00 小岚(123456)\n一起散步\n再带杯咖啡\n2026/1/2 9:01:00 小树(654321)\n好啊", "txt")
    assert [(m.sender, m.name) for m in messages] == [("123456", "小岚"), ("654321", "小树")]
    assert messages[0].text == "一起散步\n再带杯咖啡"
    assert quality["invalid"] == 0


@pytest.mark.parametrize("content", [
    "\ufeff发送者,时间,内容\na,2026-01-01 00:00:00,一起散步\nb,2026-01-01 00:00:01,好啊",
    "IsSender,CreateTime,StrContent\n1,1767196800,一起散步\n0,1767196810,好啊",
])
def test_wechat_csv_common_column_names(content):
    messages, quality = parse(content, "csv")
    assert len({m.sender for m in messages}) == 2 and len(messages) == 2
    assert quality["invalid"] == 0


def test_native_qq_and_onebot_text_and_media_are_normalized():
    rows = [{"senderUin": "12345", "sendNickName": "甲", "msgTime": 1767196800, "msgId": "1", "chatType": 1,
             "elements": [{"textElement": {"content": "一起散步"}}]},
            {"sender": {"user_id": 54321, "nickname": "乙"}, "time": 1767196860,
             "message": [{"type": "image", "data": {"file": "local"}}]}]
    messages, _ = parse(json.dumps(rows))
    assert [m.kind for m in messages] == ["text", "image"]
    assert [m.name for m in messages] == ["甲", "乙"]


def test_voice_segments_and_wechat_media_are_not_counted_as_words():
    rows = [row("a", "01-01 12:00:00"), {"sender": "b", "time": 1767240001, "message": [{"type": "record", "data": {"file": "voice.silk"}}]}]
    messages, _ = parse(json.dumps(rows))
    assert messages[1].kind == "audio" and messages[1].text == ""
    messages, _ = parse('IsSender,CreateTime,Type,StrContent\n1,1767196800,1,一起散步\n0,1767196810,3,"<xml>private-photo-path</xml>"', "csv")
    assert messages[1].kind == "image" and not messages[1].text


def test_sessions_streak_and_turn_gaps_use_documented_denominators():
    report = analysis([row("a", "01-01 00:00:00"), row("a", "01-01 00:01:00"), row("b", "01-01 00:02:00"),
                       row("a", "01-01 00:40:00"), row("b", "01-01 00:50:00"),
                       row("a", "01-02 12:00:00"), row("b", "01-03 12:00:00"), row("b", "01-05 12:00:00")])
    assert report["sessionCount"] == 5
    assert report["mutualSessions"] == 2
    assert report["participants"][1]["responseMedianSeconds"] == 330
    assert report["participants"][1]["responseSamples"] == 2
    assert report["participants"][0]["responseMedianSeconds"] is None
    assert report["streak"] == {"days": 3, "start": "2026-01-01", "end": "2026-01-03"}
    assert report["longestSession"]["minutes"] == 10
    assert report["busiest"] == {"date": "2026-01-01", "messages": 5}


def test_explicit_pair_filter_never_silently_selects_two_people():
    messages, quality = parse(json.dumps([row("a", "01-01 00:00:00"), row("b", "01-01 00:01:00"), row("c", "01-01 00:02:00")]))
    with pytest.raises(ValueError, match="两位"):
        analyze(messages, year=2026)
    report = analyze(messages, year=2026, participants=["a", "b"], quality=quality)
    assert report["total"] == 2 and report["quality"]["otherParticipants"] == 1


@pytest.mark.parametrize("data", [
    [{"sender": "a", "time": 1767196800, "text": "hello", "chatType": 2}],
    {"chatlab": {}, "meta": {"type": "group"}, "messages": []},
])
def test_group_records_are_rejected(data):
    with pytest.raises(ValueError, match="私聊"):
        parse(json.dumps(data))


def test_invalid_rows_are_visible_in_quality_not_counted_in_statistics():
    messages, quality = parse(json.dumps([row("a", "01-01 12:00:00"), row("b", "01-01 12:00:01"), {"text": "bad"}, None]))
    assert len(messages) == 2 and quality["invalid"] == 2
    assert inspect(messages, quality)["total"] == 2


def test_output_privacy_and_html_escaping():
    source = [row("123456789", "01-01 12:00:00", '<script>alert("secret")</script>'), row("987654321", "01-01 12:00:01", "一起散步")]
    report = analysis(source, names={"123456789": '<img src=x onerror="alert(1)">', "987654321": "朋友"})
    assert report["quotes"] == []
    html = render(report)
    assert "123456789" not in html and "987654321" not in html
    assert "<img src=x" not in html and "&lt;img src=x" in html
    assert '<script>' not in html and "default-src 'none'" in html
    report = analysis(source, include_quotes=True)
    assert "&lt;script&gt;" in render(report) and '<script>' not in render(report)


@pytest.fixture
def api(tmp_path):
    with TestClient(create_app(str(tmp_path / "data"))) as client:
        yield client


def payload():
    return {"content": json.dumps([row("a", "01-01 12:00:00"), row("b", "01-01 12:01:00")]), "format": "json", "year": 2026}


def test_http_import_persist_render_and_style_change(api):
    data = payload()
    assert api.post("/api/pair/inspect", json=data).json()["total"] == 2
    result = api.post("/api/pair/analyze", json=data)
    assert result.status_code == 200, result.text
    report = result.json()
    report_id = report["id"]
    saved = api.get(f"/api/pair/reports/{report_id}").json()
    assert saved["total"] == 2
    assert len(api.get("/api/pair/reports").json()) == 1
    patched = api.patch(f"/api/pair/reports/{report_id}", json={"names": ["甲", "乙"], "relationship": "couple"})
    assert patched.status_code == 200
    html = api.get(f"/api/pair/reports/{report_id}/html?download=true")
    assert "attachment" in html.headers["content-disposition"]
    assert "幸好是你" in html.text and 'class="couple"' in html.text
    path = api.app.state.paths.root / "pair" / (report_id + ".json")
    snapshot = json.loads(path.read_text())
    assert "sender" not in snapshot and "content" not in snapshot and "messages" not in snapshot
    assert api.delete(f"/api/pair/reports/{report_id}").status_code == 200
    assert not path.exists() and (path.parent / "trash" / path.name).exists()
    assert api.get(f"/api/pair/reports/{report_id}").status_code == 404


def test_cross_origin_and_dns_rebinding_are_blocked(api):
    for path in ("/api/pair/sample", "/api/pair/reports"):
        assert api.get(path, headers={"Origin": "https://evil.example"}).status_code == 403
        assert api.get(path, headers={"Host": "evil.example"}).status_code == 403
    assert api.post("/api/pair/analyze", json=payload(), headers={"Origin": "https://evil.example"}).status_code == 403
    assert api.get("/api/pair/reports/..%2Fsecret/html").status_code == 404


def test_bounded_requests_and_bad_inputs(api, monkeypatch):
    import app.api.pair as pair_api
    monkeypatch.setattr(pair_api, "MAX_BODY_BYTES", 1024)
    assert api.post("/api/pair/inspect", json={"content": "x" * 1025}).status_code == 413
    assert api.post("/api/pair/inspect", json={"content": "["}).status_code == 400
    assert api.post("/api/pair/analyze", json={**payload(), "year": True}).status_code == 400
    assert api.post("/api/pair/analyze", json={**payload(), "participants": ["a", "a"]}).status_code == 400
    assert api.post("/api/pair/inspect", json={"content": json.dumps({"meta": "bad", "messages": []})}).status_code == 400


def test_all_relationship_styles_render_and_empty_year_is_rejected():
    for relationship in ("neutral", "couple", "friends"):
        report = analysis([row("a", "01-01 12:00:00"), row("b", "01-01 12:01:00")], relationship=relationship)
        assert f'class="{relationship}"' in render(report)
    messages, _ = parse(json.dumps([row("a", "01-01 12:00:00"), row("b", "01-01 12:01:00")]))
    with pytest.raises(ValueError, match="没有"):
        analyze(messages, year=2025)
