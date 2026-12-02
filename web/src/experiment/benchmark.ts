import { suite, suiteDigest } from './data'
import { runMock } from './mock'
import type { Case, CaseResult, Config, Metrics, Progress, Report, Run } from './types'

const budgets = new Set(['step_limit_exceeded', 'tool_budget_exceeded', 'token_budget_exceeded'])

export function score(test: Case, run: Run): CaseResult {
  const error = run.error?.code ?? null
  const tools = run.events.flatMap((event) => event.type === 'tool' && event.result && event.name ? [event.name] : [])
  const normalize = (value: string) => value.replaceAll('\r\n', '\n').trim()
  const exact = test.answer === undefined ? null :
    run.status === 'succeeded' && run.output !== null && normalize(run.output) === normalize(test.answer)
  const passed = exact === null ? run.status === 'failed' && error === test.error :
    exact && (!test.tools?.length || JSON.stringify(test.tools) === JSON.stringify(tools))
  return {
    id: test.id, category: test.category, run_id: run.id, passed, exact_match: exact,
    failure: passed ? null : error ?? (test.error ? 'expected_failure_not_observed' :
      exact ? 'tool_sequence_mismatch' : 'answer_mismatch'),
    observed_error: error, status: run.status, output: run.output, model_steps: run.steps,
    tool_calls: run.tool_calls, tool_sequence: tools, latency_ms: run.elapsed_ms ?? 0,
    cost_usd: run.cost_usd, token_usage: run.token_usage, limits: test.limits ?? {},
  }
}

export function summarize(cases: CaseResult[]): Metrics {
  const exact = cases.filter((item) => item.exact_match !== null)
  const passed = cases.filter((item) => item.passed).length
  const count = (key: 'failure' | 'observed_error') => {
    const values = new Map<string, number>()
    for (const row of cases) {
      const reason = row[key]
      if (reason) values.set(reason, (values.get(reason) ?? 0) + 1)
    }
    return Object.fromEntries(values)
  }
  return {
    tasks: cases.length, passed, task_success_rate: passed / cases.length,
    exact_match: exact.length ? exact.filter((item) => item.exact_match).length / exact.length : null,
    exact_match_tasks: exact.length,
    tool_call_count: cases.reduce((sum, row) => sum + row.tool_calls, 0),
    average_latency_ms: cases.reduce((sum, row) => sum + row.latency_ms, 0) / cases.length,
    token_usage: 'unavailable', token_usage_available_runs: 0, cost_usd: 'unavailable',
    failure_distribution: count('failure'), runtime_error_distribution: count('observed_error'),
    budget_exceeded_rate: cases.filter((item) => budgets.has(item.observed_error ?? '')).length / cases.length,
  }
}

export async function runMockBenchmark(config: Config, signal: AbortSignal, onProgress: (p: Progress) => void,
  saveRun: (run: Run) => void): Promise<Report> {
  const created_at = new Date().toISOString()
  const cases: CaseResult[] = []
  onProgress({ completed: 0, total: suite.cases.length })
  for (const test of suite.cases) {
    signal.throwIfAborted()
    const run = await runMock({ task: test.task, provider: 'mock', config: { ...config, ...test.limits } }, { signal })
    saveRun(run)
    signal.throwIfAborted()
    cases.push(score(test, run))
    onProgress({ completed: cases.length, total: suite.cases.length })
  }
  return {
    id: crypto.randomUUID(), created_at, suite: { id: suite.id, version: suite.version, sha256: await suiteDigest() },
    experiment_type: 'simulation',
    config: { ...config, model_settings: { provider: 'mock', model: 'mock-rules-v1', seed: null, deterministic: true } },
    cases, metrics: summarize(cases), answer_metrics: summarize(cases.filter((item) => item.exact_match !== null)),
    guard_metrics: summarize(cases.filter((item) => item.exact_match === null)),
    observed_models: [{ model: 'mock-rules-v1', fingerprint: null }],
  }
}

export function csv(report: Report) {
  const fields = ['id', 'category', 'run_id', 'passed', 'exact_match', 'status', 'output',
    'observed_error', 'failure', 'model_steps', 'tool_calls', 'tool_sequence', 'latency_ms',
    'token_usage', 'cost_usd', 'limits'] as const
  const cell = (value: unknown) => {
    let text = value == null ? '' : typeof value === 'object' ? JSON.stringify(value) : String(value)
    // Spreadsheet apps can interpret user/model text as a formula.
    if (typeof value === 'string' && /^[\s]*[=+@-]/.test(text)) text = "'" + text
    return '"' + text.replaceAll('"', '""') + '"'
  }
  return [fields.join(','), ...report.cases.map((row) => fields.map((key) => cell(row[key])).join(','))].join('\r\n') + '\r\n'
}
