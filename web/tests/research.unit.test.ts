import { readFileSync } from 'node:fs'
import { gunzipSync } from 'node:zlib'
import { expect, test } from 'vitest'
import { buildResearchArchive } from '../scripts/research-archive.mjs'
import { strategies } from '../src/experiment/types'
import { ablations, models, resourceRows, revisions, selectQuality, suites, type Archive, type Filter } from '../src/research/data'

const assets = buildResearchArchive()
const archive: Archive = JSON.parse(assets.get('data.json')!.toString())
const cross = 'reports/qwen3-cross-model/'
const formal = 'reports/qwen3-formal/'
const report = JSON.parse(assets.get(cross + 'report.json')!.toString())
type Raw = { row: { section: string; suite: string; arm: string; strategy: string; answer_correct: boolean | null
  path_compliant: boolean | null; token_usage: { total_tokens: number; output_tokens: number }; latency_ms: number
  retries: number; model_calls: number; wire_truncations?: number };
  run: { id: string; events: { finish_reason?: string }[]; output: string | null } }
const raw = {
  '4B': parse(formal + 'raw-runs.jsonl.gz'),
  '8B': parse(cross + '8b-raw-runs.jsonl.gz'),
}
function parse(path: string): Raw[] {
  return gunzipSync(assets.get(path)!).toString().trimEnd().split('\n').map((line) => JSON.parse(line))
}
const rate = (scores: (boolean | null)[]) => {
  const applicable = scores.filter((v) => v !== null)
  const n = applicable.filter(Boolean).length
  return { n, total: applicable.length, rate: applicable.length ? n / applicable.length : null }
}
const median = (times: number[]) => {
  const sorted = [...times].sort((a, b) => a - b)
  const middle = Math.floor(sorted.length / 2)
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2
}

test('overview counts and source-backed report values survive archive generation', () => {
  expect(archive.overview).toEqual({ records: 1264, pairs: 632, models: 2, strategies: 3, tasks: { basic: 34, holdout: 14 } })
  expect(archive.summary).toEqual(report.summary)
  expect(archive.comparisons).toEqual(report.comparisons)
  expect(archive.ablationEffects).toEqual(report.ablation_effects)
  expect(archive.protocol.environments[0]).toEqual(JSON.parse(assets.get(formal + 'report.json')!.toString()).manifest.protocol.environment)
})

test('every model, suite, revision and strategy preserves the correct answer and path denominators', () => {
  for (const model of ['both', ...models] as const) for (const suite of suites) {
    for (const revision of revisions) for (const strategy of ['all', ...strategies] as const) {
      const filter: Filter = { model, suite, revision, strategy }
      const actual = selectQuality(archive, filter)
      expect(actual.rows.map((r) => r.model)).toEqual(model === 'both' ? models : [model])
      for (const row of actual.rows) {
        const scope = raw[row.model].map((r) => r.row).filter((r) =>
          r.section === 'formal' && r.suite === suite && r.arm === revision && r.answer_correct !== null &&
          (strategy === 'all' || r.strategy === strategy))
        expect(row.answer).toEqual(rate(scope.map((r) => r.answer_correct)))
        if (strategy === 'direct') expect(row.path).toBeUndefined()
        else expect(row.path).toEqual(rate(scope.filter((r) => r.strategy !== 'direct').map((r) => r.path_compliant)))
      }
      const source = report.comparisons.find((r: Archive['comparisons'][number]) =>
        r.section === 'formal' && r.cohort === 'answer' && r.suite === suite && r.arm === revision && r.strategy === strategy)
      expect(actual.answer).toEqual(source.answer)
      const pathScope = strategy === 'all' ? 'tools-only' : strategy
      const pathSource = report.comparisons.find((r: Archive['comparisons'][number]) =>
        r.section === 'formal' && r.cohort === 'answer' && r.suite === suite && r.arm === revision && r.strategy === pathScope)
      expect(actual.path).toEqual(strategy === 'direct' ? undefined : pathSource.path)
    }
  }
})

test('ablation and resource calculations match the per-run records', () => {
  for (const model of models) for (const arm of ablations) {
    const row = archive.summary.find((r) => r.section === 'ablation' && r.arm === arm && r.model === model)!
    const records = raw[model].filter((r) => r.row.section === 'ablation' && r.row.arm === arm)
    expect(row.answer).toEqual(rate(records.map((r) => r.row.answer_correct)))
    expect(row.token_usage?.output_tokens).toBe(records.reduce((sum, r) => sum + r.row.token_usage.output_tokens, 0))
    expect(row.median_ms).toBe(median(records.map((r) => r.row.latency_ms)))
    expect(row.retries).toBe(records.reduce((sum, r) => sum + r.row.retries, 0))
    const truncations = records.reduce((sum, r) => sum +
      (r.row.wire_truncations ?? r.run.events.filter((e) => e.finish_reason === 'length').length), 0)
    expect(row.truncation.n).toBe(truncations)
  }
  for (const suite of suites) for (const revision of revisions) {
    const visible = resourceRows(archive, { model: 'both', suite, revision, strategy: 'all' })
    expect(visible).toHaveLength(6)
    for (const row of visible) {
      const group = raw[row.model].map((r) => r.row).filter((r) =>
        r.section === 'formal' && r.suite === suite && r.arm === revision && r.strategy === row.strategy &&
        r.answer_correct !== null)
      expect(row.usage_known).toBe(group.length)
      expect(row.token_usage?.total_tokens).toBe(group.reduce((sum, r) => sum + r.token_usage.total_tokens, 0))
      expect(row.answer).toEqual(rate(group.map((r) => r.answer_correct)))
      const sorted = group.map((r) => r.latency_ms).sort((a, b) => a - b)
      expect(row.median_ms).toBe(median(sorted))
      expect(row.p95_ms).toBe(sorted[Math.ceil(sorted.length * .95) - 1])
    }
  }
})

test('failure traces retain the observed result and correction without hidden fields', () => {
  expect(archive.cases.map((item) => item.seed)).toEqual(archive.protocol.seeds)
  for (const { run, expected } of archive.cases) {
    expect(raw['8B'].find((r) => r.run.id === run.id)?.run.output).toBeNull()
    const tool = run.events.find((e) => e.name === 'calculator')
    expect(tool?.result).toEqual({ data: { value: Number(expected) }, ok: true })
    expect(run.events.slice(-2).map((e) => e.error)).toEqual(['invalid_model_output', 'invalid_model_output'])
    expect(run.events.at(-1)?.retry_of).toBeDefined()
  }
  expect(JSON.stringify(archive.cases)).not.toMatch(/"(?:reasoning_content|thinking|password|api_key|endpoint_origin)"/i)
})

test('downloadable artifacts retain exact bytes and report-relative links stay inside the allowlist', () => {
  for (const [name, data] of assets) {
    if (name === 'data.json') continue
    const url = new URL('../../' + name, import.meta.url)
    expect(data.equals(readFileSync(url)), `Archived bytes differ: ${name}`).toBe(true)
    if (!name.startsWith('docs/')) continue
    for (const match of data.toString().matchAll(/\]\(([^)]+)\)/g)) {
      if (match[1].startsWith('https://')) continue
      const path = new URL(match[1], 'https://example.invalid/' + name).pathname.slice(1)
      expect(assets.has(path), path).toBe(true)
    }
  }
  expect([...assets.keys()].join('\n')).not.toMatch(/\.env|sqlite|\.gguf|\.safetensors|^\.agentlab/m)
})
