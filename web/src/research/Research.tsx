import { Activity, BookOpen, Download, FlaskConical, SlidersHorizontal } from 'lucide-react'
import { useEffect, useId, useState, type ReactNode } from 'react'
import { Alert } from '../components/common'
import { Trace } from '../components/Trace'
import { strategies } from '../experiment/types'
import type { Lang, Translate } from '../i18n'
import {
  ablations, archiveUrl, factors, models, resourceRows, revisions, selectModels, selectQuality, suites,
  type Archive, type Effect, type Filter, type Model, type Rate,
} from './data'
import './research.css'

type Props = { t: Translate; lang: Lang }
const strings = {
  loading: ['Loading the research archive…', '正在加载研究归档…'],
  unavailable: ['The research archive could not be loaded.', '无法加载研究归档。'],
  reload: ['Retry loading', '重新加载'],
  records: ['Archived runs', '归档运行'], pairs: ['Matched pairs', '配对实验'], models: ['Models', '模型'],
  strategies: ['Strategies', '执行策略'], tasks: ['Distinct tasks', '独立任务'],
  after: ['After optimization', '优化后'], before: ['Before optimization', '优化前'],
  compare: ['Model comparison', '模型对照'], both: ['Compare both models', '对照两个模型'],
  revision: ['Runtime revision', 'Runtime 版本'], all: ['All three strategies', '全部三种策略'],
  qualityNote: ['Answer-bearing tasks; safeguards and abstention are scored separately.', '仅统计有标准答案的任务。保护机制和缺失信息拒答另行评分。'],
  path: ['Ordered tool-path compliance', '有序工具路径合规率'],
  pathNote: ['Tool Calling and Plan-and-Execute only.', '仅计入工具调用与计划执行策略。'],
  directPath: ['Direct Answer has no tool path.', '直接回答没有工具路径。'],
  paired: ['Paired statistical analysis', '配对统计分析'],
  pairedNote: ['8B − 4B, in percentage points. Both models are included in every paired estimate.', '单位为百分点，方向为 8B 减 4B。每项配对估计均使用两个模型。'],
  metric: ['Metric', '指标'], effect: ['Difference', '差值'], interval: ['95% interval', '95% 区间'],
  clusters: ['Task clusters', '任务簇数'],
  ablation: ['Ablation', '消融实验'],
  ablationNote: ['Matched Basic task–strategy combinations at the original output cap per call.', '在原始单次输出上限下，比较 Basic 的同题同策略组合。'],
  arm: ['Condition', '实验条件'],
  'legacy-prompt': ['Legacy prompt', '旧版提示词'],
  'modern-no-repair': ['Modern · repair off', '新版 · 关闭纠正'],
  'modern-repair': ['Modern · repair on', '新版 · 开启纠正'],
  'modern-thinking': ['Modern · repair + thinking', '新版 · 纠正与思考'],
  truncation: ['Truncations / calls', '截断 / 调用'],
  corrections: ['Corrections', '纠正次数'],
  ablationDelta: ['Accuracy change by factor (pp)', '各因素引起的准确率变化（百分点）'],
  prompt: ['Prompt update', '提示词更新'], repair: ['Enable repair', '开启纠正'], thinking: ['Enable thinking', '开启思考'],
  resources: ['Resource use and accuracy', '资源开销与准确率'],
  resourcesNote: ['Each point represents one model and strategy under the selected suite and revision.', '每个点对应当前任务集与版本下的一种模型和策略。'],
  horizontal: ['Horizontal axis', '横轴'],
  meanTokens: ['Mean tokens per run', '每次运行平均 Token'],
  latency: ['Median latency (s)', '耗时中位数（秒）'],
  p95: ['P95 latency (s)', 'P95 耗时（秒）'],
  outputTokens: ['Output tokens', '输出 Token'],
  failures: ['Failure case', '失败案例'],
  failureTitle: ['Correct tool result, failed action validation', '工具结果正确，动作结构校验失败'],
  failureNote: ['The archived 8B run obtained the target value. The next action and its correction both failed validation.', '归档中的 8B 运行已得到目标值，接下来的动作和一次纠正都未通过校验。'],
  seed: ['Model seed', '模型种子'], toolValue: ['Calculator result', '计算器结果'],
  runId: ['Run ID', '运行 ID'],
  protocol: ['Experiment protocol', '实验协议'],
  host: ['Hardware and software', '硬件与软件'], modelDigest: ['Model digests', '模型摘要'],
  temperature: ['Temperature / top-p', '温度 / top-p'], orderSeed: ['Order seed', '顺序种子'],
  generation: ['Output cap / thinking request', '输出上限 / 思考设置'],
  off: ['Off', '关闭'], natural: ['Thinking arm', '思考消融组'],
  budget: ['Default step / tool budget', '默认步骤 / 工具预算'],
  totalBudget: ['Total token budget', '总 Token 预算'], uncapped: ['No default cap', '默认无总上限'],
  timeout: ['Provider / run timeout', '提供商 / 运行超时'],
  caseBudgets: ['Case-specific budgets are defined in the frozen protocol and traces.', '题目专用预算见冻结协议和原始追踪。'],
  gpu: ['Reported active GPU allocation', '记录的 GPU 分配'],
  context: ['Active context length', '有效上下文长度'],
  datasets: ['Dataset versions and revisions', '数据集版本与 Runtime 修订'],
  limits: ['Research limitations', '研究局限'],
  limitScope: ['One Q4_K_M checkpoint per model size on one machine. Checkpoint differences and session conditions can affect results.', '每个规模只测试一个 Q4_K_M 检查点，硬件仅一台。检查点与运行会话都可能影响结果。'],
  limitMatch: ['Exact match trims outer whitespace and normalizes line endings. Prose containing the correct value can still fail.', '精确匹配修剪首尾空白并统一换行。回答若含额外说明，即使包含正确值也可能失分。'],
  limitDependence: ['Both seeds reuse the same tasks. Intervals resample whole task clusters and are descriptive without a multiple-comparison adjustment.', '两个种子复用同一批题目。区间按整题簇重采样，作为描述性估计，未进行多重比较校正。'],
  limitTruncation: ['The 4B archive lacks finish reasons before optimization, so its pre-optimization truncation rate is unavailable.', '4B 优化前归档缺少生成结束原因，旧版截断率不可用。'],
  downloads: ['Download and reproduce', '下载与复现'],
  pairedJson: ['Paired report JSON', '配对报告 JSON'], baselineJson: ['4B report JSON', '4B 报告 JSON'],
  summaryCsv: ['Summary CSV', '指标汇总 CSV'], pairedCsv: ['Paired runs CSV', '逐次配对 CSV'],
  effectsCsv: ['Effect estimates CSV', '效应估计 CSV'],
  raw8: ['8B raw traces', '8B 原始追踪'], raw4: ['4B raw traces', '4B 原始追踪'],
  report: ['Research report (Markdown)', '中文研究报告（Markdown）'],
  formalReport: ['4B study (Markdown)', '4B 研究报告（Markdown）'],
  protocolFile: ['Frozen protocol (Markdown)', '冻结协议（Markdown）'],
  commands: ['Reproduction from the repository root', '从仓库根目录复现'],
} as const
type Word = keyof typeof strings
type Words = (key: Word) => string
const words = (lang: Lang): Words => (key) => strings[key][lang === 'zh' ? 1 : 0]
const cross = 'reports/qwen3-cross-model/'
const formal = 'reports/qwen3-formal/'
const reproduction = [
  'uv run --locked python benchmarks/qwen3_study/study.py --stage formal --model qwen3:8b-q4_K_M --output .agentlab/qwen3-8b/study',
  'uv run --no-project --with "matplotlib==3.11.2" python benchmarks/qwen3_study/compare.py --study .agentlab/qwen3-8b/study --output reports/qwen3-cross-model',
].join('\n')
const initial: Filter = { model: 'both', suite: 'basic', revision: 'after', strategy: 'all' }
const suiteName = (suite: string) => suite === 'basic' ? 'Basic' : 'Holdout'
const number = (value: number, lang: Lang, digits = 0) =>
  new Intl.NumberFormat(lang === 'zh' ? 'zh-CN' : 'en-US', { maximumFractionDigits: digits }).format(value)
const rateLabel = (rate: Rate | undefined, lang: Lang) => rate?.rate == null ? '—' :
  number(rate.rate * 100, lang, 1) + '%'

function Panel({ title, note, icon, children, className = '' }: {
  title: string; note?: string; icon: ReactNode; children: ReactNode; className?: string
}) {
  return <section className={'panel research-panel ' + className}>
    <header className="panel-head"><span className="panel-symbol">{icon}</span>
      <div><h2>{title}</h2>{note && <p>{note}</p>}</div>
    </header>
    <div className="research-body">{children}</div>
  </section>
}

function Select<T extends string>({ label, value, choices, onChange }: {
  label: string; value: T; choices: (readonly [T, string])[]; onChange: (value: T) => void
}) {
  const id = useId()
  return <label className="field"><span id={id}>{label}</span>
    <select aria-labelledby={id} value={value} onChange={(e) => onChange(e.target.value as T)}>
    {choices.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
  </select></label>
}

function RateChart({ title, rows, note, lang }: {
  title: string; note?: string; rows: { model: Model; rate?: Rate }[]; lang: Lang
}) {
  return <section className="research-chart" aria-label={title}>
    <h3>{title}</h3>
    {rows.filter(({ rate }) => rate).map(({ model, rate }) => <div className="research-rate" key={model}>
      <strong>{model}</strong>
      <div className="research-bar" aria-hidden="true">
        <span className={'model-' + model} style={{ width: ((rate?.rate ?? 0) * 100) + '%' }} />
      </div>
      <span><strong>{rateLabel(rate, lang)}</strong><small>{rate?.n}/{rate?.total}</small></span>
    </div>)}
    {note && <p>{note}</p>}
  </section>
}

function Effects({ archive, selected, lang, t }: { archive: Archive; selected: ReturnType<typeof selectQuality> } & Props) {
  const l = words(lang)
  const b = archive.bootstrap
  const effectRows: [string, Effect | undefined][] = [[t('exactMatch'), selected.answer], [l('path'), selected.path]]
  const signed = (value: number) => (value > 0 ? '+' : '') + number(value, lang, 1)
  return <Panel title={l('paired')} note={l('pairedNote')} icon={<Activity size={20} />}>
    <div className="research-table-wrap"><table className="research-table">
      <thead><tr>{[l('metric'), l('effect'), l('interval'), l('pairs'), l('clusters')].map((name) => <th key={name}>{name}</th>)}</tr></thead>
      <tbody>{effectRows.map(([label, item]) => <tr key={label}><th scope="row">{label}</th>
        <td>{item?.effect == null ? '—' : signed(item.effect)}</td>
        <td>{item?.ci95 ? '[' + item.ci95.map(signed).join(', ') + ']' : '—'}</td>
        <td>{item?.paired_runs ?? '—'}</td><td>{item?.task_clusters ?? '—'}</td></tr>)}</tbody>
    </table></div>
    <p className="research-note">{lang === 'zh'
      ? `整题配对自助抽样 ${number(b.draws, lang)} 次（种子 ${b.seed}）。少于 ${b.minimum_clusters_for_interval} 个适用任务簇时仅显示点估计。`
      : `${number(b.draws, lang)} paired bootstrap draws over task clusters (seed ${b.seed}). Effects with fewer than ${b.minimum_clusters_for_interval} eligible clusters have no interval.`}</p>
  </Panel>
}

function Ablation({ archive, model, lang, t }: { archive: Archive; model: Filter['model'] } & Props) {
  const l = words(lang)
  const visibleModels = selectModels(model)
  const rows = ablations.flatMap((arm) => visibleModels.flatMap((m) =>
    archive.summary.filter((r) => r.section === 'ablation' && r.arm === arm && r.model === m)))
  return <Panel title={l('ablation')} note={l('ablationNote')} icon={<FlaskConical size={20} />}>
    <div className="research-table-wrap"><table className="research-table">
      <thead><tr>{[l('arm'), l('models'), t('exactMatch'), l('outputTokens'), l('latency'),
        l('truncation'), l('corrections')].map((label) => <th key={label}>{label}</th>)}</tr></thead>
      <tbody>{rows.map((r) => <tr key={r.arm + r.model}><th scope="row">{l(r.arm as typeof ablations[number])}</th>
        <td>{r.model}</td><td>{r.answer.n}/{r.answer.total}</td>
        <td>{r.token_usage ? number(r.token_usage.output_tokens, lang) : '—'}</td>
        <td>{number(r.median_ms / 1000, lang, 3)}</td>
        <td>{r.truncation.total ? r.truncation.n + '/' + r.truncation.total : '—'}</td><td>{r.retries}</td></tr>)}</tbody>
    </table></div>
    <h3 className="research-subtitle">{l('ablationDelta')}</h3>
    <dl className="research-factors">{factors.map((factor) => <div key={factor}><dt>{l(factor)}</dt>
      <dd>{archive.ablationEffects.filter((r) => r.factor === factor && visibleModels.includes(r.model)).map((r) =>
        <span key={r.model}><i className={'model-' + r.model} aria-hidden="true" />{r.model} <strong>
          {r.answer.effect == null ? '—' : (r.answer.effect > 0 ? '+' : '') + number(r.answer.effect, lang, 1)}</strong></span>)}</dd>
    </div>)}</dl>
  </Panel>
}

function Resources({ archive, filter, lang, t }: { archive: Archive; filter: Filter } & Props) {
  const l = words(lang)
  const [axis, setAxis] = useState<'meanTokens' | 'latency'>('meanTokens')
  const [active, setActive] = useState('')
  const rows = resourceRows(archive, filter)
  const meanTokens = (r: typeof rows[number]) => r.token_usage && r.usage_known ? r.token_usage.total_tokens / r.usage_known : null
  const x = (r: typeof rows[number]) => axis === 'meanTokens' ? meanTokens(r) : r.median_ms / 1000
  const domain = Math.max(1, ...rows.map((r) => x(r) ?? 0)) / .95
  const id = (r: typeof rows[number]) => r.model + r.strategy
  const activeRow = rows.find((r) => id(r) === active)
  const strategyLabel = (r: typeof rows[number]) => t(r.strategy as typeof strategies[number])
  return <Panel title={l('resources')} note={l('resourcesNote')} icon={<Activity size={20} />}>
    <div className="research-axis"><Select label={l('horizontal')} value={axis} onChange={setAxis}
      choices={['meanTokens', 'latency'].map((key) => [key as typeof axis, l(key as typeof axis)])} /></div>
    <div className="research-scatter" aria-label={t('exactMatch') + ' / ' + l(axis)}>
      {[100, 75, 50, 25, 0].map((tick) => <div className="research-gridline" key={tick}
        style={{ bottom: tick + '%' }}><span>{tick}%</span></div>)}
      {rows.map((r) => {
        const horizontal = x(r)
        if (horizontal === null || r.answer.rate === null) return null
        const label = r.model + ' · ' + strategyLabel(r) + ' · ' + rateLabel(r.answer, lang) + ' · ' + number(horizontal, lang, 2)
        return <button type="button" key={id(r)} className={'research-point model-' + r.model + ' ' + r.strategy}
          aria-label={label} title={label} aria-pressed={active === id(r)} onClick={() => setActive(id(r))}
          style={{ left: (horizontal / domain * 100) + '%', bottom: (r.answer.rate * 100) + '%' }} />
      })}
    </div>
    <div className="research-scale"><span>0</span><span>{number(domain, lang, axis === 'latency' ? 2 : 0)}</span></div>
    <p className="research-note" aria-live="polite">{activeRow ? activeRow.model + ' · ' + strategyLabel(activeRow) + ' · ' +
      rateLabel(activeRow.answer, lang) + ' · ' + number(x(activeRow) ?? 0, lang, 2) : t('exactMatch') + ' / ' + l(axis)}</p>
    <div className="research-table-wrap"><table className="research-table">
      <thead><tr>{[l('models'), t('strategy'), t('exactMatch'), l('meanTokens'), l('latency'), l('p95')]
        .map((label) => <th key={label}>{label}</th>)}</tr></thead>
      <tbody>{rows.map((r) => <tr key={id(r)}><th scope="row">{r.model}</th>
        <td>{strategyLabel(r)}</td><td>{rateLabel(r.answer, lang)} <small>({r.answer.n}/{r.answer.total})</small></td>
        <td>{meanTokens(r) === null ? '—' : number(meanTokens(r)!, lang, 1)}</td>
        <td>{number(r.median_ms / 1000, lang, 3)}</td><td>{number(r.p95_ms / 1000, lang, 3)}</td></tr>)}</tbody>
    </table></div>
  </Panel>
}

function Failures({ archive, lang, t }: { archive: Archive } & Props) {
  const l = words(lang)
  const [selected, setSelected] = useState(String(archive.cases[0].seed))
  const item = archive.cases.find((r) => String(r.seed) === selected)!
  const result = item.run.events.find((event) => event.name === 'calculator')?.result
  return <div className="research-failures">
    <Panel title={l('failures')} note={l('failureTitle')} icon={<Activity size={20} />}>
      <p>{l('failureNote')}</p>
      <Select label={l('seed')} value={selected} onChange={setSelected}
        choices={archive.cases.map((r) => [String(r.seed), String(r.seed)])} />
      <dl className="research-kv">
        <div><dt>{t('suite')}</dt><dd>Basic · <code>{item.caseId}</code></dd></div>
        <div><dt>{t('expectedAnswer')}</dt><dd><code>{item.expected}</code></dd></div>
        <div><dt>{l('toolValue')}</dt><dd><code>{result?.ok ? String(result.data.value) : '—'}</code></dd></div>
        <div><dt>{l('runId')}</dt><dd><code>{item.run.id}</code></dd></div>
      </dl>
    </Panel>
    <Trace key={item.run.id} run={item.run} lang={lang} t={t} />
  </div>
}

function Protocol({ archive, lang }: { archive: Archive; lang: Lang }) {
  const l = words(lang)
  const p = archive.protocol
  const rows = [
    [l('host'), p.hardware],
    [l('context'), String(p.environments[0].context_length)],
    [l('seed'), p.seeds.join(', ')], [l('orderSeed'), String(p.order_seed)],
    [l('temperature'), p.generation.temperature + ' / ' + p.generation.top_p],
    [l('generation'), p.generation.max_tokens + ' / ' + (p.generation.reasoning_effort === 'none' ? l('off') :
      p.generation.reasoning_effort) + ' · ' + l('natural') + ' (' + p.thinking_on + ')'],
    [l('budget'), p.limits.max_steps + ' / ' + p.limits.max_tool_calls],
    [l('totalBudget'), p.limits.max_tokens === null ? l('uncapped') : String(p.limits.max_tokens)],
    [l('timeout'), p.provider_timeout + ' s / ' + p.limits.timeout + ' s'],
  ]
  return <Panel title={l('protocol')} icon={<BookOpen size={20} />}>
    <dl className="research-kv research-specs">{rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
    <p className="research-note">{l('caseBudgets')}</p>
    <details className="research-details"><summary>{l('modelDigest')}</summary>
      {p.environments.map((e) => <div key={e.model}><strong>{e.model} · {e.quantization}</strong>
        <code>{e.digest}</code><p>{l('gpu')} · {number(e.active_size_vram / 1e9, lang, 2)} GB /
          {' '}{number(e.active_size / 1e9, lang, 2)} GB</p></div>)}
    </details>
    <details className="research-details"><summary>{l('datasets')}</summary>
      {suites.map((suite) => <div key={suite}><strong>{suiteName(suite)} v{p.datasets[suite].version}</strong>
        <code>{p.datasets[suite].sha256}</code></div>)}
      {revisions.map((rev) => <div key={rev}><strong>{l(rev)}</strong><code>{p.revisions[rev]}</code></div>)}
    </details>
  </Panel>
}

function Downloads({ lang }: { lang: Lang }) {
  const l = words(lang)
  const suffix = lang === 'zh' ? '.zh-CN.md' : '.md'
  const files: [Word, string][] = [
    ['pairedJson', cross + 'report.json'], ['summaryCsv', cross + 'summary.csv'],
    ['pairedCsv', cross + 'paired-runs.csv'], ['effectsCsv', cross + 'effects.csv'],
    ['raw8', cross + '8b-raw-runs.jsonl.gz'], ['baselineJson', formal + 'report.json'],
    ['raw4', formal + 'raw-runs.jsonl.gz'], ['report', 'docs/qwen3-cross-model' + suffix],
    ['formalReport', 'docs/qwen3-formal-study' + suffix], ['protocolFile', 'benchmarks/qwen3_study/PROTOCOL.md'],
  ]
  return <Panel title={l('downloads')} icon={<Download size={20} />}>
    <div className="research-downloads">{files.map(([label, path]) => <a key={label} className="button secondary small"
      href={archiveUrl(path)} download>{l(label)}</a>)}</div>
    <h3 className="research-subtitle">{l('commands')}</h3><pre>{reproduction}</pre>
  </Panel>
}

export function Research({ lang, t }: Props) {
  const l = words(lang)
  const [archive, setArchive] = useState<Archive | null>(null)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [filter, setFilter] = useState<Filter>(initial)
  useEffect(() => {
    const controller = new AbortController()
    fetch(archiveUrl('data.json'), { signal: controller.signal }).then((response) => {
      if (!response.ok) throw new Error('Archive unavailable')
      return response.json() as Promise<Archive>
    }).then(setArchive).catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => controller.abort()
  }, [attempt])
  const choose = <K extends keyof Filter,>(key: K) => (value: Filter[K]) => setFilter((previous) => ({ ...previous, [key]: value }))
  if (!archive) return failed ? <div className="research-load"><Alert>{l('unavailable')}</Alert>
    <button className="button secondary" onClick={() => { setFailed(false); setAttempt(attempt + 1) }}>{l('reload')}</button></div>
    : <p role="status">{l('loading')}</p>
  const o = archive.overview
  const selected = selectQuality(archive, filter)
  const overview: [Word, number][] = [['records', o.records], ['pairs', o.pairs], ['models', o.models],
    ['strategies', o.strategies], ['tasks', o.tasks.basic + o.tasks.holdout]]
  return <div className="research">
    <dl className="research-overview" aria-label={t('research')}>{overview.map(([label, value]) =>
      <div className="panel" key={label}><dt>{l(label)}</dt><dd>{number(value, lang)}</dd>
        {label === 'tasks' && <small>Basic {o.tasks.basic} · Holdout {o.tasks.holdout}</small>}</div>)}</dl>
    <Panel title={l('compare')} note={l('qualityNote')} icon={<SlidersHorizontal size={20} />}>
      <div className="research-filters">
        <Select label={l('models')} value={filter.model} onChange={choose('model')}
          choices={[[ 'both', l('both')], ...models.map((m) => [m, m] as const)]} />
        <Select label={t('suite')} value={filter.suite} onChange={choose('suite')}
          choices={suites.map((suite) => [suite, suiteName(suite)])} />
        <Select label={l('revision')} value={filter.revision} onChange={choose('revision')}
          choices={revisions.map((rev) => [rev, l(rev)])} />
        <Select label={t('strategy')} value={filter.strategy} onChange={choose('strategy')}
          choices={[[ 'all', l('all')], ...strategies.map((s) => [s, t(s)] as const)]} />
      </div>
      <div className="research-charts" aria-live="polite">
        <RateChart title={t('exactMatch')} rows={selected.rows.map((r) => ({ model: r.model, rate: r.answer }))} lang={lang} />
        <RateChart title={l('path')} rows={selected.rows.map((r) => ({ model: r.model, rate: r.path }))} lang={lang}
          note={filter.strategy === 'all' ? l('pathNote') : filter.strategy === 'direct' ? l('directPath') : undefined} />
      </div>
    </Panel>
    <Effects archive={archive} selected={selected} lang={lang} t={t} />
    <Resources archive={archive} filter={filter} lang={lang} t={t} />
    <Ablation archive={archive} model={filter.model} lang={lang} t={t} />
    <Failures archive={archive} lang={lang} t={t} />
    <Protocol archive={archive} lang={lang} />
    <Panel title={l('limits')} icon={<BookOpen size={20} />}>
      <p>{lang === 'zh' ? `基础集 ${o.tasks.basic} 道题，留出集 ${o.tasks.holdout} 道题，每题使用 ${archive.protocol.seeds.length} 个固定种子。`
        : `${o.tasks.basic} Basic and ${o.tasks.holdout} holdout tasks, with ${archive.protocol.seeds.length} fixed seeds per task.`}</p>
      <ul className="research-limits">{(['limitScope', 'limitMatch', 'limitDependence', 'limitTruncation'] as const)
        .map((key) => <li key={key}>{l(key)}</li>)}</ul>
    </Panel>
    <Downloads lang={lang} />
  </div>
}
