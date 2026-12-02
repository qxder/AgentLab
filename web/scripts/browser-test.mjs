import { spawn, spawnSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { createServer as createSocket } from 'node:net'
import { fileURLToPath } from 'node:url'
import { setTimeout } from 'node:timers/promises'
import { build, createServer, preview } from 'vite'

const web = fileURLToPath(new URL('../', import.meta.url))
const root = fileURLToPath(new URL('../../', import.meta.url))
const local = process.env.AGENTLAB_E2E_LOCAL === '1'
const base = '/AgentLab/'
let frontend
let backend
let browserTests

function checkPort(port) {
  return new Promise((resolve, reject) => {
    const server = createSocket()
    server.once('error', reject)
    server.listen(port, '127.0.0.1', () => server.close(resolve))
  })
}

async function waitForBackend() {
  for (let attempt = 0; attempt < 80; attempt++) {
    if (backend.exitCode !== null) throw new Error('The local AgentLab API exited during startup.')
    try {
      const response = await fetch('http://127.0.0.1:8000/health', { signal: AbortSignal.timeout(1000) })
      if (response.ok) return
    } catch {
      // Uvicorn may still be importing the app.
    }
    await setTimeout(125)
  }
  throw new Error('The local AgentLab API did not start.')
}

async function stop() {
  if (browserTests && browserTests.exitCode === null) browserTests.kill()
  if (backend && backend.exitCode === null) backend.kill()
  if (frontend) {
    if (typeof frontend.close === 'function') await frontend.close()
    else if (frontend.httpServer?.listening) await new Promise((resolve) => frontend.httpServer.close(resolve))
  }
}

try {
  if (local) {
    await checkPort(8000)
    const relative = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'
    const python = process.env.AGENTLAB_E2E_PYTHON ?? fileURLToPath(new URL('../../' + relative, import.meta.url))
    backend = spawn(python, ['-m', 'agentlab.cli', '--db', '.agentlab/e2e-' + randomUUID() + '.sqlite3', 'serve'],
      { cwd: root, stdio: 'inherit', windowsHide: true })
    backend.once('error', (error) => { console.error(error.message); process.exitCode = 1 })
    await waitForBackend()
    frontend = await createServer({ root: web, mode: 'full' })
    await frontend.listen()
  } else {
    const result = spawnSync(process.execPath, ['node_modules/typescript/bin/tsc', '--noEmit'], { cwd: web, stdio: 'inherit' })
    if (result.status !== 0) throw new Error('TypeScript validation failed.')
    await build({ root: web, base })
    frontend = await preview({ root: web, base })
  }
  browserTests = spawn(process.execPath, ['node_modules/@playwright/test/cli.js', 'test', ...process.argv.slice(2)],
    { cwd: web, stdio: 'inherit', windowsHide: true })
  process.on('SIGINT', () => browserTests.kill())
  process.on('SIGTERM', () => browserTests.kill())
  process.exitCode = await new Promise((resolve, reject) => {
    browserTests.once('error', reject)
    browserTests.once('exit', (code) => resolve(code ?? 1))
  })
} finally {
  await stop()
}
