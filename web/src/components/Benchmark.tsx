import { ChevronDown, ClipboardCheck, FlaskConical, Play, Square } from 'lucide-react'
import { useState } from 'react'
import { csv } from '../experiment/benchmark'
import { suite } from '../experiment/data'
import { download, downloadJson } from '../experiment/platform'
import { strategies, type Progress, type Provider, type Report, type Strategy } from '../experiment/types'
import type { Translate } from '../i18n'
import { ExportButton, MetricsStrip, millis, percentage, ProviderSelect, Simulation } from './common'

type Props = {
  report: Report | null; progress: Progress | null; active: boolean; busy: boolean; ready: boolean
  provider: Provider; setProvider: (provider: Provider) => void; strategy: Strategy; setStrategy: (strategy: Strategy) => void
  available: Provider[]; submit: () => void; cancel: () => void; openRun: (id: string) => void; t: Translate
}
export function Benchmark({ report, progress, active, busy, ready, provider, setProvider, strategy, setStrategy,
  available, submit, cancel, openRun, t }: Props) {
  const [filter, setFilter] = useState('all')
  const answerCount = suite.cases.filter((item) => item.answer !== undefined).length
  const guardCount = suite.cases.length - answerCount
  const rows = report?.cases.filter((row) => filter === 'all' || (row.exact_match === null) === (filter === 'guard')) ?? []
  const failure = report ? Object.entries(report.metrics.failure_distribution) : []
  const observedErrors = report ? Object.entries(report.metrics.runtime_error_distribution) : []
  return <div className="section-stack">
    <form className="panel" onSubmit={(event) => { event.preventDefault(); if (!busy && ready) submit() }}>
      <div className="panel-head"><span className="panel-symbol"><FlaskConical size={20} /></span>
        <div><h2>{t('config')}</h2><p>{answerCount} {t('answerCases')} · {guardCount} {t('guardCases')}</p></div>
        {provider === 'mock' && <Simulation t={t} />}</div>
      <div className="table-form bench-form">
        <label className="field">{t('suite')}<select value={suite.id} onChange={() => undefined} disabled={busy || !ready}>
          <option value={suite.id}>Basic · v{suite.version}</option></select></label>
        <ProviderSelect choices={available} value={provider} change={setProvider} t={t} disabled={busy || !ready} />
        <label className="field">{t('strategy')}<select value={strategy} disabled={busy || !ready}
          onChange={(event) => setStrategy(event.target.value as Strategy)}>
          {strategies.map((item) => <option key={item} value={item}>{t(item)}</option>)}</select></label>
        {active ? <button type="button" className="button primary" onClick={cancel}><Square size={16} />{t('cancel')}</button> :
          <button className="button primary" disabled={busy || !ready}><Play size={16} />{t('runSuite')}</button>}
      </div>
      {progress && <div className="benchmark-progress">
        <label><span>{t('benchmarkProgress')}</span><strong>{progress.completed} / {progress.total ?? '—'}</strong>
          <progress value={progress.total === null ? undefined : progress.completed} max={progress.total ?? undefined} /></label>
      </div>}
    </form>
    {!report ? <div className="panel empty"><div className="empty-icon"><ClipboardCheck size={30} /></div>
      <h3>{t('caseDetails')}</h3><p>{t('benchmarkEmpty')}</p></div> : <>
      <section className="panel benchmark-result">
        <div className="panel-head"><span className="panel-symbol"><ClipboardCheck size={20} /></span>
          <div><h2>{t('comparisonMetrics')}</h2><p>Basic v{report.suite.version} · {report.config.model_settings.model} · {t(report.config.strategy)}</p></div>
          {report.experiment_type === 'simulation' ? <Simulation t={t} /> : <span className="simulation live">{t('modelEvaluation')}</span>}</div>
        <MetricsStrip metrics={[
          { label: t('taskSuccess'), value: percentage(report.metrics.task_success_rate) },
          { label: t('exactMatch'), value: percentage(report.metrics.exact_match) },
          { label: t('toolCalls'), value: report.metrics.tool_call_count },
          { label: t('averageLatency'), value: millis(report.metrics.average_latency_ms) },
        ]} />
        <div className="benchmark-breakdown">
          <div><h3>{t('answerCases')}</h3><strong>{report.answer_metrics.passed} / {report.answer_metrics.tasks}</strong></div>
          <div><h3>{t('guardCases')}</h3><strong>{report.guard_metrics.passed} / {report.guard_metrics.tasks}</strong></div>
          <div><h3>{t('failureDistribution')}</h3>{failure.length ? <ul>{failure.map(([reason, count]) =>
            <li key={reason}><code>{reason}</code><strong>{count}</strong></li>)}</ul> : <p>{t('failureNone')}</p>}</div>
        </div>
        <details className="runtime-errors"><summary>{t('runtimeErrors')}<ChevronDown size={16} /></summary>
          {observedErrors.length ? <ul>{observedErrors.map(([reason, count]) => <li key={reason}><code>{reason}</code><strong>{count}</strong></li>)}</ul>
            : <p>{t('noRuntimeErrors')}</p>}
        </details>
      </section>
      <section className="panel cases">
        <div className="case-head">
          <h2>{t('caseDetails')}</h2>
          <select aria-label={t('caseDetails')} value={filter} onChange={(event) => setFilter(event.target.value)}>
            <option value="all">{t('allCases')}</option><option value="answer">{t('answerCases')}</option>
            <option value="guard">{t('guardCases')}</option>
          </select>
          <ExportButton label={t('export')} onClick={() => downloadJson('agentlab-benchmark-' + report.id, report)} />
          <ExportButton label={t('exportCsv')} onClick={() => download('agentlab-benchmark-' + report.id + '.csv',
            csv(report), 'text/csv;charset=utf-8')} />
        </div>
        {rows.map((row) => {
          const reference = report.suite.id === suite.id && report.suite.version === suite.version ?
            suite.cases.find((item) => item.id === row.id) : undefined
          const guard = row.exact_match === null
          return <details className="case" key={row.run_id}>
            <summary><span className={row.passed ? 'case-pass' : 'case-fail'}>{t(row.passed ? 'passed' : 'missed')}</span>
              <span className="case-id">{row.id}</span><strong>{reference?.task ?? row.category}</strong>
              <span className={guard ? 'case-guard' : 'case-answer'}>{t(guard ? 'guard' : 'answer')}</span>
              <ChevronDown size={16} /></summary>
            <div className="case-detail"><dl>
              <div><dt>{t(guard ? 'expectedError' : 'expectedAnswer')}</dt><dd>{(guard ? reference?.error : reference?.answer) ?? '—'}</dd></div>
              <div><dt>{t(guard ? 'observedError' : 'output')}</dt><dd>{(guard ? row.observed_error : row.output) ?? '—'}</dd></div>
              <div><dt>{t('toolCalls')}</dt><dd>{row.tool_calls}</dd></div>
              <div><dt>{t('elapsed')}</dt><dd>{millis(row.latency_ms)}</dd></div>
            </dl><button className="button secondary small" onClick={() => openRun(row.run_id)} disabled={busy}>{t('openTrace')}</button></div>
          </details>
        })}
      </section>
    </>}
  </div>
}
