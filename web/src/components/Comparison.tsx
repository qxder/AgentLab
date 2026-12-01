import { ChartNoAxesColumnIncreasing, GitCompareArrows, Play, Square } from 'lucide-react'
import type { Draft, Provider, Run } from '../experiment/types'
import { strategies } from '../experiment/types'
import { errorText, type Lang, type Translate } from '../i18n'
import { millis, ProviderSelect, Simulation, StatusBadge } from './common'
import { Trace } from './Trace'

export function Comparison({ draft, setDraft, runs, available, busy, active, ready, submit, cancel, t, lang }: {
  draft: Draft; setDraft: (draft: Draft) => void; runs: Run[]; available: Provider[]
  busy: boolean; active: boolean; ready: boolean; submit: () => void; cancel: () => void; t: Translate; lang: Lang
}) {
  const dimensions = [
    { label: t('steps'), value: (run: Run) => run.steps, format: String },
    { label: t('toolCalls'), value: (run: Run) => run.tool_calls, format: String },
    { label: t('elapsed'), value: (run: Run) => run.elapsed_ms, format: millis },
  ]
  return <div className="section-stack">
    <form className="panel comparison-setup" onSubmit={(event) => { event.preventDefault(); if (!busy && ready) submit() }}>
      <div className="panel-head"><span className="panel-symbol"><GitCompareArrows size={20} /></span>
        <div><h2>{t('config')}</h2><p>{t('sameLimits')}</p></div>{draft.provider === 'mock' && <Simulation t={t} />}</div>
      <div className="table-form">
        <label className="field">{t('task')}<textarea required rows={2} maxLength={16000} value={draft.task} disabled={busy || !ready}
          onChange={(event) => setDraft({ ...draft, task: event.target.value })} /></label>
        <ProviderSelect value={draft.provider} choices={available} change={(provider) => setDraft({ ...draft, provider })}
          t={t} disabled={busy || !ready} />
        {active ? <button type="button" className="button primary" onClick={cancel}><Square size={16} />{t('cancel')}</button> :
          <button className="button primary" disabled={busy || !ready}><Play size={16} />{t('compareRun')}</button>}
      </div>
    </form>
    {runs.length === 0 ? <div className="panel empty"><div className="empty-icon"><ChartNoAxesColumnIncreasing size={30} /></div>
      <h3>{t('comparisonMetrics')}</h3><p>{t('compareEmpty')}</p></div> : <>
      <section className="panel comparison-results">
        <div className="panel-head"><span className="panel-symbol"><ChartNoAxesColumnIncreasing size={20} /></span>
          <div><h2>{t('comparisonMetrics')}</h2><p>{runs[0].task}</p></div>
          {runs[0].config.model_settings.provider === 'mock' && <Simulation t={t} />}</div>
        <div className="charts">{dimensions.map(({ label, value, format }) => {
          const maximum = Math.max(1, ...runs.map((run) => value(run) ?? 0))
          return <div className="chart" key={label}><h3>{label}</h3>
            {runs.map((run) => <div className="bar-row" key={run.id}>
              <span>{t(run.config.strategy)}</span>
              <div className="bar-track" aria-hidden="true"><div className={run.config.strategy}
                style={{ width: ((value(run) ?? 0) / maximum * 100) + '%' }} /></div>
              <strong>{value(run) === null ? '—' : format(value(run) as number)}</strong>
            </div>)}
          </div>
        })}</div>
        <div className="table-scroll"><table><thead><tr>
          <th scope="col">{t('strategy')}</th><th scope="col">{t('status')}</th><th scope="col">{t('steps')}</th>
          <th scope="col">{t('toolCalls')}</th><th scope="col">{t('elapsed')}</th><th scope="col">{t('output')}</th>
          <th scope="col">{t('failure')}</th><th scope="col">{t('tokenUsage')}</th><th scope="col">{t('cost')}</th>
        </tr></thead><tbody>
          {strategies.flatMap((strategy) => {
            const run = runs.find((item) => item.config.strategy === strategy)
            return run ? [<tr key={run.id}><th scope="row">{t(run.config.strategy)}</th><td><StatusBadge status={run.status} t={t} /></td>
              <td>{run.steps}</td><td>{run.tool_calls}</td><td>{millis(run.elapsed_ms)}</td><td className="wrapped">{run.output ?? '—'}</td>
              <td className="wrapped">{run.error ? errorText(run.error.code, lang, run.error.message) : '—'}</td>
              <td>{run.token_usage === 'unavailable' ? t('unavailable') : run.token_usage.total_tokens}</td>
              <td>{run.cost_usd === 'unavailable' ? t('unavailable') : run.cost_usd.toPrecision(3)}</td></tr>] : []
          })}
        </tbody></table></div>
      </section>
      <section><h2 className="section-title">{t('sideBySide')}</h2>
        <div className="compare-traces">{runs.map((run) => <Trace key={run.id} run={run} compact t={t} lang={lang} />)}</div>
      </section>
    </>}
  </div>
}
