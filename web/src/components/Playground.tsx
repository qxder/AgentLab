import { Bookmark, ChevronDown, FlaskConical, Play, RotateCcw, Settings2, Square, Wrench } from 'lucide-react'
import type { Config, Draft, Provider, Run } from '../experiment/types'
import { defaults, strategies, toolNames } from '../experiment/types'
import { readPreference, saveDraft } from '../experiment/platform'
import type { Key, Lang, Translate } from '../i18n'
import { ProviderSelect } from './common'
import { Trace } from './Trace'

const examples: { label: Key; task: string; config?: Partial<Config> }[] = [
  { label: 'multiTool', task: 'Query catalog.json at stations.2.capacity and multiply by 2',
    config: { strategy: 'plan-execute' } },
  { label: 'arithmetic', task: 'Calculate 24 * 17' },
  { label: 'textSearch', task: "Find 'telescope' in document observatory.txt" },
  { label: 'budgetExample', task: 'Calculate 24 * 17', config: { max_tool_calls: 0 } },
]
export const initialDraft: Draft = {
  task: examples[0].task, provider: 'mock',
  config: { ...defaults, ...examples[0].config },
}

type Props = {
  draft: Draft; setDraft: (value: Draft) => void; result: Run | null; t: Translate; lang: Lang
  available: Provider[]; demo: boolean; busy: boolean; activeRun: boolean; ready: boolean
  submit: (draft: Draft) => void; cancel: () => void; rerun: (() => void) | null
  announce: (key: Key) => void
}
export function Playground({ draft, setDraft, result, t, lang, available, demo, busy, activeRun, ready,
  submit, cancel, rerun, announce }: Props) {
  const update = (patch: Partial<Config>) => setDraft({ ...draft, config: { ...draft.config, ...patch } })
  const enabled = draft.config.enabled_tools ?? [...toolNames]
  const limits: { key: 'max_steps' | 'max_tool_calls' | 'timeout'; label: Key; min: number; max: number; step: string }[] = [
    { key: 'max_steps', label: 'maxSteps', min: 1, max: 100, step: '1' },
    { key: 'max_tool_calls', label: 'toolBudget', min: 0, max: 100, step: '1' },
    { key: 'timeout', label: 'timeLimit', min: 0.01, max: 600, step: 'any' },
  ]
  return <div className="playground workspace-grid">
    <form className="panel setup" onSubmit={(event) => { event.preventDefault(); if (!busy && ready) submit(draft) }}>
      <div className="panel-head"><span className="panel-symbol"><Settings2 size={20} aria-hidden="true" /></span>
        <div><h2>{t('config')}</h2><p>{demo ? t('fixedModel') : t('localNote')}</p></div>
      </div>
      <fieldset disabled={busy || !ready} className="form-body">
        <label className="field">{t('task')}
          <textarea rows={4} maxLength={16000} required placeholder={t('taskPlaceholder')} value={draft.task}
            onChange={(event) => setDraft({ ...draft, task: event.target.value })}
            onKeyDown={(event) => { if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
              event.preventDefault(); event.currentTarget.form?.requestSubmit()
            } }} />
        </label>
        <div className="example-set"><span>{t('examples')}</span>
          <div className="chips">{examples.map(({ label, task, config }) =>
            <button className="chip" type="button" key={label} onClick={() => setDraft({
              task, provider: demo ? 'mock' : draft.provider, config: { ...defaults, ...config },
            })}>{t(label)}</button>)}
          </div>
        </div>
        <div className="duo">
          <ProviderSelect choices={available} value={draft.provider} change={(provider) => setDraft({ ...draft, provider })} t={t} />
          <label className="field">{t('strategy')}<select value={draft.config.strategy}
            onChange={(event) => update({ strategy: event.target.value as Config['strategy'] })}>
            {strategies.map((strategy) => <option key={strategy} value={strategy}>{t(strategy)}</option>)}
          </select></label>
        </div>
        <div className="control-group">
          <div className="group-title"><Settings2 size={16} aria-hidden="true" />{t('limits')}</div>
          <div className="limit-grid">{limits.map(({ key, label, min, max, step }) =>
            <label className="field" key={key}>{t(label)}
              <input type="number" required min={min} max={max} step={step}
                value={Number.isNaN(draft.config[key]) ? '' : draft.config[key]}
                onChange={(event) => update({ [key]: event.target.valueAsNumber })} />
            </label>)}
          </div>
        </div>
        <details className="tool-picker">
          <summary><Wrench size={16} aria-hidden="true" />{t('tools')}
            <span>{draft.config.strategy === 'direct' ? 0 : enabled.length} / {toolNames.length}</span><ChevronDown size={16} />
          </summary>
          {draft.config.strategy === 'direct' && <p>{t('toolsDirect')}</p>}
          <div>{toolNames.map((tool) =>
            <label className="check" key={tool}><input type="checkbox" checked={draft.config.strategy !== 'direct' && enabled.includes(tool)}
              disabled={draft.config.strategy === 'direct'} onChange={(event) => {
                update({ enabled_tools: event.target.checked ? [...enabled, tool] : enabled.filter((item) => item !== tool) })
              }} />{t(tool)}</label>)}</div>
        </details>
      </fieldset>
      <div className="form-foot">
        <div className="run-actions">
          {activeRun ? <button key="cancel" className="button primary" type="button" onClick={cancel}><Square size={16} />{t('cancel')}</button> :
            <button key="run" className="button primary" type="submit" disabled={busy || !ready}><Play size={17} />{t('run')}<kbd>Ctrl ↵</kbd></button>}
          <button className="button secondary" type="button" disabled={!rerun || busy || !ready} onClick={rerun ?? undefined}>
            <RotateCcw size={16} />{t('rerun')}</button>
        </div>
        <p className="demo-help"><FlaskConical size={16} aria-hidden="true" />{demo ? t('demoNote') : t('localNote')}</p>
        <div className="form-links">
          <button type="button" className="text-button" disabled={busy || !ready} onClick={() => {
            if (!Number.isFinite(draft.config.timeout) || !Number.isInteger(draft.config.max_steps)
                || !Number.isInteger(draft.config.max_tool_calls)) { announce('configMissing'); return }
            announce(saveDraft(draft) ? 'configSaved' : 'configStorage')
          }}><Bookmark size={14} />{t('saveConfig')}</button>
          <button type="button" className="text-button" disabled={busy || !ready} onClick={() => {
            const saved = readPreference<Draft | null>('draft', null)
            if (!saved) announce('configMissing')
            else setDraft({ ...saved, provider: available.includes(saved.provider) ? saved.provider : 'mock' })
          }}>{t('loadConfig')}</button>
        </div>
      </div>
    </form>
    <div className="playground-trace">
      <Trace key={result?.id ?? 'empty'} run={result} t={t} lang={lang} />
      {demo && result && <p className="scope-note">{t('timingHint')}</p>}
    </div>
  </div>
}
