import { expect, test, type Page, type TestInfo } from '@playwright/test'
import { readFile, writeFile } from 'node:fs/promises'

async function capture(page: Page, info: TestInfo, name: string) {
  if (process.env.AGENTLAB_CAPTURE === '1')
    await page.screenshot({
      path: info.outputPath(name + '.png'), animations: 'disabled',
      fullPage: name === 'playground' || name === 'comparison',
    })
}

test('base path runs a two-tool plan and supports replay and export offline', async ({ page }, info) => {
  const apiCalls: string[] = []
  const pageErrors: string[] = []
  page.on('request', (request) => { if (request.url().includes('/api/')) apiCalls.push(request.url()) })
  page.on('pageerror', (error) => pageErrors.push(error.message))
  await page.goto('./')
  await expect(page).toHaveURL(/\/AgentLab\/$/)
  await expect(page.getByRole('heading', { name: 'Agent Playground' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Switch execution mode' })).toHaveCount(0)
  await expect(page.getByText('Mock simulation')).toBeVisible()
  await expect(page.getByText('Ready to inspect a run')).toBeVisible()
  await page.getByRole('button', { name: 'Run experiment' }).click()
  await expect(page.locator('.trace .status')).toHaveText('Succeeded')
  await expect(page.locator('.trace-result.output p')).toHaveText('66')
  await expect(page.locator('details.event-tool')).toHaveCount(2)
  await page.locator('details.event-tool').first().locator(':scope > summary').click()
  await page.locator('details.event-tool').first().locator('.event-json summary').click()
  await expect(page.locator('details.event-tool').first().locator('pre')).toContainText('"value": 33')
  await page.locator('details.event-tool').first().locator('.event-json summary').click()
  await page.locator('details.event').first().locator(':scope > summary').click()
  await capture(page, info, 'playground')
  await page.getByRole('button', { name: 'Play trace', exact: true }).click()
  await page.getByRole('button', { name: 'Pause trace', exact: true }).click()
  await page.getByRole('button', { name: 'Next event' }).click()
  await expect(page.locator('.event-count')).toHaveText(/^1 \/ 8$/)
  await page.getByRole('button', { name: 'Restart replay' }).click()
  await expect(page.getByRole('button', { name: 'Pause trace', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Pause trace', exact: true }).click()
  const incoming = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export JSON' }).click()
  const download = await incoming
  const run = JSON.parse(await readFile((await download.path())!, 'utf8'))
  expect(run.output).toBe('66')
  expect(run.events).toHaveLength(8)
  expect(apiCalls).toEqual([])
  expect(pageErrors).toEqual([])
})

test('validates values, disables tools, cancels, and reproduces the budget guard', async ({ page }, info) => {
  await page.goto('./')
  await page.getByLabel('Max steps').fill('0')
  await page.getByRole('button', { name: 'Run experiment' }).click()
  await expect(page.getByText('Ready to inspect a run')).toBeVisible()
  await expect.poll(() => page.getByLabel('Max steps').evaluate((element: HTMLInputElement) => element.validity.valid)).toBe(false)
  await page.getByLabel('Max steps').fill('12')
  await page.getByRole('button', { name: 'Run experiment' }).click()
  await page.getByRole('button', { name: 'Cancel', exact: true }).click()
  await expect(page.locator('.trace .status')).toHaveText('Cancelled')
  await page.getByRole('button', { name: 'Budget guard' }).click()
  await page.getByRole('button', { name: 'Run experiment' }).click()
  await expect(page.locator('.trace .status')).toHaveText('Failed')
  await expect(page.locator('.trace .alert code')).toHaveText('tool_budget_exceeded')
  await capture(page, info, 'budget-guard')
  await page.getByRole('button', { name: 'Run again' }).click()
  await expect(page.locator('.trace .alert code')).toHaveText('tool_budget_exceeded')
  await page.getByRole('button', { name: 'Arithmetic' }).click()
  await page.locator('.tool-picker summary').click()
  await page.getByRole('checkbox', { name: 'Calculator' }).uncheck()
  await page.getByRole('button', { name: 'Run experiment' }).click()
  await expect(page.locator('.trace .alert code')).toHaveText('unknown_tool')
  await page.getByLabel('Tool budget').fill('2')
  await page.getByRole('button', { name: 'Save configuration' }).click()
  await page.getByLabel('Tool budget').fill('4')
  await page.getByRole('button', { name: 'Load configuration' }).click()
  await expect(page.getByLabel('Tool budget')).toHaveValue('2')
})

test('detects Chinese, switches languages and theme, and fits mobile', async ({ browser, baseURL }, info) => {
  const context = await browser.newContext({ baseURL, locale: 'zh-CN', viewport: { width: 390, height: 844 } })
  try {
    const page = await context.newPage()
    await page.goto('./')
    await expect(page.getByRole('heading', { name: 'Agent 实验台' })).toBeVisible()
    await page.getByRole('button', { name: '切换主题' }).click()
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
    await capture(page, info, 'mobile-zh')
    await page.getByRole('button', { name: '切换语言' }).click()
    await expect(page.getByRole('heading', { name: 'Agent Playground' })).toBeVisible()
    await page.reload()
    await expect(page.locator('html')).toHaveAttribute('lang', 'en')
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
    expect(await page.locator('body').evaluate((body) => body.scrollWidth)).toBeLessThanOrEqual(390)
  } finally { await context.close() }
})

test('runs all strategies and shows real charts and traces', async ({ page }, info) => {
  await page.goto('./#compare')
  await page.getByRole('button', { name: 'Run all strategies' }).click()
  await expect(page.locator('tbody tr')).toHaveCount(3)
  await expect(page.locator('tbody td', { hasText: 'Succeeded' })).toHaveCount(3)
  const rows = await page.locator('tbody tr').all()
  for (const [index, calls] of [0, 1, 1].entries()) {
    await expect(rows[index].locator('td').nth(2)).toHaveText(String(calls))
    await expect(rows[index].locator('td').nth(4)).toHaveText('408')
  }
  await expect(page.locator('.chart')).toHaveCount(3)
  await expect(page.locator('.compare-traces .trace')).toHaveCount(3)
  await capture(page, info, 'comparison')
})

test('runs benchmark, exports both formats and clears history deliberately', async ({ page }, info) => {
  await page.goto('./#benchmark')
  await page.getByRole('button', { name: 'Run benchmark' }).click()
  await expect(page.getByText('34 / 34')).toBeVisible()
  await expect(page.locator('.benchmark-result .metrics dd').first()).toHaveText('100%')
  await expect(page.locator('.case')).toHaveCount(34)
  await page.getByRole('combobox', { name: 'Case results' }).selectOption('guard')
  await expect(page.locator('.case')).toHaveCount(8)
  await page.locator('.case').first().locator('summary').click()
  await expect(page.locator('.case').first().getByText('Expected error', { exact: true })).toBeVisible()
  await capture(page, info, 'benchmark')
  for (const format of ['JSON', 'CSV']) {
    const incoming = page.waitForEvent('download')
    await page.getByRole('button', { name: 'Export ' + format }).click()
    const download = await incoming
    expect(download.suggestedFilename().endsWith('.' + format.toLowerCase())).toBe(true)
    const content = await readFile((await download.path())!, 'utf8')
    if (format === 'JSON') {
      expect(JSON.parse(content).metrics.passed).toBe(34)
      if (process.env.AGENTLAB_CAPTURE === '1') await writeFile(info.outputPath('browser-benchmark.json'), content)
    }
    else expect(content).toContain('"tool_budget_exceeded"')
  }
  await page.getByRole('link', { name: 'History' }).click()
  await page.getByRole('button', { name: /basic v1\.0\.0/ }).click()
  await expect(page.locator('.benchmark-result .metrics dd').first()).toHaveText('100%')
  await page.getByRole('link', { name: 'History' }).click()
  page.once('dialog', (dialog) => dialog.accept())
  await page.getByRole('button', { name: 'Clear history' }).click()
  await expect(page.getByText('No saved reports in this mode.')).toBeVisible()
  await expect(page.getByText('No saved runs in this mode.')).toBeVisible()
})
