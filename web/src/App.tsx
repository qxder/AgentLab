import { BookOpen, ChartNoAxesCombined, CircleHelp, Clock3, FlaskConical, GitCompareArrows, Languages, Moon, PanelTop, Play,
  Radio, Sun, Workflow, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Benchmark } from './components/Benchmark'
import { Alert, Simulation, StatusBadge } from './components/common'
import { Comparison } from './components/Comparison'
import { History } from './components/History'
import { initialDraft, Playground } from './components/Playground'
import { Research } from './research/Research'
import {
  availableProviders, clearHistory, evaluate, execute, getReport, getRun, history, localAvailable,
  readPreference, savePreference, type Mode,
} from './experiment/platform'
import { defaults, restoreDraft, strategies, type Draft, type Progress, type Provider, type Report,
  type ReportSummary, type Run, type RunSummary, type Strategy } from './experiment/types'
import { detectLanguage, errorText, type Key, type Lang, translator } from './i18n'

const pages = [
  { id: 'playground', icon: PanelTop },
  { id: 'compare', icon: GitCompareArrows },
  { id: 'benchmark', icon: FlaskConical },
  { id: 'research', icon: ChartNoAxesCombined },
  { id: 'history', icon: Clock3 },
] as const
type Page = typeof pages[number]['id']
type Task = 'run' | 'compare' | 'benchmark'

function currentPage(): Page {
  return pages.find((item) => '#' + item.id === location.hash)?.id ?? 'playground'
}
function localizedError(error: unknown, lang: Lang) {
  const code = error instanceof Error ? error.message : 'benchmark_failed'
  return errorText(code, lang)
}

export default function App() {
  const [page, setPage] = useState<Page>(currentPage)
  const [lang, setLang] = useState<Lang>(() => readPreference('language', detectLanguage()))
  const [theme, setTheme] = useState<'dark' | 'light'>(() => readPreference('theme', 'dark'))
  const [mode, setMode] = useState<Mode>(() => localAvailable ? readPreference('mode', 'demo') : 'demo')
  const [draft, setDraft] = useState(initialDraft)
  const [comparison, setComparison] = useState<Draft>({ task: 'Calculate 24 * 17', provider: 'mock', config: defaults })
  const [provider, setProvider] = useState<Provider>('mock')
  const [strategy, setStrategy] = useState<Strategy>('tool-calling')
  const [lastDraft, setLastDraft] = useState<Draft | null>(null)
  const [result, setResult] = useState<Run | null>(null)
  const [runs, setRuns] = useState<Run[]>([])
  const [report, setReport] = useState<Report | null>(null)
  const [progress, setProgress] = useState<Progress | null>(null)
  const [records, setRecords] = useState<{ runs: RunSummary[]; reports: ReportSummary[] }>({ runs: [], reports: [] })
  const [available, setAvailable] = useState<Provider[]>(['mock'])
  const [connection, setConnection] = useState<'pending' | 'online' | 'offline'>('pending')
  const [active, setActive] = useState<Task | null>(null)
  const [message, setMessage] = useState<{ error?: unknown; note?: Key } | null>(null)
  const [revision, setRevision] = useState(0)
  const controller = useRef<AbortController | null>(null)
  const t = translator(lang)
  const busy = active !== null
  const demo = mode === 'demo'
  const researchPage = page === 'research'
  const ready = demo || connection === 'online'

  useEffect(() => {
    const change = () => { setPage(currentPage()); setMessage(null) }
    window.addEventListener('hashchange', change)
    return () => window.removeEventListener('hashchange', change)
  }, [])
  useEffect(() => {
    document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en'
    savePreference('language', lang)
  }, [lang])
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    savePreference('theme', theme)
  }, [theme])

  useEffect(() => {
    if (researchPage) return
    let current = true
    availableProviders(mode).then((choices) => {
      if (!current) return
      setAvailable(choices)
      setConnection('online')
      const valid = (id: Provider) => choices.includes(id) ? id : 'mock'
      setDraft((item) => ({ ...item, provider: valid(item.provider) }))
      setComparison((item) => ({ ...item, provider: valid(item.provider) }))
      setProvider((item) => valid(item))
    }).catch(() => { if (current) setConnection('offline') })
    return () => { current = false }
  }, [mode, revision, researchPage])

  const refreshHistory = useCallback(() => {
    let current = true
    history(mode).then((value) => { if (current) setRecords(value) })
      .catch((error) => { if (current) setMessage({ error }) })
    return () => { current = false }
  }, [mode])

  useEffect(() => {
    if (page === 'history' && !busy && ready) return refreshHistory()
  }, [page, busy, ready, refreshHistory, revision])

  function navigate(next: Page) {
    setPage(next)
    if (location.hash !== '#' + next) location.hash = next
    window.scrollTo({ top: 0 })
  }

  function switchMode() {
    const next = demo ? 'local' : 'demo'
    setMode(next)
    savePreference('mode', next)
    setConnection('pending')
    setAvailable(['mock'])
    setResult(null); setLastDraft(null); setRuns([]); setReport(null); setProgress(null)
    setRecords({ runs: [], reports: [] }); setMessage(null)
  }

  async function work(kind: Task, action: (signal: AbortSignal) => Promise<void>) {
    if (controller.current || !ready) return
    const abort = new AbortController()
    controller.current = abort
    setActive(kind)
    setMessage(null)
    try { await action(abort.signal) }
    catch (error) {
      if (kind === 'benchmark' && error instanceof DOMException && error.name === 'AbortError')
        setMessage({ note: 'benchmarkCancelled' })
      else setMessage({ error })
    } finally {
      controller.current = null
      setActive(null)
    }
  }
  const cancel = () => controller.current?.abort()

  function startRun(input: Draft) {
    void work('run', async (signal) => {
      setLastDraft(input)
      setResult(null)
      await execute(mode, input, signal, setResult, true)
    })
  }

  function startCompare() {
    void work('compare', async (signal) => {
      setRuns([])
      for (const kind of strategies) {
        if (signal.aborted) break
        const result = await execute(mode, { ...comparison, config: { ...comparison.config, strategy: kind } }, signal,
          (value) => setRuns((previous) => [...previous.filter((item) => item.config.strategy !== kind), value]))
        if (result.status === 'cancelled') break
      }
      if (signal.aborted) setMessage({ note: 'comparisonCancelled' })
    })
  }

  function startBenchmark() {
    void work('benchmark', async (signal) => {
      setReport(null); setProgress({ completed: 0, total: null })
      setReport(await evaluate(mode, provider, { ...defaults, strategy }, signal, setProgress))
    })
  }

  async function openRun(id: string) {
    try {
      const run = await getRun(mode, id)
      const stored = restoreDraft(run)
      const normalized = { ...stored, config: { ...defaults, ...stored.config } }
      setDraft({ ...normalized, provider: available.includes(stored.provider) ? stored.provider : 'mock' })
      setLastDraft(available.includes(stored.provider) ? normalized : null)
      setResult(run); setMessage(null); navigate('playground')
    } catch (error) { setMessage({ error }) }
  }

  async function openReport(id: string) {
    try {
      const saved = await getReport(mode, id)
      setReport(saved); setProgress(null); setMessage(null); navigate('benchmark')
    } catch (error) { setMessage({ error }) }
  }

  async function resetHistory() {
    if (!window.confirm(t(demo ? 'clearDemo' : 'clearLocal'))) return
    try {
      await clearHistory(mode)
      setRecords({ runs: [], reports: [] })
      setResult(null); setLastDraft(null); setRuns([]); setReport(null); setProgress(null)
    } catch (error) { setMessage({ error }) }
  }

  const subtitle: Record<Page, Key> = {
    playground: 'playgroundSub', compare: 'compareSub', benchmark: 'benchmarkSub', history: 'historySub', research: 'researchSub',
  }
  return <div className="shell">
    <aside className="sidebar">
      <a className="brand" href="#playground" onClick={() => navigate('playground')}>
        <span className="brand-icon"><Workflow size={23} aria-hidden="true" /></span>
        <strong>AgentLab</strong><small>v0.3.0</small>
      </a>
      <nav aria-label={t('workspace')} className="navigation">
        <span className="nav-label">{t('workspace')}</span>
        {pages.map(({ id, icon: Icon }) => <a key={id} href={'#' + id}
          onClick={() => navigate(id)} aria-current={page === id ? 'page' : undefined}>
          <Icon size={19} aria-hidden="true" /><span>{t(id)}</span>
        </a>)}
      </nav>
      <div className="sidebar-foot">
        <div className="environment">
          <Radio size={17} aria-hidden="true" /><div><strong>{t(page === 'research' ? 'research' : demo ? 'demo' : 'local')}</strong>
            <small>{t(page === 'research' ? 'archivedResearch' : demo ? 'offline' : connection === 'online' ? 'connected' :
              connection === 'offline' ? 'localDisconnected' : 'configuring')}</small></div>
        </div>
        <a href={lang === 'zh' ? 'https://github.com/qxder/AgentLab/blob/main/README.zh-CN.md' :
          'https://github.com/qxder/AgentLab'} target="_blank" rel="noreferrer"><BookOpen size={17} />{t('help')}</a>
      </div>
    </aside>
    <main>
      <header className="topbar">
        <span className="top-context"><span>{t('workspace')}</span><span aria-hidden="true">/</span><strong>{t(page)}</strong></span>
        <div className="preferences" aria-label={t('controls')}>
          {busy && <span className="global-status"><StatusBadge status="running" t={t} /></span>}
          {localAvailable && page !== 'research' && <button className="button quiet small" aria-label={t('toggleMode')} onClick={switchMode} disabled={busy}>
            <Radio size={16} />{t(demo ? 'demo' : 'local')}
          </button>}
          <button className="icon-button lang-button" title={t('language')} aria-label={t('language')}
            onClick={() => setLang(lang === 'en' ? 'zh' : 'en')}><Languages size={17} />{lang === 'en' ? 'EN' : '中文'}</button>
          <button className="icon-button" title={t('theme')} aria-label={t('theme')}
            onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>{theme === 'dark' ? <Sun size={19} /> : <Moon size={19} />}</button>
        </div>
      </header>
      <div className="content">
        <div className="page-head">
          <div><h1>{t(page === 'playground' ? 'playgroundTitle' : page)}</h1><p>{t(subtitle[page])}</p></div>
          {page === 'research' ? <span className="simulation live"><ChartNoAxesCombined size={15} />{t('archivedResearch')}</span>
            : demo ? <Simulation t={t} /> : <span className="simulation live"><Radio size={15} />{t('local')}</span>}
        </div>
        {page !== 'research' && !demo && connection === 'offline' && <div className="connection-alert"><Alert>{errorText('local_unreachable', lang)}</Alert>
          <button className="button secondary small" onClick={() => { setConnection('pending'); setRevision((value) => value + 1) }}>{t('refresh')}</button></div>}
        {message && <div className="message" role={message.error ? 'alert' : 'status'}>
          <CircleHelp size={18} aria-hidden="true" /><span>{message.error ? localizedError(message.error, lang) : t(message.note ?? 'none')}</span>
          <button className="icon-button" aria-label={t('cancel')} onClick={() => setMessage(null)}><X size={17} /></button></div>}
        {page === 'playground' && <Playground draft={draft} setDraft={setDraft} result={result} available={available} demo={demo}
          t={t} lang={lang} busy={busy} activeRun={active === 'run'} ready={ready} submit={startRun} cancel={cancel}
          rerun={lastDraft ? () => startRun(lastDraft) : null} announce={(note) => setMessage({ note })} />}
        {page === 'compare' && <Comparison draft={comparison} setDraft={setComparison} runs={runs} available={available}
          t={t} lang={lang} busy={busy} active={active === 'compare'} ready={ready} submit={startCompare} cancel={cancel} />}
        {page === 'benchmark' && <Benchmark report={report} progress={progress} active={active === 'benchmark'} busy={busy}
          ready={ready} provider={provider} setProvider={setProvider} strategy={strategy} setStrategy={setStrategy}
          available={available} submit={startBenchmark} cancel={cancel} openRun={openRun} t={t} />}
        {page === 'research' && <Research lang={lang} t={t} />}
        {page === 'history' && <History {...records} refresh={() => setRevision((value) => value + 1)}
          clear={() => { void resetHistory() }} openRun={openRun} openReport={openReport} busy={busy || !ready} t={t} lang={lang} />}
        {page !== 'playground' && active === 'run' && <button className="floating-action button secondary"
          onClick={() => navigate('playground')}><Play size={15} />{t('playground')}</button>}
      </div>
    </main>
  </div>
}
