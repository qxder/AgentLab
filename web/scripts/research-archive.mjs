import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'

const cross = 'reports/qwen3-cross-model/'
const formal = 'reports/qwen3-formal/'
const protocol = 'benchmarks/qwen3_study/'
const reportPaths = [
  ...['report.json', 'summary.csv', 'paired-runs.csv', 'effects.csv', '8b-raw-runs.jsonl.gz', '8b-smoke.jsonl',
    'basic-accuracy.png', 'holdout-accuracy.png', 'tool-paths.png', 'optimization.png', 'ablations.png',
    'tokens-accuracy.png', 'latency-accuracy.png', 'failures-basic.png', 'failures-holdout.png'].map((name) => cross + name),
  ...['report.json', 'summary.csv', 'results.csv', 'raw-runs.jsonl.gz', 'quality.png', 'ablation.png'].map((name) => formal + name),
  ...['qwen3-cross-model.md', 'qwen3-cross-model.zh-CN.md', 'qwen3-formal-study.md', 'qwen3-formal-study.zh-CN.md']
    .map((name) => 'docs/' + name),
  protocol + 'PROTOCOL.md', protocol + 'holdout.json',
]

const hiddenKeys = /^(?:(?:.*[_-])?api[_-]?key|password|access[_-]?token|reasoning|reasoning_content|thinking)$/i
const privateValue = /(?:\b[A-Z]:[\\/]|\/(?:Users|home|mnt|private)\/|\b(?:sk-(?:proj-)?|ghp_|github_pat_)[A-Za-z0-9_-]{12,}|\bBearer\s+[A-Za-z0-9._-]{12,}|[\w.%+-]+@[\w.-]+\.[a-z]{2,}\b)/i

function verifyPublic(value) {
  if (typeof value === 'string' && privateValue.test(value)) throw new Error('Private value in research archive')
  if (value && typeof value === 'object') {
    for (const [key, item] of Object.entries(value)) {
      if (hiddenKeys.test(key) || privateValue.test(key)) throw new Error('Private field in research archive')
      verifyPublic(item)
    }
  }
}

const project = (value, keys) => Object.fromEntries(keys.filter((key) => Object.hasOwn(value, key))
  .map((key) => [key, value[key]]))

export function buildResearchArchive(root = new URL('../../', import.meta.url)) {
  const read = (filename) => readFileSync(new URL(filename, root))
  const files = new Map(reportPaths.map((filename) => [filename, read(filename)]))
  const parse = (filename) => JSON.parse(files.get(filename).toString())
  const study = parse(cross + 'report.json')
  const baseline = parse(formal + 'report.json')
  const oldRaw = files.get(formal + 'raw-runs.jsonl.gz')
  if (createHash('sha256').update(oldRaw).digest('hex') !== study.baseline_raw_sha256) {
    throw new Error('4B archive does not match the source digest in the paired report')
  }
  const jsonl = (source) => source.toString().trimEnd().split('\n').map((line) => JSON.parse(line))
  const raw4 = jsonl(gunzipSync(oldRaw))
  const raw8 = jsonl(gunzipSync(files.get(cross + '8b-raw-runs.jsonl.gz')))
  const plans = [baseline.manifest.protocol, study.comparison.protocol]
  const scheduleKey = (row) => JSON.stringify([row.index, row.section, row.case_id, row.seed, row.strategy, row.arm])
  for (const [i, records] of [raw4, raw8].entries()) {
    const jobs = plans[i].jobs
    if (records.length !== study.paired_runs || jobs.length !== records.length || records.some(({ row, run }, j) =>
      row.run_id !== run.id || scheduleKey(row) !== scheduleKey(jobs[j]) ||
      run.config.model_settings.model !== plans[i].environment.model)) {
      throw new Error('Research archive run, model, or schedule mismatch')
    }
  }
  if (raw8.some(({ row }, i) => scheduleKey(row) !== scheduleKey(raw4[i].row))) {
    throw new Error('Research archives must pair on the frozen schedule')
  }
  const failed = raw8.filter(({ row, run }) => row.section === 'formal' && row.case_id === 'basic-25' &&
    row.arm === 'after' && row.path_compliant && row.terminal_error === 'invalid_model_output' &&
    run.events.some((event) => event.type === 'tool' && event.name === 'calculator' &&
      String(event.result?.data?.value) === row.expected_answer))
  if (failed.length !== plans[1].seeds.length) throw new Error('Expected a matched failure example for every seed')
  const hardware = /^\| Environment \| (.+) \|$/m.exec(files.get('docs/qwen3-cross-model.md').toString())?.[1]
  if (!hardware) throw new Error('Missing hardware description in cross-model report')
  const jobs = plans[1].jobs
  const formalJobs = jobs.filter((job) => job.section === 'formal')
  const payload = {
    overview: {
      records: raw4.length + raw8.length, pairs: study.paired_runs, models: plans.length,
      strategies: new Set(formalJobs.map((job) => job.strategy)).size,
      tasks: Object.fromEntries(Object.keys(plans[1].datasets).map((suite) => [suite,
        new Set(raw8.filter(({ row }) => row.section === 'formal' && row.suite === suite).map(({ row }) => row.case_id)).size])),
    },
    summary: study.summary,
    comparisons: study.comparisons,
    ablationEffects: study.ablation_effects,
    bootstrap: study.bootstrap,
    protocol: {
      hardware, environments: plans.map((plan) => plan.environment), temperature: study.temperature_samples_c,
      ...project(plans[1], ['python', 'datasets', 'generation', 'limits', 'provider_timeout', 'revisions', 'seeds', 'order_seed', 'thinking_on']),
    },
    cases: failed.map(({ row, run }) => ({
      caseId: row.case_id, seed: row.seed, expected: row.expected_answer, path: row.tool_path,
      run: {
        ...project(run, ['id', 'task', 'started_at', 'status', 'elapsed_ms', 'output', 'error', 'steps', 'tool_calls',
          'token_usage', 'cost_usd', 'retries']),
        config: { strategy: run.config.strategy, model_settings: project(run.config.model_settings, ['model', 'provider']) },
        events: run.events.map((event) => project(event, ['sequence', 'type', 'phase', 'plan_step', 'model_step', 'duration_ms',
          'output', 'name', 'arguments', 'result', 'error', 'retry_of', 'finish_reason'])),
      },
    })).sort((a, b) => a.seed - b.seed),
  }
  for (const value of [study, baseline, raw4, raw8, jsonl(files.get(cross + '8b-smoke.jsonl')),
    parse(protocol + 'holdout.json'), payload]) verifyPublic(value)
  for (const [name, contents] of files) {
    if (name.endsWith('.csv') || name.endsWith('.md')) verifyPublic(contents.toString())
  }
  files.set('data.json', Buffer.from(JSON.stringify(payload)))
  return files
}

export function researchArchive() {
  const types = { json: 'application/json', csv: 'text/csv', md: 'text/markdown', jsonl: 'application/x-ndjson',
    gz: 'application/gzip', png: 'image/png' }
  return {
    name: 'agentlab-research-archive',
    configureServer(server) {
      const assets = buildResearchArchive()
      const prefix = server.config.base + 'research/'
      server.middlewares.use((request, response, next) => {
        const pathname = request.url?.split('?')[0]
        if (!pathname?.startsWith(prefix)) return next()
        const path = pathname.slice(prefix.length)
        const asset = assets.get(path)
        if (!asset) { response.statusCode = 404; return response.end() }
        response.setHeader('Content-Type', types[path.split('.').at(-1)])
        response.end(asset)
      })
    },
    generateBundle() {
      for (const [name, source] of buildResearchArchive()) this.emitFile({ type: 'asset', fileName: 'research/' + name, source })
    },
  }
}
