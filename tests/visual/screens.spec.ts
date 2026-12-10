import { fileURLToPath } from 'node:url';
import { expect, SCREENS, setTheme, test } from '../e2e/fixtures';

// Visual regression baselines live in tests/visual/__screenshots__/. They are generated on the
// GitHub Actions Linux runner; see docs/TEST-STRATEGY.md before updating them.

// Full-page captures stitch fixed elements at their first-viewport position; render the tab bar in flow.
const stylePath = fileURLToPath(new URL('full-page.css', import.meta.url));

for (const theme of ['light', 'dark'] as const) {
  for (const screen of SCREENS) {
    test(`visual ${screen} ${theme}`, async ({ page }) => {
      await setTheme(page, theme);
      await page.goto(`/#/${screen}`);
      await expect(page.locator('#screen-title')).toBeAttached();
      if (screen === 'settings') {
        await expect(page.getByTestId('health-status')).toContainText('Connected');
      }
      // The status line includes a latency figure and the About card the commit; mask both.
      const mask = [page.getByTestId('health-status'), page.locator('.kv code')];
      await expect(page).toHaveScreenshot(`${screen}-${theme}.png`, {
        fullPage: true,
        mask,
        stylePath,
      });
    });
  }
}
