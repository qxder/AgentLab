import { ChevronRight, Clock3, Database, RefreshCw, Trash2 } from 'lucide-react'
import type { ReportSummary, RunSummary } from '../experiment/types'
import type { Lang, Translate } from '../i18n'
import { millis, percentage, StatusBadge } from './common'

export function History({ runs, reports, refresh, clear, openRun, openReport, busy, t, lang }: {
  runs: RunSummary[]; reports: ReportSummary[]; refresh: () => void; clear: () => void
  openRun: (id: string) => void; openReport: (id: string) => void; busy: boolean; t: Translate; lang: Lang
}) {
  const date = (iso: string) => new Date(iso).toLocaleString(lang === 'zh' ? 'zh-CN' : 'en', {
    dateStyle: 'medium', timeStyle: 'short',
  })
  return <div className="section-stack">
    <div className="history-controls">
      <button className="button secondary" onClick={refresh} disabled={busy}><RefreshCw size={16} />{t('refresh')}</button>
      <button className="button danger" onClick={clear} disabled={busy || (!runs.length && !reports.length)}>
        <Trash2 size={16} />{t('clear')}</button>
    </div>
    <section className="panel history-panel">
      <div className="panel-head"><span className="panel-symbol"><Clock3 size={20} /></span><div><h2>{t('runs')}</h2></div></div>
      {!runs.length && <p className="history-empty">{t('emptyRuns')}</p>}
      {runs.map((run) => <button className="history-row" key={run.id} onClick={() => openRun(run.id)} disabled={busy}>
        <span><strong>{run.task}</strong><small>{t(run.config.strategy)} · {run.config.model_settings.model} · {date(run.started_at)}</small></span>
        <span className="history-duration">{millis(run.elapsed_ms)}</span><StatusBadge status={run.status} t={t} />
        <ChevronRight size={18} aria-hidden="true" />
      </button>)}
    </section>
    <section className="panel history-panel">
      <div className="panel-head"><span className="panel-symbol"><Database size={20} /></span><div><h2>{t('reports')}</h2></div></div>
      {!reports.length && <p className="history-empty">{t('emptyReports')}</p>}
      {reports.map((report) => <button className="history-row" key={report.id} onClick={() => openReport(report.id)} disabled={busy}>
        <span><strong>{report.suite.id} v{report.suite.version}</strong>
          <small>{t(report.config.strategy)} · {report.config.model_settings.model} · {date(report.created_at)}</small></span>
        <span className="history-duration">{report.metrics.passed} / {report.metrics.tasks}</span>
        <span className="case-pass">{percentage(report.metrics.task_success_rate)}</span><ChevronRight size={18} aria-hidden="true" />
      </button>)}
    </section>
  </div>
}
