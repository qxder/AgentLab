import { AlertCircle, Download, FlaskConical } from 'lucide-react'
import type { ReactNode } from 'react'
import type { Translate } from '../i18n'
import type { Provider, Status } from '../experiment/types'

export const providerLabel = (provider: Provider, t: Translate) =>
  t(provider === 'openai-compatible' ? 'openai' : provider === 'local' ? 'localProvider' : 'mock')

export function ProviderSelect({ value, choices, change, t, disabled }: {
  value: Provider; choices: Provider[]; change: (provider: Provider) => void; t: Translate; disabled?: boolean
}) {
  return <label className="field">{t('provider')}
    <select value={value} onChange={(event) => change(event.target.value as Provider)} disabled={disabled}>
      {choices.map((provider) => <option key={provider} value={provider}>{providerLabel(provider, t)}</option>)}
    </select>
  </label>
}

export function StatusBadge({ status, t }: { status: Status | 'ready'; t: Translate }) {
  return <span className={'status ' + status}><span className="status-dot" />{t(status)}</span>
}

export function Simulation({ t }: { t: Translate }) {
  return <span className="simulation"><FlaskConical size={14} aria-hidden="true" />{t('simulated')}</span>
}

export const millis = (value: number | null) => value === null ? '—' : value.toFixed(value >= 10 ? 1 : 2) + ' ms'
export const percentage = (value: number | null) => value === null ? '—' :
  (value * 100).toLocaleString(undefined, { maximumFractionDigits: 2 }) + '%'

export function MetricsStrip({ metrics }: { metrics: { label: string; value: ReactNode }[] }) {
  return <dl className="metrics">{metrics.map(({ label, value }) =>
    <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
}

export function ExportButton({ onClick, label }: { onClick: () => void; label: string }) {
  return <button className="button quiet small" onClick={onClick}><Download size={16} aria-hidden="true" />{label}</button>
}

export function Alert({ children }: { children: ReactNode }) {
  return <div className="alert" role="alert"><AlertCircle size={18} aria-hidden="true" /><span>{children}</span></div>
}
