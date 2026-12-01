import { expect, test } from '@playwright/test'

test('same-origin local mode uses FastAPI runs and benchmark job reports', async ({ page }) => {
  await page.goto('./')
  await page.getByRole('button', { name: 'Switch execution mode' }).click()
  await expect(page.getByText('Connected', { exact: true })).toBeVisible()
  await expect(page.getByLabel('Model provider').locator('option')).toHaveCount(1)
  const runRequest = page.waitForResponse((response) => response.url().endsWith('/api/runs') &&
    response.request().method() === 'POST')
  await page.getByRole('button', { name: 'Run experiment' }).click()
  expect((await runRequest).status()).toBe(202)
  await expect(page.locator('.trace-result.output p')).toHaveText('66')
  await expect(page.locator('.trace-foot')).toContainText('Mock simulation')
  await page.getByRole('link', { name: 'Benchmark' }).click()
  const evaluation = page.waitForResponse((response) => response.url().endsWith('/api/benchmark-jobs') &&
    response.request().method() === 'POST')
  await page.getByRole('button', { name: 'Run benchmark' }).click()
  expect((await evaluation).status()).toBe(202)
  await expect(page.getByText('34 / 34')).toBeVisible()
  await expect(page.locator('.benchmark-result .metrics dd').first()).toHaveText('100%')
  await page.getByRole('link', { name: 'History' }).click()
  await expect(page.getByRole('button', { name: /basic v1\.0\.0/ })).toBeVisible()
  await expect(page.getByRole('button', { name: /stations\.2\.capacity and multiply by 2/ }).first()).toBeVisible()
})
