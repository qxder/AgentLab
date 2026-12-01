import { describe, expect, test } from 'vitest'
import { csv, runMockBenchmark } from '../src/experiment/benchmark'
import { runMock } from '../src/experiment/mock'
import { defaults, type Config, type Progress } from '../src/experiment/types'

const run = (task: string, config: Partial<Config> = {}) =>
  runMock({ task, provider: 'mock', config: { ...defaults, ...config } })

describe('browser Mock runtime', () => {
  test.each([
    ['direct', 1, 0], ['tool-calling', 2, 1], ['plan-execute', 4, 1],
  ] as const)('%s returns the actual result, with %i model steps and %i tool calls', async (strategy, steps, toolCalls) => {
    const result = await run('Calculate 24 * 17', { strategy })
    expect(result).toMatchObject({ output: '408', status: 'succeeded', steps, tool_calls: toolCalls })
  })

  test.each([
    ['Calculate 1 / 0', {}, 'invalid_expression'],
    ['Calculate Math.max(2, 3)', {}, 'invalid_expression'],
    ['Find \'secret\' in document ../private.txt', {}, 'invalid_path'],
    ['Query basic.json at cases.0.answer', {}, 'invalid_path'],
    ['Find \'\' in document relay.txt', {}, 'invalid_arguments'],
    ['Calculate 1 + 2', { max_steps: 1 }, 'step_limit_exceeded'],
    ['Calculate 1 + 2', { max_tool_calls: 0 }, 'tool_budget_exceeded'],
    ['Calculate 1 + 2', { enabled_tools: [] }, 'unknown_tool'],
    ['Repeat calculation 1 + 2', {}, 'repeated_tool_call'],
    ['Who is the captain?', {}, 'model_reported_failure'],
  ] satisfies [string, Partial<Config>, string][])('checks guard for %s', async (task, config, error) => {
    expect(await run(task, config)).toMatchObject({ status: 'failed', error: { code: error } })
  })

  test('blocks invalid input, times out and cancels cooperatively', async () => {
    await expect(run(' ')).rejects.toMatchObject({ code: 'invalid_task' })
    await expect(run('Calculate 1 + 2', { max_steps: 0 })).rejects.toMatchObject({ code: 'invalid_settings' })
    const draft = { task: 'Calculate 24 * 17', provider: 'mock' as const, config: { ...defaults, timeout: 0.01 } }
    expect(await runMock(draft, { pace: 95 })).toMatchObject({ status: 'timed_out' })
    const abort = new AbortController()
    const result = runMock(draft, { signal: abort.signal, pace: 95 })
    abort.abort()
    expect(await result).toMatchObject({ status: 'cancelled', tool_calls: 0 })
  })

  test('records secrets as redacted in structured browser traces', async () => {
    const result = await run("Search for 'token' in 'access_token=not-a-real-secret'")
    expect(result.output).toBe('access_token=[REDACTED]')
    expect(JSON.stringify(result)).not.toContain('not-a-real-secret')
  })

  test('grades all cases, reports progress and exports spreadsheet-safe CSV', async () => {
    const progress: Progress[] = []
    const report = await runMockBenchmark(defaults, new AbortController().signal, (update) => progress.push(update), () => {})
    expect(progress[0]).toEqual({ completed: 0, total: 34 })
    expect(progress.at(-1)).toEqual({ completed: 34, total: 34 })
    expect(report.metrics).toMatchObject({ passed: 34, tasks: 34, exact_match: 1, tool_call_count: 37 })
    expect(report.guard_metrics.passed).toBe(8)
    expect(report.answer_metrics.passed).toBe(26)
    report.cases[0].output = '=SUM(1,2)'
    expect(csv(report)).toContain('"\'=SUM(1,2)"')
    expect(csv(report)).toContain('"tool_budget_exceeded"')
  })
})
