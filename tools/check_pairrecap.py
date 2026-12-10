"""Exercise the built pair workbench, offline export and narrow layouts.

Uses synthetic data and a disposable local server. Requires a frontend build and
Playwright Chromium. No QQ session or real chat files are accessed.
"""
from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    output = ROOT / "tools/out/pair-browser"
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pairrecap-test-") as data:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        with (output / "server.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen([sys.executable, "-m", "app.main", "--port", str(port), "--no-browser", "--data-dir", data],
                                       cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
            try:
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    try:
                        with urllib.request.urlopen(url + "/api/health", timeout=.5) as response:
                            if response.status == 200:
                                break
                    except OSError:
                        time.sleep(.1)
                else:
                    raise RuntimeError("PairRecap test server did not become ready")
                with sync_playwright() as p:
                    browser = p.chromium.launch(executable_path=os.environ.get("PAIRRECAP_BROWSER_EXECUTABLE") or None,
                                                args=json.loads(os.environ.get("PAIRRECAP_BROWSER_ARGS", "[]")))
                    page = browser.new_page(viewport={"width": 1440, "height": 1000})
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.goto(url)
                    expect(page.get_by_role("heading", level=1)).to_contain_text("装订成我们的一年")
                    page.screenshot(path=str(output / "workspace.png"), full_page=True)
                    page.get_by_role("button", name="先看看示例 ↗", exact=True).click()
                    expect(page.locator("iframe")).to_be_visible(timeout=30000)
                    frame = page.frame_locator("iframe")
                    expect(frame.get_by_role("heading", level=1)).to_contain_text("把这一年")
                    for label, title in (("写给彼此", "幸好是你"), ("损友档案", "又一起聊了好多"), ("日常纪事", "把这一年")):
                        page.get_by_role("button", name=label).click()
                        page.get_by_role("button", name="应用称呼与风格", exact=True).click()
                        expect(page.frame_locator("iframe").get_by_role("heading", level=1)).to_contain_text(title)
                    page.get_by_role("button", name="手机预览", exact=True).click()
                    expect(page.locator(".preview-frame-wrap")).to_have_css("max-width", "390px")
                    assert page.locator("iframe").bounding_box()["width"] <= 390
                    with page.expect_download() as download_event:
                        page.get_by_role("link", name="下载离线 HTML ↓", exact=True).click()
                    downloaded = download_event.value
                    downloaded.save_as(str(output / "report.html"))
                    html = (output / "report.html").read_text(encoding="utf-8")
                    assert "<script" not in html and "https://" not in html
                    offline = browser.new_page(viewport={"width": 390, "height": 844})
                    requests = []
                    offline.on("request", lambda request: requests.append(request.url))
                    offline.set_content(html)
                    expect(offline.get_by_role("heading", level=1)).to_contain_text("把这一年")
                    expect(offline.locator("main")).to_have_css("background-color", "rgb(255, 250, 247)")
                    assert offline.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    offline.screenshot(path=str(output / "report-mobile.png"), full_page=True)
                    assert not requests, requests
                    offline.emulate_media(media="print")
                    offline.pdf(path=str(output / "report.pdf"), print_background=True)
                    page.set_viewport_size({"width": 390, "height": 844})
                    page.reload()
                    expect(page.get_by_role("heading", name="留在这里的回顾")).to_be_visible()
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    page.screenshot(path=str(output / "workspace-mobile.png"), full_page=True)
                    page.get_by_role("button", name="2026 小岚 & 小树", exact=False).click()
                    expect(page.locator("iframe")).to_be_visible()
                    # Exercise the actual file picker and decoding, rather than
                    # relying only on the demo's direct JSON transport.
                    imports = [
                        ("微信私聊", "wechat.json", json.dumps({"chatlab": {"version": "0.0.2"}, "meta": {"type": "private", "platform": "wechat"},
                            "messages": [{"sender": "wx_a", "timestamp": 1767196800, "type": 0, "content": "一起散步"}, {"sender": "wx_b", "timestamp": 1767196860, "type": 1, "content": None}]}), "utf-8"),
                        ("QQ 私聊", "qq.txt", "2026-01-01 12:00:00 小岚(123456)\n一起散步\n2026-01-01 12:01:00 小树(654321)\n好啊", "gb18030"),
                    ]
                    for source, filename, content, encoding in imports:
                        fixture = Path(data) / filename
                        fixture.write_text(content, encoding=encoding)
                        page.get_by_role("button", name=source, exact=False).click()
                        page.locator("#pair-file").set_input_files(str(fixture))
                        expect(page.locator(".import-result")).to_contain_text("2 条消息")
                        expect(page.get_by_role("textbox", name="第一位的称呼", exact=True)).to_have_value("你")
                        page.get_by_role("button", name="生成我们的年度回顾", exact=False).click()
                        expect(page.frame_locator("iframe").locator(".stat b").first).to_have_text("2")
                    assert not errors, errors
                    browser.close()
                (output / "result.json").write_text(json.dumps({"ok": True, "checks": ["production UI", "all three styles", "HTML download", "offline no network", "PDF printing", "390px layout", "saved report reopen"], "consoleErrors": errors}, ensure_ascii=False, indent=2), encoding="utf-8")
                print("PairRecap browser checks passed: imports, three styles, offline export, PDF, responsive layout and saved reports")
            finally:
                process.terminate()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    process.wait(timeout=10)
                if process.poll() is None:
                    process.kill()


if __name__ == "__main__":
    main()
