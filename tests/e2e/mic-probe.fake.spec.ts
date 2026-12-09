import { expect, test } from './fixtures';

// SYNTHETIC AUDIO: Chromium's fake capture device (a generated tone), not a real microphone.
// This proves the web capture code path works; it says nothing about physical devices.
test('web microphone probe captures from the (fake) device and reports levels', async ({
  page,
  problems,
}) => {
  await page.goto('/#/settings');
  await page.getByRole('button', { name: 'Run probe' }).click();
  const report = page.getByTestId('probe-report');
  await expect(report).toBeVisible({ timeout: 10_000 });
  const data = JSON.parse((await report.textContent()) ?? '{}') as Record<string, unknown>;
  expect(data.platform).toBe('web');
  expect(data.permission).toBe('granted');
  expect(data.captured).toBe(true);
  expect(typeof data.sampleRate).toBe('number');
  expect(data.rmsDbfs).toEqual(expect.any(Number));
  expect(data.rmsDbfs as number).toBeGreaterThan(-60); // the fake device emits an audible tone
  expect(problems).toEqual([]);
});
