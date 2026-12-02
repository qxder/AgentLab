export const strategies = ['direct', 'tool-calling', 'plan-execute'] as const
export const toolNames = ['calculator', 'text_search', 'document_lookup', 'json_query', 'text_statistics'] as const
export const providers = ['mock', 'openai-compatible', 'local'] as const
export type Strategy = typeof strategies[number]
export type Tool = typeof toolNames[number]
export type Provider = typeof providers[number]
export type Status = 'running' | 'succeeded' | 'failed' | 'timed_out' | 'cancelled'
export type Usage = 'unavailable' | { input_tokens: number; output_tokens: number; total_tokens: number }
export type Config = {
  strategy: Strategy; max_steps: number; max_tool_calls: number; timeout: number
  enabled_tools: Tool[] | null; max_tokens: number | null
}
export type Settings = Config & { model_settings: {
  provider: Provider; model: string; seed: number | null; [key: string]: unknown
} }
export type Draft = { task: string; provider: Provider; config: Config }
export type Action =
  | { kind: 'tool'; name: Tool; arguments: Record<string, string> }
  | { kind: 'final'; answer: string }
  | { kind: 'plan'; steps: string[] }
  | { kind: 'step_done'; summary: string }
  | { kind: 'fail'; reason: string }
export type Phase = 'direct' | 'tool_calling' | 'plan' | 'execute' | 'synthesize'
export type ToolResult = { ok: true; data: Record<string, unknown> }
  | { ok: false; code: string; message: string; fields?: string[] }
export type Event = {
  sequence: number; type: 'model' | 'tool'; phase: Phase; model_step: number
  plan_step: number | null; duration_ms: number; output?: Action; name?: Tool
  arguments?: Record<string, unknown>; result?: ToolResult; error?: string
  model?: string | null; fingerprint?: string | null; next_phase?: Phase; usage?: Usage
  retry_of?: number; finish_reason?: string
}
export type Run = {
  id: string; task: string; config: Settings; started_at: string; status: Status
  events: Event[]; elapsed_ms: number | null; output: string | null
  error: { code: string; message: string } | null; steps: number; tool_calls: number
  token_usage: Usage; cost_usd: number | 'unavailable'
}
export type RunSummary = Omit<Run, 'events'>
export type Case = {
  id: string; category: string; task: string; answer?: string; error?: string
  limits?: Partial<Config>; tools?: Tool[]
}
export type CaseResult = {
  id: string; category: string; run_id: string; passed: boolean; exact_match: boolean | null
  failure: string | null; observed_error: string | null; status: Status; output: string | null
  model_steps: number; tool_calls: number; tool_sequence: Tool[]; latency_ms: number
  token_usage: Usage; cost_usd: Run['cost_usd']; limits: Partial<Config>
}
export type Metrics = {
  tasks: number; passed: number; task_success_rate: number; exact_match: number | null
  exact_match_tasks: number; tool_call_count: number; average_latency_ms: number
  token_usage: Usage; token_usage_available_runs: number; cost_usd: Run['cost_usd']
  failure_distribution: Record<string, number>; runtime_error_distribution: Record<string, number>
  budget_exceeded_rate: number
}
export type Report = {
  id: string; created_at: string; suite: { id: string; version: string; sha256: string }
  experiment_type: 'simulation' | 'model_evaluation'; config: Settings; cases: CaseResult[]
  metrics: Metrics; answer_metrics: Metrics; guard_metrics: Metrics
  observed_models: { model: string; fingerprint: string | null }[]
}
export type ReportSummary = Omit<Report, 'cases'>
export type Progress = { completed: number; total: number | null }
export const defaults: Config = {
  strategy: 'tool-calling', max_steps: 12, max_tool_calls: 8, timeout: 30,
  max_tokens: null, enabled_tools: null,
}

export function restoreDraft(run: Run) {
  const { model_settings, ...config } = run.config
  return { task: run.task, provider: model_settings.provider, config } satisfies Draft
}
