"""Bounded, loopback-only imports and local pair report snapshots."""
from __future__ import annotations

import json
import re
from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from typing import Literal
from starlette.concurrency import run_in_threadpool

from ..napcat.runtime import atomic_json
from ..pair.analysis import TZ, analyze, demo_content, inspect, parse
from ..pair.report import render

router = APIRouter(prefix="/api/pair")
MAX_BODY_BYTES = 32 * 1024 * 1024


async def body(request):
    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > MAX_BODY_BYTES:
            raise HTTPException(413, "单次导入文件过大，请先拆分到 20 MiB 以内")
    try:
        data = json.loads(content)
        if not isinstance(data, dict) or not isinstance(data.get("content"), str):
            raise ValueError()
        return data
    except (ValueError, UnicodeError):
        raise HTTPException(400, "请求需要包含聊天记录文本 content") from None


def _read(request, report_id):
    if not re.fullmatch(r"[a-f0-9]{32}", report_id):
        raise HTTPException(404, "年度回顾不存在")
    path = request.app.state.paths.root / "pair" / (report_id + ".json")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise HTTPException(404, "年度回顾不存在") from None


@router.get("/sample")
def sample():
    return Response(demo_content(), media_type="application/json", headers={"Content-Disposition": 'attachment; filename="pairrecap-demo-2026.json"'})


@router.post("/inspect")
async def inspect_import(request: Request):
    data = await body(request)
    try:
        messages, quality = await run_in_threadpool(parse, data["content"], data.get("format", "json"))
        return inspect(messages, quality)
    except (ValueError, TypeError) as error:
        raise HTTPException(400, str(error)) from None


def _generate(data, root):
    messages, quality = parse(data["content"], data.get("format", "json"))
    participants, names = data.get("participants"), data.get("names", {})
    if participants is not None and (not isinstance(participants, list) or any(not isinstance(p, str) for p in participants)):
        raise ValueError("参与者必须是两个发送者标识")
    if not isinstance(names, dict):
        raise ValueError("称呼需要使用键值映射")
    if type(data.get("year")) is not int:
        raise ValueError("请选择一个年份")
    report = analyze(messages, year=data["year"], participants=participants, names=names,
                     relationship=data.get("relationship", "neutral"), include_quotes=data.get("includeQuotes") is True, quality=quality)
    report.update(id=uuid4().hex, createdAt=datetime.now(TZ).isoformat())
    atomic_json(root / "pair" / (report["id"] + ".json"), report)
    return report


@router.post("/analyze")
async def generate(request: Request):
    data = await body(request)
    try:
        return await run_in_threadpool(_generate, data, request.app.state.paths.root)
    except (ValueError, TypeError) as error:
        raise HTTPException(400, str(error)) from None


@router.get("/reports")
def reports(request: Request):
    rows = []
    for path in (request.app.state.paths.root / "pair").glob("*.json"):
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
            rows.append({key: item[key] for key in ("id", "year", "participants", "total", "createdAt", "relationship")})
        except (OSError, ValueError, KeyError):
            continue
    return sorted(rows, key=lambda item: item["createdAt"], reverse=True)


@router.get("/reports/{report_id}")
def report_data(request: Request, report_id: str):
    return _read(request, report_id)


class Presentation(BaseModel):
    names: list[str] = Field(min_length=2, max_length=2)
    relationship: Literal["neutral", "couple", "friends"] = "neutral"
    hideQuotes: bool = False


@router.patch("/reports/{report_id}")
def presentation(request: Request, report_id: str, body: Presentation):
    report = _read(request, report_id)
    for person, label in zip(report["participants"], body.names):
        person["name"] = label.strip()[:40] or "TA"
    report["relationship"] = body.relationship
    if body.hideQuotes:
        report["quotes"] = []
    atomic_json(request.app.state.paths.root / "pair" / (report_id + ".json"), report)
    return report


@router.delete("/reports/{report_id}")
def remove_report(request: Request, report_id: str):
    _read(request, report_id)
    root = request.app.state.paths.root / "pair"
    trash = root / "trash"
    trash.mkdir(exist_ok=True)
    (root / (report_id + ".json")).replace(trash / (report_id + ".json"))
    return {"ok": True}


@router.get("/reports/{report_id}/html")
def report_html(request: Request, report_id: str, download: bool = False):
    report = _read(request, report_id)
    headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="PairRecap-{report["year"]}.html"'
    return Response(render(report), media_type="text/html", headers=headers)
