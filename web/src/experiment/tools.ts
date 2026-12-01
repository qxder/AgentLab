import { catalogData, documents } from './data'
import type { Action, Tool, ToolResult } from './types'

class ToolError extends Error {
  constructor(readonly code: string, message: string) { super(message) }
}

type NumberValue = { value: number; float: boolean }
const precedence: Record<string, number> = { '+': 1, '-': 1, '*': 2, '/': 2, '//': 2, '%': 2 }

function arithmetic(expression: string): NumberValue {
  const tokens = expression.match(/(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?|\/\/|[+*/%()-]|\S/gu) ?? []
  let position = 0
  let nodes = 1
  const check = (value: number, float: boolean): NumberValue => {
    if (!Number.isFinite(value) || Math.abs(value) > 1e18 || (!float && !Number.isSafeInteger(value)))
      throw new Error()
    return { value, float }
  }
  const atom = (): NumberValue => {
    const token = tokens[position++]
    if (token === '(') {
      const number = binary(1)
      if (tokens[position++] !== ')') throw new Error()
      return number
    }
    if (token === '+' || token === '-') {
      nodes += 2
      const number = atom()
      return check(token === '-' ? -number.value : number.value, number.float)
    }
    if (!/^(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(token ?? '')) throw new Error()
    const float = /[.eE]/.test(token)
    if (!float && /^0+\d*[1-9]\d*$/.test(token)) throw new Error()
    nodes++
    return check(Number(token), float)
  }
  const binary = (minimum: number): NumberValue => {
    let left = atom()
    while (precedence[tokens[position]] >= minimum) {
      const op = tokens[position++]
      const right = binary(precedence[op] + 1)
      const a = left.value, b = right.value
      if ((op === '/' || op === '//' || op === '%') && b === 0) throw new Error()
      let value: number
      switch (op) {
        case '+': value = a + b; break
        case '-': value = a - b; break
        case '*': value = a * b; break
        case '/': value = a / b; break
        case '//': value = Math.floor(a / b); break
        default: {
          const remainder = a % b
          value = remainder === 0 ? (b < 0 ? -0 : 0) :
            (remainder < 0) !== (b < 0) ? remainder + b : remainder
        }
      }
      nodes += 2
      left = check(value, left.float || right.float || op === '/')
    }
    return left
  }
  try {
    const result = binary(1)
    if (position !== tokens.length || nodes > 64) throw new Error()
    return result
  } catch {
    throw new ToolError('invalid_expression', 'Use bounded arithmetic with nonzero divisors')
  }
}

function filename(name: string, extension: 'txt' | 'json') {
  if (!(new RegExp('^[a-zA-Z0-9_-]+\\.' + extension + '$')).test(name))
    throw new ToolError('invalid_path', 'Use a fixture filename inside the experiment directory')
}

function lines(text: string) {
  if (!text) return []
  const entries = text.split(/\r\n|[\n\r\v\f\u001c-\u001e\u0085\u2028\u2029]/u)
  if (entries.at(-1) === '') entries.pop()
  return entries
}

function casefold(text: string) {
  return text.toLowerCase().replaceAll('ß', 'ss').replaceAll('ς', 'σ')
}

function search(text: string, query: string) {
  const matches = lines(text).flatMap((line, index) =>
    casefold(line).includes(casefold(query)) ? [{ line: index + 1, text: line }] : [])
  return { matches: matches.slice(0, 20), match_count: matches.length }
}

function jsonValue(file: string, path: string) {
  if (file !== 'catalog.json') throw new ToolError('invalid_path', 'Use the catalog.json experiment fixture')
  let result = catalogData
  for (const key of path.split('.')) {
    if (Array.isArray(result) && /^\d+$/.test(key) && Number(key) < result.length) {
      result = result[Number(key)]
    } else if (!Array.isArray(result) && result && typeof result === 'object' && Object.hasOwn(result, key)) {
      result = (result as Record<string, unknown>)[key]
    } else {
      throw new ToolError('missing_key', 'JSON path does not exist')
    }
  }
  return result
}

const parameters: Record<Tool, Record<string, [number, number]>> = {
  calculator: { expression: [1, 200] },
  text_search: { text: [0, 16000], query: [1, 200] },
  document_lookup: { file: [1, 120], query: [1, 200] },
  json_query: { file: [1, 120], path: [1, 200] },
  text_statistics: { text: [0, 16000] },
}
const length = (text: string) => Array.from(text).length

export function executeTool(call: Extract<Action, { kind: 'tool' }>, enabled: Tool[] | null):
  { result: ToolResult; display?: string } {
  const { name, arguments: args } = call
  if (enabled && !enabled.includes(name)) {
    return { result: { ok: false, code: 'unknown_tool', message: 'Tool is not registered' } }
  }
  const schema = parameters[name]
  const invalid = Object.entries(schema).flatMap(([key, [min, max]]) => {
    if (name === 'document_lookup' && key === 'query' && args[key] === undefined) return []
    return typeof args[key] !== 'string' || length(args[key]) < min || length(args[key]) > max ? [key] : []
  })
  invalid.push(...Object.keys(args).filter((key) => !Object.hasOwn(schema, key)))
  if (invalid.length)
    return { result: { ok: false, code: 'invalid_arguments', message: 'Check tool parameters', fields: invalid } }

  const ok = (data: Record<string, unknown>, display?: string) => ({ result: { ok: true as const, data }, display })
  try {
    switch (name) {
      case 'calculator': {
        const { value, float } = arithmetic(args.expression)
        const text = Object.is(value, -0) && float ? '-0.0' :
          float && Number.isInteger(value) && Math.abs(value) < 1e16 ? value + '.0' : String(value)
        return ok({ value }, text)
      }
      case 'text_search': return ok(search(args.text, args.query))
      case 'document_lookup': {
        filename(args.file, 'txt')
        const text = documents.get(args.file)
        if (text === undefined) throw new ToolError('fixture_missing', 'Fixture file was not found')
        return ok(args.query === undefined ? { file: args.file, text } :
          { file: args.file, ...search(text, args.query) })
      }
      case 'json_query': return ok({ value: jsonValue(args.file, args.path) })
      case 'text_statistics': return ok({
        words: args.text.split(/[\s\u001c-\u001f\u0085]+/u).filter(Boolean).length,
        characters: length(args.text), lines: lines(args.text).length,
      })
    }
  } catch (error) {
    if (error instanceof ToolError) return { result: { ok: false, code: error.code, message: error.message } }
    return { result: { ok: false, code: 'tool_error', message: 'Tool execution failed' } }
  }
}
