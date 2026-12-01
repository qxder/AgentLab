import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { expect, test } from 'vitest'
import { score } from '../src/experiment/benchmark'
import { suite, suiteDigest } from '../src/experiment/data'
import { runMock } from '../src/experiment/mock'
import { defaults, strategies } from '../src/experiment/types'

test('matches Python scores, tool observations, and action sequences across all 102 runs', async () => {
  const cwd = fileURLToPath(new URL('../../', import.meta.url))
  const result = JSON.parse(execFileSync('uv', [
    'run', '--locked', '--no-sync', 'python', 'benchmarks/web_parity.py',
  ], { cwd, encoding: 'utf8', maxBuffer: 4_000_000 }))
  expect(await suiteDigest()).toBe(result.sha256)
  for (const strategy of strategies) {
    for (const [index, item] of suite.cases.entries()) {
      const run = await runMock({ task: item.task, provider: 'mock', config: { ...defaults, strategy, ...item.limits } })
      const { run_id: _id, latency_ms: _ms, ...caseResult } = score(item, run)
      const events = run.events.map(({ duration_ms: _duration, ...event }) => event)
      expect({ ...caseResult, events }, strategy + ' ' + item.id).toEqual(result.results[strategy][index])
    }
  }
}, 20_000)
