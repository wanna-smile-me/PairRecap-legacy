# PairRecap

**把聊天里的日常，装订成我们的一年。**

导入两个人的 QQ、微信或通用聊天记录，在本机生成一份年度回顾：回看聊过的日子、共同用词和互动节奏，再把它保存为可以离线阅读的网页。

[快速开始](#快速开始) · [支持格式](#支持格式) · [报告风格](#报告风格) · [命令行](#命令行) · [使用说明](docs/PAIRRECAP.md)

> 当前提供源码版。二人回顾使用已导出的私聊文件；Windows 可执行安装包尚未发布。

## 能回看什么

| 这一年的片段 | 报告内容 |
| --- | --- |
| 我们聊了多少 | 消息总量、双方消息数与文字量、图片和语音等消息类型统计 |
| 哪些日子有彼此 | 聊天天数、最长连续聊天、全年每日热力图、月度分布 |
| 日常是什么节奏 | 小时分布、凌晨消息、会话开场、相邻换人间隔 |
| 什么话聊了很久 | 消息最多的一天、跨度最长的双向会话 |
| 有哪些共同语言 | 双方都用过的高频词、常用 Emoji |
| 想留下哪些原话 | 可选的少量原文节选，默认关闭 |

报告支持自定义双方称呼、切换风格、手机宽度预览，以及保存后重新打开。导出为**单文件 HTML**，下载后可直接用浏览器离线阅读；通过浏览器打印可保存 **PDF**。

## 快速开始

准备 **Python 3.10+、Node.js 22+ 和 Git**，然后在终端运行：

```sh
git clone https://github.com/wanna-smile-me/PairRecap.git
cd PairRecap
python -m pip install -e .
npm --prefix web ci
npm --prefix web run build
python -m app.main
```

建议在 Python 虚拟环境中安装依赖。程序启动后会打开浏览器；未自动打开时，访问控制台显示的本机地址。

### 先用示例体验

首页点击 **「先看看示例」**，即可生成一份完整回顾。示例使用虚构聊天，无需准备自己的记录。

也可以下载仓库中的 [合成示例 HTML](docs/pairrecap-demo.html)，在本机用浏览器打开。

### 制作自己的回顾

1. 选择聊天来源，导入一份已导出的私聊文件。
2. 核对参与者和年份，为两个人填写报告中的称呼。
3. 选择风格，按需开启原文节选，点击 **「生成我们的年度回顾」**。
4. 检查预览；可以修改称呼、切换风格，或切换手机预览宽度。
5. 下载离线 HTML，或打开完整报告后通过浏览器打印保存 PDF。

文件导入流程可用于 Windows 和 Linux；目前的构建与浏览器验收环境为 Linux。默认首页是二人工作台，上游群聊功能保留在右上角的 **「群聊工作台」**。

## 支持格式

| 聊天来源 | 文件格式 | 要求 |
| --- | --- | --- |
| QQ 文本导出 | TXT | 日期、时间和发送者作为消息头，支持多行正文 |
| QQ NapCat / OneBot | JSON | 已导出的私聊消息，包含时间、发送者与消息内容 |
| QQ / 微信 ChatLab | JSON、JSONL | 私聊格式，`meta.type` 为 `private` |
| 通用聊天文件 | JSON、JSONL | 至少包含发送者、时间和正文或消息类型 |
| 通用 CSV | CSV | 支持 `sender,time,text` 或「发送者,时间,内容」等列名 |
| 微信 CSV | CSV | 支持 `IsSender,CreateTime,StrContent` 等常用列；请只导出一份私聊 |

工作台单次导入上限为 **20 MiB、50 万条消息**。可读取 UTF-8、带 BOM 的 UTF-16，以及旧 QQ TXT 常见的 GB18030 编码。

微信记录需先由本机导出工具转换为上述格式；微信备份文件和加密数据库不能直接导入。图片、语音和视频目前统计消息条数。

最小 JSON 示例：

```json
[
  { "sender": "a", "time": "2026-01-01 12:00:00", "text": "新年快乐" },
  { "sender": "b", "time": "2026-01-01 12:01:00", "text": "新年快乐" }
]
```

时间可以是秒级或毫秒级 Unix 时间戳，也可以是 ISO 日期时间。未标注时区的时间按北京时间 **UTC+8** 解释。

完整字段、编码与统计定义见 [二人版使用说明](docs/PAIRRECAP.md)。

## 报告风格

同一份统计可以切换三种呈现方式，适用于不同关系与纪念场景。

| 风格 | 适合的回顾 | 命令行参数 |
| --- | --- | --- |
| 日常纪事 | 中性叙述，适合朋友或伴侣 | `--style neutral` |
| 写给彼此 | 温柔的双人纪念册 | `--style couple` |
| 损友档案 | 朋友之间的聊天日常 | `--style friends` |

## 命令行

安装 Python 依赖后，可以直接生成 HTML，无需启动工作台或构建前端。

```sh
# 使用合成记录生成一份示例
python -m app.pair --year 2026 --style couple --names 你 TA --out exports/demo.html

# 使用自己的 JSON 文件
python -m app.pair --input chat.json --year 2026 --style friends --out exports/our-year.html

# 导入 GB18030 编码的 QQ TXT
python -m app.pair --input chat.txt --encoding gb18030 --year 2026 --out exports/our-year.html
```

其他参数可通过 `python -m app.pair --help` 查看。需要原文节选时添加 `--include-quotes`。

## 数据与隐私

二人回顾在本机处理，生成过程无需配置 AI API。原始导入文件不会另存一份；程序保存计算后的统计快照，以及你选择保留的少量节选。

- **本机数据**：默认位于程序目录的 `data/`；启动时可用 `--data-dir` 指定位置。
- **报告称呼**：可以自定义；导出不附带平台账号字段、外链头像和原始消息数组。
- **原文节选**：默认关闭。关闭已保存报告中的节选后，需要重新导入源文件才能重新生成。
- **移除与恢复**：移除回顾会将快照放入实际数据目录的 `pair/trash/`。关闭程序后，将对应 JSON 移回 `pair/` 即可恢复。
- **离线阅读**：HTML 不依赖外部脚本、字体或图片。分享前请检查报告中的称呼、共同用词和已选节选。

统计只描述导入记录：空白日期可能来自记录缺失，第一条消息不代表初次相识。会话按超过 30 分钟的消息间隔划分；换人间隔并非逐条回复耗时，也不用于推断感情投入。

## 开发与验证

```sh
python -m pip install -e ".[dev,lint]"
python -m pytest tests/test_pairrecap.py tests/test_api.py tests/test_updates.py
python -m ruff check app/
npm --prefix web test
npm --prefix web run build
```

浏览器验收只使用合成记录：

```sh
python -m pip install playwright
python -m playwright install chromium
python tools/check_pairrecap.py
```

已有验收范围与环境见 [验证记录](docs/PAIRRECAP_VALIDATION.md)。二人流程入口位于 `app/pair/`、`app/api/pair.py` 和 `web/src/views/PairRecap.vue`；上游开发说明见 [DEVELOPMENT.md](docs/DEVELOPMENT.md)。

## 来源与许可

PairRecap 基于 [ZiHuixi/GroupRecap](https://github.com/ZiHuixi/GroupRecap) 改编，沿用 **GPL-3.0-only** 许可，并保留上游作者 **ZiHuixi、yujingkun1** 的署名与版权声明。完整许可见 [LICENSE](LICENSE)。

上游群聊采集、主题、AI 文案与打包功能的说明，请查阅 [GroupRecap 原项目](https://github.com/ZiHuixi/GroupRecap#readme)。二人版的功能与使用方式以本 README 和 [二人版说明](docs/PAIRRECAP.md) 为准。
