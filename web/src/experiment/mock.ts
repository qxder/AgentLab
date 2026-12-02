import { executeTool } from './tools'
import type { Action, Config, Draft, Event, Phase, Run, Tool, ToolResult } from './types'

type Call = Extract<Action, { kind: 'tool' }>
type Observation = { result: ToolResult; step: number; display?: string }
type Session = { phase: Phase; step: number; plan: string[]; observations: Observation[] }
type Options = { signal?: AbortSignal; onUpdate?: (run: Run) => void; pace?: number }
const model = 'mock-rules-v1'

const call = (name: Tool, args: Call['arguments']): Call => ({ kind: 'tool', name, arguments: args })
const finish = (answer: string): Action => ({ kind: 'final', answer })
const fail = (reason: string): Action => ({ kind: 'fail', reason })

function full(pattern: RegExp, task: string) {
  const match = pattern.exec(task)
  return match?.[0] === task ? match : null
}

function recipe(task: string): Call[] {
  let match
  if ((match = full(/^(?:Calculate|Repeat calculation) ([^\r\n\u2028\u2029]+)$/, task)))
    return [call('calculator', { expression: match[1] })]
  if ((match = full(/^Search for '([^']*)' in '([^']*)'$/, task)))
    return [call('text_search', { query: match[1], text: match[2] })]
  if ((match = full(/^Find '([^']*)' in document (\S+)$/, task)))
    return [call('document_lookup', { query: match[1], file: match[2] })]
  if ((match = full(/^Query (\S+) at (\S+)(?: and multiply by (.+))?$/, task))) {
    const steps = [call('json_query', { file: match[1], path: match[2] })]
    if (match[3] !== undefined) steps.push(call('calculator', { expression: match[3] }))
    return steps
  }
  if ((match = full(/^Count words in document (\S+)$/, task)))
    return [call('document_lookup', { file: match[1] }), call('text_statistics', {})]
  if ((match = full(/^Count words in '([^']*)'$/, task)))
    return [call('text_statistics', { text: match[1] })]
  return []
}

function answer(observation: Observation) {
  if (!observation.result.ok) return ''
  if (observation.display !== undefined) return observation.display
  const { data } = observation.result
  if (Array.isArray(data.matches))
    return data.matches.map((item) => item.text).join('\n') || 'No matches.'
  const value = Object.hasOwn(data, 'value') ? data.value : data.words ?? data
  return typeof value === 'string' ? value : JSON.stringify(value).replace(/,(?=")/g, ', ').replace(/":(?=.)/g, '": ')
}

function respond(task: string, session: Session): Action {
  const { phase, step, observations } = session
  if (phase === 'direct') {
    const match = full(/^Calculate ([0-9]{1,9}) ([+*-]) ([0-9]{1,9})$/, task)
    if (!match) return fail('Mock direct rules could not answer this task.')
    const a = BigInt(match[1]), b = BigInt(match[3])
    return finish(String(match[2] === '+' ? a + b : match[2] === '-' ? a - b : a * b))
  }
  const calls = recipe(task)
  if (phase === 'plan') {
    const steps = calls.map((item) => `Use ${item.name} to gather the next result.`)
    return { kind: 'plan', steps: steps.length ? steps : ['Interpret the input.'] }
  }
  if (!calls.length) return fail('Mock rules could not interpret this task.')
  if (task.startsWith('Repeat calculation ')) return calls[0]
  const last = observations.at(-1)
  if (last && !last.result.ok) return fail('Mock tool operation failed.')
  if (last && phase === 'synthesize') return finish(answer(last))
  if (last && phase === 'execute' && last.step === step) return { kind: 'step_done', summary: answer(last) }
  if (last && observations.length === calls.length) return finish(answer(last))
  const selected = calls[observations.length]
  if (last?.result.ok) {
    if (selected.name === 'calculator')
      selected.arguments.expression = `(${String(last.result.data.value)}) * (${selected.arguments.expression})`
    if (selected.name === 'text_statistics') selected.arguments.text = String(last.result.data.text)
  }
  return selected
}

const allowed: Record<Phase, Action['kind'][]> = {
  direct: ['final', 'fail'], tool_calling: ['tool', 'final', 'fail'], plan: ['plan', 'fail'],
  execute: ['tool', 'step_done', 'fail'], synthesize: ['final', 'fail'],
}

function accept(session: Session, action: Action) {
  if (!allowed[session.phase].includes(action.kind))
    throw new RunError('invalid_action', `Action is unavailable in phase ${session.phase}`)
  if (action.kind === 'plan') {
    session.plan = action.steps
    session.phase = 'execute'
  } else if (action.kind === 'step_done' && ++session.step === session.plan.length) {
    session.phase = 'synthesize'
  }
}

export class RunError extends Error {
  constructor(readonly code: string, message: string) { super(message) }
}

const secretName = /(?:^|[_-])(?:api[_ -]?key|authorization|password|client[_ -]?secret|access[_ -]?token|refresh[_ -]?token|secret)$/i
export function redact(text: string) {
  return text.replace(
    /(\b(?:[\w-]+[_-])?(?:api[_ -]?key|authorization|password|client[_ -]?secret|access[_ -]?token|refresh[_ -]?token|secret)["']?\s*[:=]\s*)(?:"[^"]*"|'[^']*'|(?:bearer\s+)?[^\s&,;}]+)/gi,
    '$1[REDACTED]',
  ).replace(/\bbearer\s+[\w./+=~-]+|\bsk-[\w-]{8,}\b/gi, '[REDACTED]')
}
function publicData<T>(value: T): T {
  return JSON.parse(JSON.stringify(value, (key, item) =>
    secretName.test(key) ? '[REDACTED]' : typeof item === 'string' ? redact(item) : item))
}

function pause(milliseconds: number, signal?: AbortSignal) {
  return new Promise<void>((resolve) => {
    if (signal?.aborted) { resolve(); return }
    const ready = () => {
      clearTimeout(timer)
      signal?.removeEventListener('abort', ready)
      resolve()
    }
    const timer = setTimeout(ready, milliseconds)
    signal?.addEventListener('abort', ready, { once: true })
  })
}

function validate(task: string, settings: Config) {
  if (!task.trim() || Array.from(task).length > 16_000 || /[\uD800-\uDFFF]/u.test(task))
    throw new RunError('invalid_task', 'Task must contain 1 to 16000 valid characters.')
  if (!Number.isInteger(settings.max_steps) || settings.max_steps < 1 || settings.max_steps > 100 ||
      !Number.isInteger(settings.max_tool_calls) || settings.max_tool_calls < 0 || settings.max_tool_calls > 100 ||
      !Number.isFinite(settings.timeout) || settings.timeout <= 0 || settings.timeout > 600 ||
      (settings.max_tokens !== null && (!Number.isInteger(settings.max_tokens) ||
        settings.max_tokens < 1 || settings.max_tokens > 10_000_000)))
    throw new RunError('invalid_settings', 'Check the experiment limits.')
}

export async function runMock(draft: Draft, options: Options = {}): Promise<Run> {
  const { task, config } = draft
  validate(task, config)
  const run: Run = {
    id: crypto.randomUUID(), task: redact(task), started_at: new Date().toISOString(),
    config: { ...config, model_settings: { provider: 'mock', model, seed: null, deterministic: true } },
    events: [], status: 'running', elapsed_ms: null, output: null, error: null, steps: 0,
    tool_calls: 0, token_usage: 'unavailable', cost_usd: 'unavailable',
  }
  const session: Session = {
    phase: { direct: 'direct', 'tool-calling': 'tool_calling', 'plan-execute': 'plan' }[config.strategy] as Phase,
    plan: [], step: 0, observations: [],
  }
  const repeats = new Map<string, number>()
  const started = performance.now()
  const deadline = started + config.timeout * 1000
  const publish = () => options.onUpdate?.({ ...run, events: [...run.events] })
  const checkpoint = async () => {
    await pause(Math.max(0, Math.min(options.pace ?? 0, deadline - performance.now())), options.signal)
    if (options.signal?.aborted) throw new RunError('cancelled', 'Execution was cancelled')
    if (performance.now() >= deadline) throw new RunError('timeout', 'Run or model deadline exceeded')
  }
  const event = (type: Event['type'], from: number, fields: Partial<Event>) => {
    run.events.push(publicData({
      sequence: run.events.length + 1, type, phase: session.phase, model_step: run.steps,
      plan_step: session.phase === 'execute' ? session.step : null, duration_ms: performance.now() - from,
      ...fields,
    }))
    publish()
  }

  publish()
  try {
    while (run.steps < config.max_steps) {
      await checkpoint()
      run.steps++
      const start = performance.now()
      const { phase, step } = session
      const action = respond(task, session)
      let modelError: string | undefined
      try {
        if (config.max_tokens !== null)
          throw new RunError('token_usage_unavailable', 'Cannot enforce the configured token budget')
        accept(session, action)
      } catch (error) {
        if (error instanceof RunError) modelError = error.code
        throw error
      } finally {
        event('model', start, {
          phase, plan_step: phase === 'execute' ? step : null, output: action, model, fingerprint: null,
          usage: 'unavailable', ...(modelError ? { error: modelError } : { next_phase: session.phase }),
        })
      }
      if (action.kind === 'final') {
        run.output = redact(action.answer)
        run.status = 'succeeded'
        break
      }
      if (action.kind === 'fail') {
        const last = session.observations.at(-1)
        if (last && !last.result.ok) throw new RunError(last.result.code, last.result.message)
        throw new RunError('model_reported_failure', action.reason)
      }
      if (action.kind !== 'tool') continue
      const toolStart = performance.now()
      const fields: Partial<Event> = { name: action.name, arguments: action.arguments }
      try {
        if (run.tool_calls >= config.max_tool_calls)
          throw new RunError('tool_budget_exceeded', 'Tool call budget exhausted')
        const signature = JSON.stringify([action.name, Object.entries(action.arguments).sort()])
        const count = (repeats.get(signature) ?? 0) + 1
        repeats.set(signature, count)
        if (count > 2)
          throw new RunError('repeated_tool_call', 'The same tool arguments were attempted more than twice')
        run.tool_calls++
        const observation = executeTool(action, config.enabled_tools)
        fields.result = observation.result
        session.observations.push({ ...observation, step: session.step })
      } catch (error) {
        if (error instanceof RunError) fields.error = error.code
        throw error
      } finally {
        event('tool', toolStart, fields)
      }
    }
    if (run.status === 'running') throw new RunError('step_limit_exceeded', 'Maximum model steps reached')
  } catch (error) {
    const code = error instanceof RunError ? error.code : 'internal_error'
    run.status = code === 'cancelled' ? 'cancelled' : code === 'timeout' ? 'timed_out' : 'failed'
    run.error = { code, message: error instanceof RunError ? redact(error.message) : 'Unexpected runtime failure' }
  }
  run.elapsed_ms = performance.now() - started
  publish()
  return run
}
