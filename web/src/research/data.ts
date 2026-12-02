import type { TraceRun } from '../components/Trace'
import type { Strategy } from '../experiment/types'

export const models = ['4B', '8B'] as const
export const suites = ['basic', 'holdout'] as const
export const revisions = ['before', 'after'] as const
export const ablations = ['legacy-prompt', 'modern-no-repair', 'modern-repair', 'modern-thinking'] as const
export const factors = ['prompt', 'repair', 'thinking'] as const
export type Model = typeof models[number]
export type Suite = typeof suites[number]
export type Revision = typeof revisions[number]
export type Filter = { model: 'both' | Model; suite: Suite; revision: Revision; strategy: 'all' | Strategy }
export type Rate = { n: number; total: number; rate: number | null }
export type Effect = { effect: number | null; ci95: [number, number] | null; task_clusters: number; paired_runs: number }
type Scope = {
  section: 'formal' | 'ablation' | 'injection'; suite: Suite; arm: Revision | typeof ablations[number] | string
  strategy: Filter['strategy'] | 'tools-only'; cohort: 'answer' | 'guard' | 'unavailable'
}
type Usage = { total_tokens: number; input_tokens: number; output_tokens: number }
export type Summary = Scope & {
  model: Model; answer: Rate; path: Rate; guard: Rate; abstention: Rate; truncation: Rate; retries: number;
  runs: number; task_clusters: number; token_usage: Usage | null; usage_known: number; median_ms: number; p95_ms: number
}
type Comparison = Scope & { answer: Effect; path: Effect }
type Environment = {
  model: string; digest: string; quantization: string; ollama: string; context_length: number
  active_size: number; active_size_vram: number
}
export type Archive = {
  overview: { records: number; pairs: number; models: number; strategies: number; tasks: Record<Suite, number> }
  summary: Summary[]; comparisons: Comparison[]
  ablationEffects: { model: Model; factor: typeof factors[number]; answer: Effect }[]
  bootstrap: { draws: number; seed: number; minimum_clusters_for_interval: number }
  protocol: {
    hardware: string; environments: Environment[]; temperature: { min: number; max: number }
    datasets: Record<Suite, { version: string; sha256: string }>
    generation: { max_tokens: number; reasoning_effort: string; temperature: number; top_p: number }
    limits: { max_steps: number; max_tokens: number | null; max_tool_calls: number; timeout: number }
    seeds: number[]; order_seed: number; provider_timeout: number; revisions: Record<Revision, string>; thinking_on: string
  }
  cases: { caseId: string; seed: number; expected: string; path: string[]; run: TraceRun }[]
}

export const archiveUrl = (path: string) => import.meta.env.BASE_URL + 'research/' + path

export function selectModels(model: Filter['model']): readonly Model[] {
  return model === 'both' ? models : [model]
}

export function selectQuality(data: Archive, filter: Filter) {
  const matches = (r: Scope) => r.section === 'formal' && r.suite === filter.suite &&
    r.arm === filter.revision && r.cohort === 'answer'
  const pathScope = filter.strategy === 'all' ? 'tools-only' : filter.strategy === 'direct' ? null : filter.strategy
  return {
    rows: selectModels(filter.model).map((model) => ({
      model, answer: data.summary.find((r) => matches(r) && r.model === model && r.strategy === filter.strategy)?.answer,
      path: data.summary.find((r) => matches(r) && r.model === model && r.strategy === pathScope)?.path,
    })),
    answer: data.comparisons.find((r) => matches(r) && r.strategy === filter.strategy)?.answer,
    path: data.comparisons.find((r) => matches(r) && r.strategy === pathScope)?.path,
  }
}

export function resourceRows(data: Archive, filter: Filter) {
  return data.summary.filter((r) => r.section === 'formal' && r.suite === filter.suite && r.arm === filter.revision &&
    r.cohort === 'answer' && r.strategy !== 'all' && r.strategy !== 'tools-only' &&
    (filter.strategy === 'all' || filter.strategy === r.strategy) && selectModels(filter.model).includes(r.model))
}
