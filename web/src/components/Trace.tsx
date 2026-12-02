import { Activity, Box, Braces, Check, CircleAlert, Clock3, GitBranch, ListChecks, Pause, Play,
  RotateCcw, SkipForward, Sparkles, Terminal, Workflow } from 'lucide-react'
import { useEffect, useId, useState } from 'react'
import { downloadJson } from '../experiment/platform'
import type { Event, Run } from '../experiment/types'
import { errorText, type Lang, type Translate } from '../i18n'
import { Alert, ExportButton, MetricsStrip, millis, StatusBadge } from './common'

function title(event: Event, t: Translate) {
  if (event.type === 'tool') return event.name ? t(event.name) : t('toolResult')
  if (event.error === 'invalid_model_output') return t('invalidActionShape')
  switch (event.output?.kind) {
    case 'plan': return t('planCreated')
    case 'final': return t('modelFinal')
    case 'fail': return t('modelFail')
    case 'step_done': return t('stepDone')
    default: return t(event.error ? 'modelProblem' : 'modelAction')
  }
}

function EventRow({ event, t }: { event: Event; t: Translate }) {
  const action = event.output
  const failed = event.error || event.result?.ok === false || action?.kind === 'fail'
  const Icon = event.type === 'tool' ? Box : action?.kind === 'plan' ? ListChecks :
    action?.kind === 'step_done' ? Check : Sparkles
  return <details className={'event ' + (failed ? 'event-failed' : event.type === 'tool' ? 'event-tool' : '')}>
    <summary>
      <span className="event-icon"><Icon size={16} aria-hidden="true" /></span>
      <span className="event-title">{title(event, t)}
        <small>{event.type === 'tool' ? event.name : action?.kind === 'tool' ? action.name : event.phase}
          {event.plan_step !== null && ' · ' + (event.plan_step + 1)}</small>
      </span>
      {failed && <CircleAlert className="event-error" size={15} aria-label={t('failed')} />}
      <span className="event-duration">{millis(event.duration_ms)}</span>
    </summary>
    <div className="event-detail">
      {action?.kind === 'plan' && <ol>{action.steps.map((text, index) => <li key={index}>{text}</li>)}</ol>}
      {action?.kind === 'step_done' && <p>{action.summary}</p>}
      {action?.kind === 'final' && <p>{action.answer}</p>}
      {event.error && <p><code>{event.error}</code></p>}
      {event.retry_of !== undefined && <p>{t('retryStep')} {event.retry_of}</p>}
      {event.type === 'tool' && <div className="event-observation">
        <code>{JSON.stringify(event.arguments)}</code>
        {event.result && <code>{event.result.ok ? JSON.stringify(event.result.data) : event.result.code}</code>}
      </div>}
      <details className="event-json">
        <summary><Braces size={14} aria-hidden="true" />{t('showJson')}</summary>
        <pre>{JSON.stringify(event, null, 2)}</pre>
      </details>
    </div>
  </details>
}

export type TraceRun = Omit<Run, 'config'> & {
  config: Pick<Run['config'], 'strategy'> & {
    model_settings: Pick<Run['config']['model_settings'], 'model' | 'provider'>
  }
}

export function Trace({ run, t, lang, compact = false }: {
  run: TraceRun | null; t: Translate; lang: Lang; compact?: boolean
}) {
  const heading = useId()
  const [cursor, setCursor] = useState<number | null>(null)
  const [playing, setPlaying] = useState(false)
  const count = run?.events.length ?? 0
  const shown = Math.min(cursor ?? count, count)
  const finished = run !== null && run.status !== 'running'

  useEffect(() => {
    if (!playing) return
    if (shown >= count) {
      const timer = setTimeout(() => setPlaying(false), 0)
      return () => clearTimeout(timer)
    }
    const timer = setTimeout(() => setCursor(shown + 1), 480)
    return () => clearTimeout(timer)
  }, [playing, shown, count])

  const play = () => {
    if (playing) { setPlaying(false); return }
    if (shown === count) setCursor(0)
    setPlaying(true)
  }
  const reset = () => { setCursor(0); setPlaying(count > 0) }
  return <section className={'panel trace ' + (compact ? 'compact' : '')} aria-labelledby={heading}>
    <div className="panel-head">
      <span className="panel-symbol"><Activity size={20} aria-hidden="true" /></span>
      <div><h2 id={heading}>{compact && run ? t(run.config.strategy) : t('trace')}</h2>
        {!compact && <p>{t('traceSub')}</p>}</div>
      <StatusBadge status={run?.status ?? 'ready'} t={t} />
    </div>
    <MetricsStrip metrics={[
      { label: t('elapsed'), value: millis(run?.elapsed_ms ?? null) },
      { label: t('steps'), value: run?.steps ?? '—' },
      { label: t('toolCalls'), value: run?.tool_calls ?? '—' },
    ]} />
    {!run ? <div className="empty trace-empty">
      <div className="empty-icon"><Workflow size={33} aria-hidden="true" /></div>
      <h3>{t('traceEmpty')}</h3><p>{t('traceEmptySub')}</p>
    </div> : <>
      <div className="trace-toolbar" aria-label={t('trace')}>
        <button className="icon-button" title={t(playing ? 'pause' : 'play')} aria-label={t(playing ? 'pause' : 'play')}
          disabled={!finished || !count} onClick={play}>{playing ? <Pause size={17} /> : <Play size={17} />}</button>
        <button className="icon-button" title={t('stepForward')} aria-label={t('stepForward')} disabled={!finished || !count}
          onClick={() => { setPlaying(false); setCursor(shown === count ? 1 : shown + 1) }}><SkipForward size={17} /></button>
        <button className="icon-button" title={t('replay')} aria-label={t('replay')} disabled={!finished || !count}
          onClick={reset}><RotateCcw size={17} /></button>
        <input className="trace-range" type="range" min={0} max={count} value={shown} aria-label={t('trace')}
          disabled={!finished || !count} onChange={(event) => { setPlaying(false); setCursor(Number(event.target.value)) }} />
        <span className="event-count">{shown} / {count}</span>
        {!compact && <ExportButton label={t('export')} onClick={() => downloadJson('agentlab-run-' + run.id, run)} />}
      </div>
      <div className="timeline">
        <div className="trace-input"><Terminal size={16} aria-hidden="true" />
          <div><strong>{t('taskInput')}</strong><p>{run.task}</p></div></div>
        {run.events.slice(0, shown).map((event) => <EventRow key={event.sequence} event={event} t={t} />)}
      </div>
      {finished && shown === count && run.error && <div className="trace-result">
        <Alert><strong>{errorText(run.error.code === 'model_reported_failure' && run.config.model_settings.provider === 'mock'
          ? 'mock_unsupported' : run.error.code, lang, run.error.message)}</strong><code>{run.error.code}</code></Alert>
      </div>}
      {finished && shown === count && run.output !== null && <div className="trace-result output">
        <div><Check size={17} aria-hidden="true" /><h3>{t('output')}</h3></div><p>{run.output}</p>
      </div>}
      {!compact && <footer className="trace-foot"><GitBranch size={14} aria-hidden="true" />
        {run.config.model_settings.provider === 'mock' ? t('simulated') + ' · ' : ''}{run.config.model_settings.model}
        <span><Clock3 size={14} aria-hidden="true" />{new Date(run.started_at).toLocaleTimeString(lang === 'zh' ? 'zh-CN' : 'en')}</span>
      </footer>}
    </>}
  </section>
}
