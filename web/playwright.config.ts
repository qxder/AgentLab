import { defineConfig } from '@playwright/test'

const local = process.env.AGENTLAB_E2E_LOCAL === '1'
const origin = local ? 'http://127.0.0.1:5173' : 'http://127.0.0.1:4173/AgentLab/'
const channel = process.env.PLAYWRIGHT_CHANNEL || (process.platform === 'win32' ? 'msedge' : undefined)

export default defineConfig({
  testDir: './tests',
  testMatch: local ? 'local.spec.ts' : ['playground.spec.ts', 'research.spec.ts'],
  workers: 1,
  reporter: 'list',
  outputDir: local ? 'test-results/local' : 'test-results/static',
  use: { baseURL: origin, channel, locale: 'en-US',
    viewport: { width: 1440, height: 1100 }, trace: 'retain-on-failure' },
})
