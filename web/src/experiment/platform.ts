import { runMockBenchmark } from './benchmark'
import { redact, runMock } from './mock'
import type { Config, Draft, Progress, Provider, Report, ReportSummary, Run, RunSummary } from './types'

declare const __LOCAL_MODE__: boolean
export const localAvailable = __LOCAL_MODE__
export type Mode = 'demo' | 'local'

export function readPreference<T>(key: string, fallback: T): T {
  try {
    const data = localStorage.getItem('agentlab.v2.' + key)
    return data === null ? fallback : JSON.parse(data) as T
  } catch { return fallback }
}

export function savePreference(key: string, value: unknown): boolean {
  try {
    localStorage.setItem('agentlab.v2.' + key, JSON.stringify(value))
    return true
  } catch { return false }
}

export function saveDraft(draft: Draft) {
  return savePreference('draft', { ...draft, task: redact(draft.task) })
}

function recent<T>(key: string) { return readPreference<T[]>(key, []) }
function append<T extends { id: string }>(key: string, item: T, limit: number) {
  let rows = [item, ...recent<T>(key).filter((row) => row.id !== item.id)].slice(0, limit)
  while (!savePreference(key, rows) && rows.length > 1)
    rows = rows.slice(0, Math.ceil(rows.length / 2))
}
const saveRun = (run: Run) => append('runs', run, 100)

async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch('/api' + path, {
      method, headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined, signal: AbortSignal.timeout(8000),
      cache: 'no-store',
    })
  } catch {
    throw new Error('local_unreachable')
  }
  if (!response.headers.get('content-type')?.includes('application/json')) throw new Error('local_unreachable')
  const result = await response.json()
  if (!response.ok) throw new Error(result.code ?? result.detail ?? 'local_unreachable')
  return result
}

async function poll<T extends { status: string }>(load: () => Promise<T>, stop: () => Promise<unknown>,
  signal: AbortSignal, update: (value: T) => void) {
  let cancelled = false
  while (true) {
    if (signal.aborted && !cancelled) {
      await stop()
      cancelled = true
    }
    const value = await load()
    update(value)
    if (value.status !== 'running') return value
    await new Promise<void>((resolve) => setTimeout(resolve, 125))
  }
}

export async function availableProviders(mode: Mode) {
  if (mode === 'demo') return ['mock'] as Provider[]
  const value = await request<{ providers: Provider[] }>('/capabilities')
  return value.providers
}

export async function execute(mode: Mode, draft: Draft, signal: AbortSignal, update: (run: Run) => void,
  interactive = false) {
  if (mode === 'demo') {
    const run = await runMock(draft, { signal, onUpdate: update, pace: interactive ? 95 : 0 })
    saveRun(run)
    return run
  }
  const { id } = await request<{ id: string }>('/runs', 'POST', draft)
  return poll(() => getRun('local', id), () => request('/runs/' + id, 'DELETE'), signal, update)
}

export async function evaluate(mode: Mode, provider: Provider, config: Config, signal: AbortSignal,
  update: (progress: Progress) => void) {
  if (mode === 'demo') {
    const report = await runMockBenchmark(config, signal, update, saveRun)
    append('reports', report, 12)
    return report
  }
  type Job = Progress & { id: string; status: string; report_id: string | null }
  const start = await request<Job>('/benchmark-jobs', 'POST', { provider, config, suite: 'basic' })
  update(start)
  const path = '/benchmark-jobs/' + start.id
  const job = await poll(() => request<Job>(path), () => request(path, 'DELETE'), signal, update)
  if (job.status === 'cancelled') throw new DOMException('Cancelled', 'AbortError')
  if (!job.report_id) throw new Error('benchmark_failed')
  return getReport('local', job.report_id)
}

export async function getRun(mode: Mode, id: string): Promise<Run> {
  if (mode === 'local') return request<Run>('/runs/' + id + '/trace')
  const run = recent<Run>('runs').find((item) => item.id === id)
  if (!run) throw new Error('run_unavailable')
  return run
}

export async function getReport(mode: Mode, id: string): Promise<Report> {
  if (mode === 'local') return request<Report>('/benchmarks/' + id)
  const result = recent<Report>('reports').find((item) => item.id === id)
  if (!result) throw new Error('report_unavailable')
  return result
}

export async function history(mode: Mode) {
  if (mode === 'local') {
    const [runs, reports] = await Promise.all([
      request<RunSummary[]>('/runs?limit=100'), request<ReportSummary[]>('/benchmarks?limit=50'),
    ])
    return { runs, reports }
  }
  return {
    runs: recent<Run>('runs').map(({ events: _events, ...summary }) => summary),
    reports: recent<Report>('reports').map(({ cases: _cases, ...summary }) => summary),
  }
}

export async function clearHistory(mode: Mode) {
  if (mode === 'local') { await request('/history', 'DELETE'); return }
  localStorage.removeItem('agentlab.v2.runs')
  localStorage.removeItem('agentlab.v2.reports')
}

export function download(name: string, content: string, mime: string) {
  const url = URL.createObjectURL(new Blob([content], { type: mime }))
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = name
  anchor.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function downloadJson(name: string, value: unknown) {
  download(name + '.json', JSON.stringify(value, null, 2) + '\n', 'application/json;charset=utf-8')
}
