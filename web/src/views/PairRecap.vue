<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { requestJSON, readError } from '../api/http'

type Person = { id: string; name: string; messages: number }
type Inspection = { participants: Person[]; years: number[]; total: number; quality: Record<string, number> }
type PairReport = { id: string; year: number; participants: { name: string; messages: number }[]; total: number; createdAt: string; relationship: string; quotes?: unknown[] }
const raw = ref('')
const filename = ref('')
const format = ref('json')
const source = ref('qq')
const inspection = ref<Inspection | null>(null)
const people = ref(['', ''])
const labels = ref(['你', 'TA'])
const year = ref(2026)
const relationship = ref('neutral')
const includeQuotes = ref(false)
const busy = ref('')
const error = ref('')
const report = ref<PairReport | null>(null)
const history = ref<PairReport[]>([])
const mobile = ref(false)
const pasteOpen = ref(false)
const revision = ref(0)
const fileInput = ref<HTMLInputElement | null>(null)
const reportUrl = computed(() => report.value ? `/api/pair/reports/${report.value.id}/html?v=${revision.value}` : '')
const sources = [{ id: 'qq', label: 'QQ 私聊', icon: 'Q' }, { id: 'wechat', label: '微信私聊', icon: '微' }, { id: 'file', label: '通用文件', icon: '↗' }]
const styles = [{ id: 'neutral', label: '日常纪事', detail: '朋友或伴侣，都合适' }, { id: 'couple', label: '写给彼此', detail: '温柔一点的纪念册' }, { id: 'friends', label: '损友档案', detail: '留住一起聊天的日子' }]
const sourceHint = computed(() => source.value === 'qq'
  ? '导入 QQ 导出的 TXT、NapCat 私聊 JSON，或 ChatLab 私聊 JSON / JSONL。'
  : source.value === 'wechat' ? '导入微信记录的 ChatLab JSON / JSONL，或包含发送者、时间、正文的 CSV / TXT。需要先在本机导出记录。'
    : '支持 JSON、JSONL、CSV、TXT。至少需要发送者、时间与正文；图片、语音等可作为消息类型统计。')

async function task(label: string, work: () => Promise<void>) {
  if (busy.value) return
  busy.value = label
  error.value = ''
  try { await work() } catch (err) { error.value = err instanceof Error ? err.message : String(err) }
  finally { busy.value = '' }
}
async function refreshHistory() {
  history.value = await requestJSON<PairReport[]>('/pair/reports')
}
onMounted(() => task('读取本机回顾', refreshHistory))

async function inspectContent() {
  const info = await requestJSON<Inspection>('/pair/inspect', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ content: raw.value, format: format.value }) })
  inspection.value = info
  people.value = [info.participants[0]?.id || '', info.participants[1]?.id || '']
  if (!info.years.includes(year.value)) year.value = info.years[0] || 2026
  report.value = null
  includeQuotes.value = false
}
async function chooseFile(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (!file) return
  await task('读取聊天记录', async () => {
    if (file.size > 20 * 1024 * 1024) throw new Error('文件超过 20 MiB，请先按年份拆分。')
    const extension = file.name.split('.').pop()?.toLowerCase() || ''
    if (!['json', 'jsonl', 'ndjson', 'csv', 'txt'].includes(extension)) throw new Error('请选择 JSON、JSONL、CSV 或 TXT 文件。')
    const bytes = await file.arrayBuffer()
    let content: string
    const signature = new Uint8Array(bytes, 0, Math.min(2, bytes.byteLength))
    if (signature[0] === 0xff && signature[1] === 0xfe) content = new TextDecoder('utf-16le').decode(bytes)
    else if (signature[0] === 0xfe && signature[1] === 0xff) content = new TextDecoder('utf-16be').decode(bytes)
    else {
      try { content = new TextDecoder('utf-8', { fatal: true }).decode(bytes) }
      catch { content = new TextDecoder('gb18030').decode(bytes) }
    }
    raw.value = content
    format.value = extension
    filename.value = file.name
    labels.value = ['你', 'TA']
    inspection.value = null
    await inspectContent()
  })
  if (fileInput.value) fileInput.value.value = ''
}
async function demo() {
  await task('打开合成示例', async () => {
    const response = await fetch('/api/pair/sample')
    if (!response.ok) throw new Error(await readError(response))
    raw.value = await response.text()
    format.value = 'json'
    filename.value = '合成示例 · 不含真实聊天'
    labels.value = ['小岚', '小树']
    await inspectContent()
    await generateReport()
  })
}
async function generateReport() {
  if (!inspection.value || people.value[0] === people.value[1] || people.value.some(p => !p)) throw new Error('请选择两位不同的参与者。')
  report.value = await requestJSON<PairReport>('/pair/analyze', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
    content: raw.value, format: format.value, year: year.value, participants: people.value,
    names: Object.fromEntries(people.value.map((key, index) => [key, labels.value[index]])), relationship: relationship.value, includeQuotes: includeQuotes.value,
  }) })
  revision.value++
  await refreshHistory()
}
async function openReport(saved: PairReport) {
  await task('打开年度回顾', async () => {
    report.value = await requestJSON<PairReport>(`/pair/reports/${saved.id}`)
    labels.value = report.value.participants.map(p => p.name)
    relationship.value = report.value.relationship
    year.value = report.value.year
    includeQuotes.value = Boolean(report.value.quotes?.length)
    raw.value = ''
    filename.value = ''
    inspection.value = null
    revision.value++
  })
}
async function updatePresentation() {
  if (!report.value) return
  if (includeQuotes.value && !report.value.quotes?.length && raw.value && inspection.value) {
    await task('重新生成含节选的回顾', generateReport)
    return
  }
  await task('更新报告呈现', async () => {
    report.value = await requestJSON<PairReport>(`/pair/reports/${report.value!.id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ names: labels.value, relationship: relationship.value, hideQuotes: !includeQuotes.value }) })
    revision.value++
    await refreshHistory()
  })
}
async function removeReport(saved: PairReport) {
  if (!window.confirm('将这份回顾移到本机数据目录的 pair/trash 中？原始聊天文件会保留。')) return
  await task('移除本机回顾', async () => {
    await requestJSON(`/pair/reports/${saved.id}`, { method: 'DELETE' })
    if (report.value?.id === saved.id) report.value = null
    await refreshHistory()
  })
}
</script>

<template>
  <div class="pair-workspace">
    <header class="pair-header">
      <a class="pair-brand" href="#/" aria-label="PairRecap 首页"><span class="pair-mark">p<span>r</span></span> PairRecap <small>二人年度回顾</small></a>
      <RouterLink to="/groups" class="upstream-link">群聊工作台 ↗</RouterLink>
    </header>
    <main class="pair-content">
      <div class="pair-intro"><div><p class="overline">A YEAR, BETWEEN TWO PEOPLE</p><h1>把聊天里的日常，<br>装订成我们的一年。</h1><p class="intro-copy">从一句「在吗」到聊不完的日常。<br>选一份私聊记录，做一本属于两个人的回顾。</p></div><div class="intro-art" aria-hidden="true"><span class="art-year">20<br>26</span><span class="bubble one">今天也有好多话想说。</span><span class="bubble two">那就慢慢聊 ☺</span><span class="art-caption">little moments, kept.</span></div></div>
      <p v-if="error" class="pair-error" role="alert">{{ error }}</p>
      <p v-if="busy" class="pair-status" role="status" aria-live="polite">{{ busy }}…</p>
      <div class="pair-editor">
        <section class="pair-controls" aria-label="制作年度回顾">
          <div class="control-section"><div class="section-label"><span>01</span><h2>从我们的对话开始</h2></div><div class="source-tabs" role="group" aria-label="聊天来源"><button v-for="item in sources" :key="item.id" :class="{ selected: source === item.id }" :aria-pressed="source === item.id" @click="source = item.id"><b>{{ item.icon }}</b>{{ item.label }}</button></div><p class="control-note">{{ sourceHint }}</p>
            <input ref="fileInput" id="pair-file" type="file" accept=".json,.jsonl,.ndjson,.csv,.txt" :disabled="!!busy" class="file-picker" @change="chooseFile">
            <label for="pair-file" class="import-drop" :class="{ disabled: !!busy }"><span class="import-icon">↑</span><strong>{{ filename || '选择聊天记录文件' }}</strong><span>在本机读取 · 最大 20 MiB</span></label>
            <div class="import-actions"><button :disabled="!!busy" @click="demo">先看看示例 ↗</button><button :disabled="!!busy" @click="pasteOpen = !pasteOpen">{{ pasteOpen ? '收起粘贴' : '粘贴记录' }}</button><a href="/api/pair/sample" download>下载格式示例</a></div>
            <div v-if="pasteOpen" class="paste-box"><label for="paste-format">记录格式</label><select id="paste-format" v-model="format"><option value="json">JSON / ChatLab</option><option value="jsonl">JSONL</option><option value="csv">CSV</option><option value="txt">TXT</option></select><label for="paste-content">聊天记录内容</label><textarea id="paste-content" v-model="raw" placeholder="粘贴记录；CSV 支持 sender,time,text 三列" rows="6"/><button class="pair-button secondary" :disabled="!!busy || !raw" @click="task('识别聊天记录', inspectContent)">识别记录</button></div>
            <p v-if="inspection" class="import-result">已识别 {{ inspection.total.toLocaleString() }} 条消息 · {{ inspection.participants.length }} 位参与者</p>
            <p v-if="inspection && inspection.quality.invalid" class="control-note">{{ inspection.quality.invalid }} 条无效记录已跳过，请核对导出格式。</p>
          </div>
          <div v-if="inspection || report" class="control-section"><div class="section-label"><span>02</span><h2>关于我们</h2></div><div v-if="inspection" class="field-grid"><label>回顾年份<select v-model.number="year"><option v-for="y in inspection.years" :key="y" :value="y">{{ y }} 年</option></select></label></div><div class="field-grid"><label v-for="(_, index) in labels" :key="index">{{ index === 0 ? '第一位的称呼' : '另一位的称呼' }}<select v-if="inspection" v-model="people[index]" :aria-label="index === 0 ? '第一位参与者' : '第二位参与者'"><option v-for="p in inspection.participants" :key="p.id" :value="p.id">{{ p.name }} · {{ p.messages }} 条</option></select><input v-model="labels[index]" :aria-label="index === 0 ? '第一位的称呼' : '另一位的称呼'" maxlength="40" placeholder="报告中的称呼"></label></div><p class="control-note">报告只使用你填写的称呼，不导出账号标识和外链头像。</p></div>
          <div class="control-section"><div class="section-label"><span>{{ inspection || report ? '03' : '02' }}</span><h2>选一种讲述方式</h2></div><div class="style-options"><button v-for="item in styles" :key="item.id" :class="['style-option', item.id, { selected: relationship === item.id }]" :aria-pressed="relationship === item.id" @click="relationship = item.id"><span class="style-swatch"/><span><strong>{{ item.label }}</strong><small>{{ item.detail }}</small></span><span class="style-check">{{ relationship === item.id ? '●' : '○' }}</span></button></div>
            <label class="quote-check"><input v-model="includeQuotes" type="checkbox" :disabled="!raw && !report?.quotes?.length">包含聊天原文节选</label><p class="control-note">默认只展示统计与共同用词。开启后，会收录消息最多那天的少量原文，生成后可在预览中检查。</p>
            <button v-if="inspection" class="pair-button" :disabled="!!busy || people[0] === people[1] || !people[1]" @click="task('在本机分析这一年', generateReport)">生成我们的年度回顾 <span>→</span></button>
            <button v-if="report" class="pair-button secondary" :disabled="!!busy" @click="updatePresentation">应用称呼与风格</button>
          </div><p class="local-note">◉ 记录在本机处理，原始文件不另存；统计快照留在本机。此流程不调用外部 AI。</p>
        </section>
        <section class="pair-preview" aria-label="报告预览"><div class="preview-toolbar"><div><span class="preview-dot"/>{{ report ? `${report.year} · 我们的年度回顾` : '这会是一本怎样的回顾？' }}</div><button :aria-pressed="mobile" @click="mobile = !mobile">{{ mobile ? '桌面预览' : '手机预览' }}</button></div><div v-if="report" class="preview-actions"><a :href="`/api/pair/reports/${report.id}/html?download=true`" class="pair-button" download>下载离线 HTML ↓</a><a :href="reportUrl" target="_blank" rel="noopener">打开完整报告 ↗</a><small>完整报告可用浏览器「打印」保存 PDF</small></div>
          <div v-if="report" :class="['preview-frame-wrap', { mobile }]"><iframe :key="reportUrl" :src="reportUrl" title="二人年度回顾预览" sandbox=""/></div>
          <div v-else :class="['preview-placeholder', relationship]"><p class="overline">OUR YEAR IN CONVERSATION</p><div class="sample-year">{{ year }}</div><h2>{{ relationship === 'couple' ? '这一年，幸好是你。' : relationship === 'friends' ? '这一年，又一起聊了好多。' : '把这一年，留给我们。' }}</h2><p>聊天日历 · 日常节奏 · 共同语言<br>还有那些聊着聊着，就过去很久的夜晚。</p><div class="sample-days" aria-hidden="true"><span v-for="n in 84" :key="n" :style="{ opacity: ((n * 7) % 11 + 1) / 12 }"/></div><button class="pair-button secondary" :disabled="!!busy" @click="demo">用合成记录体验完整报告 →</button><small>此处为版式示意，生成后显示真实统计。</small></div>
        </section>
      </div>
      <section v-if="history.length" class="pair-history"><div class="history-heading"><div><p class="overline">KEPT ON THIS DEVICE</p><h2>留在这里的回顾</h2></div><small>仅此电脑可见</small></div><div class="history-grid"><article v-for="saved in history" :key="saved.id"><button class="history-open" :disabled="!!busy" @click="openReport(saved)"><span class="history-year">{{ saved.year }}</span><strong>{{ saved.participants.map(p => p.name).join(' & ') }}</strong><small>{{ saved.total.toLocaleString() }} 条消息 · {{ styles.find(s => s.id === saved.relationship)?.label }}</small></button><button class="history-remove" :disabled="!!busy" :aria-label="`移除 ${saved.year} 年 ${saved.participants.map(p => p.name).join('与')} 的回顾`" @click="removeReport(saved)">移除</button></article></div></section>
      <details class="format-help"><summary>文件格式与统计说明</summary><p>QQ：支持日期 + 发送者为行头的 TXT、多行正文，NapCat 原生私聊消息数组、OneBot 消息，以及 ChatLab 私聊 JSON / JSONL。</p><p>微信：支持导出工具生成的 ChatLab 私聊 JSON / JSONL；CSV 支持 sender/time/text 或「发送者/时间/内容」，以及 IsSender/CreateTime/StrContent。没有通用的微信官方聊天文件导出接口，此版本读取已导出文件。</p><p>通用 JSON 示例：<code>[{"sender":"a","time":"2026-01-01 12:00:00","text":"新年快乐"},{"sender":"b","time":"2026-01-01 12:01:00","text":"新年快乐"}]</code></p><p>时间按北京时间；只有稳定消息 ID 相同的记录才去重。30 分钟以上无消息视为新会话；相邻换人间隔不等于逐条回复耗时。记录覆盖区间不等于认识时间，不生成感情评分或人格判断。图片和语音只统计条数，不提取内容。</p></details>
    </main><footer class="pair-footer">PairRecap · 二人之间的一年 <span>基于 GroupRecap · GPL-3.0-only</span></footer>
  </div>
</template>

<style scoped>
.pair-workspace{--pair-ink:#372d35;--pair-muted:#8a7b84;--pair-rose:#b86684;--pair-line:#e9dcde;min-height:100vh;background:#fbf7f4;color:var(--pair-ink);font-family:'Segoe UI','Microsoft YaHei',sans-serif}.pair-header{display:flex;align-items:center;justify-content:space-between;padding:22px 5%;border-bottom:1px solid var(--pair-line);gap:20px}.pair-brand{display:flex;align-items:center;gap:12px;font-weight:650;color:var(--pair-ink);font-size:20px;letter-spacing:-.03em}.pair-brand:hover{text-decoration:none}.pair-brand small{font-size:11px;font-weight:400;color:var(--pair-muted);border-left:1px solid var(--pair-line);padding-left:14px;letter-spacing:.05em}.pair-mark{font-family:Georgia,serif;font-size:26px;letter-spacing:-6px;background:#e7c8d3;width:34px;height:34px;border-radius:10px;padding-left:5px}.pair-mark span{color:#a06c7f}.upstream-link{font-size:12px;color:var(--pair-muted)}.pair-content{max-width:1440px;margin:auto;padding:65px 5%}.pair-intro{display:grid;grid-template-columns:1.1fr .9fr;gap:45px;margin-bottom:50px}.overline{font-size:10px;letter-spacing:.21em;font-weight:650;color:var(--pair-rose)}.pair-intro h1{font:500 clamp(30px,3.6vw,48px)/1.45 'Songti SC','Noto Serif CJK SC','SimSun',serif;letter-spacing:0;margin:18px 0}.intro-copy{font-size:14px;line-height:1.9;color:var(--pair-muted)}.intro-art{position:relative;min-height:260px;overflow:hidden;background:radial-gradient(ellipse at center,#f2e2e6 0,transparent 65%)}.art-year{position:absolute;right:40px;top:-10px;font:italic 110px/.9 Georgia,serif;color:#e8d5d9;letter-spacing:-.07em}.bubble{position:absolute;border:1px solid #e1c7d0;padding:13px 20px;background:#fffaf9;border-radius:20px 20px 20px 5px;color:#8c6172;box-shadow:0 8px 30px #70535d09;font-size:13px;transform:rotate(-4deg)}.bubble.one{top:68px;left:15px}.bubble.two{top:130px;left:90px;border-radius:20px 20px 5px 20px;background:#e7eade;color:#6e7a60;transform:rotate(3deg);border-color:#d6ddca}.art-caption{position:absolute;bottom:18px;left:50px;font:italic 15px Georgia,serif;color:#ac8b98}.pair-editor{display:grid;grid-template-columns:350px minmax(0,1fr);gap:32px;align-items:start}.pair-controls{background:#fffdfb;border:1px solid var(--pair-line);border-radius:16px;padding:26px}.control-section+.control-section{border-top:1px solid var(--pair-line);margin-top:25px;padding-top:25px}.section-label{display:flex;align-items:center;gap:10px;margin-bottom:18px}.section-label>span{font:italic 17px Georgia,serif;color:#c79aaa}.section-label h2{font-size:15px;font-weight:600}.source-tabs{display:flex;gap:7px}.source-tabs button{flex:1;display:grid;justify-items:center;gap:5px;border:1px solid var(--pair-line);background:#fffdfb;border-radius:9px;padding:11px 3px;font-size:11px;min-width:0}.source-tabs button b{font-size:17px;font-weight:500}.source-tabs button.selected{border-color:#c68ca2;background:#fcf2f5;color:#a45c77}.control-note{font-size:11px;color:var(--pair-muted);line-height:1.8;margin-top:12px;overflow-wrap:anywhere}.file-picker{position:absolute;width:1px;height:1px;opacity:0}.file-picker:focus-visible+.import-drop{outline:2px solid var(--pair-rose);outline-offset:3px}.import-drop{display:flex;flex-direction:column;align-items:center;text-align:center;gap:6px;border:1px dashed #d6b6c1;background:#fcf5f5;border-radius:10px;padding:22px 10px;cursor:pointer;margin-top:18px;overflow-wrap:anywhere}.import-drop strong{font-size:13px;font-weight:500;max-width:100%}.import-drop>span:last-child{color:var(--pair-muted);font-size:10px}.import-icon{font-size:28px;color:#b68094;line-height:1}.import-drop.disabled{opacity:.5;pointer-events:none}.import-actions{display:flex;gap:12px;flex-wrap:wrap;margin-top:10px;align-items:center}.import-actions button,.import-actions a{font-size:10px;color:#94667a;background:none;border:0;padding:3px 0}.paste-box{display:grid;gap:7px;margin-top:16px;font-size:12px}.paste-box textarea{resize:vertical}.paste-box select,.paste-box textarea,.field-grid input,.field-grid select{width:100%;border:1px solid var(--pair-line);background:#fff;border-radius:7px;padding:9px 10px;min-width:0;font-size:12px}.import-result{font-size:11px;color:#6e8663;margin-top:12px}.field-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:12px}.field-grid label{display:grid;gap:8px;font-size:11px;color:var(--pair-muted);min-width:0}.style-options{display:grid;gap:9px}.style-option{display:flex;align-items:center;gap:13px;width:100%;padding:12px;background:transparent;border:1px solid var(--pair-line);border-radius:9px;text-align:left}.style-option.selected{border-color:#c68ca2;background:#fff5f8}.style-swatch{width:32px;height:38px;flex:none;border-radius:3px;background:linear-gradient(140deg,#efe0d7,#fdf6ed);border:1px solid #d9c4c8}.couple .style-swatch{background:linear-gradient(140deg,#e9b4cb,#fff0f4)}.friends .style-swatch{background:linear-gradient(140deg,#bfceaa,#fff9e9)}.style-option strong{font-size:12px;font-weight:550}.style-option small{display:block;font-size:10px;color:var(--pair-muted);margin-top:2px}.style-check{margin-left:auto;color:#b3768e;font-size:12px}.quote-check{display:flex;align-items:center;gap:9px;font-size:12px;margin-top:23px}.quote-check input{accent-color:var(--pair-rose)}.pair-button{display:flex;align-items:center;justify-content:center;gap:10px;width:100%;padding:12px 14px;border-radius:8px;border:1px solid var(--pair-rose);background:var(--pair-rose);color:#fff;font-size:12px;font-weight:550;min-height:42px;margin-top:18px;text-decoration:none}.pair-button:hover{filter:brightness(.97);text-decoration:none}.pair-button span{margin-left:auto}.pair-button.secondary{color:#9b677e;border-color:#dfc5d0;background:#fffafa}.pair-button:disabled{opacity:.5}.local-note{font-size:10px;color:var(--pair-muted);line-height:1.9;margin-top:20px}.pair-preview{border:1px solid var(--pair-line);border-radius:15px;background:#efe8e5;overflow:hidden;min-width:0}.preview-toolbar{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:17px 20px;background:#fffdfb;border-bottom:1px solid var(--pair-line);font-size:11px;color:var(--pair-muted)}.preview-toolbar>div{display:flex;align-items:center;gap:8px}.preview-dot{width:6px;height:6px;background:#b18e9b;border-radius:50%}.preview-toolbar button{background:none;border:0;color:#9d7186;font-size:11px}.preview-placeholder{background:#fff9f6;margin:25px auto;padding:55px 8%;max-width:560px;min-height:750px;display:flex;flex-direction:column;align-items:flex-start}.preview-placeholder.couple{background:#fff5f8}.preview-placeholder.friends{background:#fcfbf1}.sample-year{font:italic 112px/1 Georgia,serif;letter-spacing:-.08em;color:#e8d2d9;margin:40px 0 20px}.preview-placeholder h2{font:500 32px/1.4 'Songti SC','SimSun',serif;margin-bottom:22px}.preview-placeholder>p:not(.overline){font-size:12px;line-height:2;color:var(--pair-muted)}.sample-days{display:grid;grid-template-columns:repeat(14,1fr);gap:5px;width:100%;margin:38px 0}.sample-days span{aspect-ratio:1;background:#be7f99;border-radius:2px}.preview-placeholder small{font-size:10px;margin-top:14px;color:var(--pair-muted)}.preview-actions{padding:12px 20px;background:#fbf4f2;display:flex;align-items:center;gap:15px;flex-wrap:wrap;font-size:11px}.preview-actions .pair-button{width:auto;margin:0;padding:9px 12px;min-height:34px;font-size:11px}.preview-actions>a:not(.pair-button){color:#9b6c81}.preview-actions small{font-size:10px;color:var(--pair-muted)}.preview-frame-wrap{margin:auto;max-width:100%;transition:max-width .2s}.preview-frame-wrap.mobile{max-width:390px}.preview-frame-wrap iframe{display:block;width:100%;height:1080px;border:0;background:#fffaf7}.pair-error,.pair-status{padding:13px 17px;border-radius:8px;font-size:12px;margin-bottom:20px}.pair-error{background:#fff0ee;color:#9a4945;border:1px solid #efceca}.pair-status{background:#f3eceb;color:#8a6f7b}.pair-history{margin-top:60px}.history-heading{display:flex;justify-content:space-between;align-items:end;margin-bottom:22px}.history-heading h2{font:500 25px 'Songti SC','SimSun',serif;margin-top:10px}.history-heading small{font-size:11px;color:var(--pair-muted)}.history-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}.history-grid article{background:#fffdfb;border:1px solid var(--pair-line);border-radius:11px;position:relative}.history-open{display:grid;gap:5px;border:0;background:none;text-align:left;width:100%;padding:22px}.history-year{font:italic 33px Georgia,serif;color:#be91a4}.history-open strong{font-size:13px;font-weight:500;overflow-wrap:anywhere}.history-open small{font-size:10px;color:var(--pair-muted)}.history-remove{position:absolute;top:15px;right:15px;font-size:10px;color:var(--pair-muted);border:0;background:none}.format-help{margin-top:40px;font-size:11px;color:var(--pair-muted)}.format-help summary{cursor:pointer}.format-help p{margin-top:12px;line-height:1.8}.format-help code{white-space:normal;overflow-wrap:anywhere}.pair-footer{display:flex;justify-content:space-between;padding:25px 5%;border-top:1px solid var(--pair-line);font-size:10px;color:var(--pair-muted)}
@media(max-width:1000px){.pair-editor{grid-template-columns:310px minmax(0,1fr);gap:18px}.pair-controls{padding:20px}.pair-content{padding-top:45px}.intro-art{min-height:260px}.bubble.one{left:0}.bubble.two{left:40px}.history-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.preview-placeholder{margin:14px;padding:40px 7%}.preview-placeholder h2{font-size:27px}.sample-year{font-size:96px}}
@media(max-width:760px){.pair-header{padding:17px 6%}.pair-brand{font-size:17px}.pair-brand small{display:none}.pair-content{padding:35px 5%}.pair-intro{grid-template-columns:1fr;gap:0;margin-bottom:30px}.pair-intro h1{font-size:35px}.intro-art{display:none}.pair-editor{grid-template-columns:1fr;gap:25px}.pair-controls{padding:23px}.source-tabs button{font-size:12px;padding:12px}.preview-placeholder{margin:15px auto;min-height:650px}.preview-frame-wrap iframe{height:800px}.preview-actions{gap:12px}.preview-actions small{flex-basis:100%}.history-grid{grid-template-columns:1fr}.pair-footer{gap:12px;flex-direction:column}.history-heading{gap:15px}.pair-history{margin-top:40px}}
@media(prefers-reduced-motion:reduce){.preview-frame-wrap{transition:none}}
</style>
