// Rasterises apps/web/public/favicon.svg into the PWA PNG icons using Playwright's Chromium.
// Usage: node scripts/generate-icons.mjs   (re-run whenever favicon.svg changes; commit the PNGs)
import { readFileSync } from 'node:fs';
import { chromium } from '@playwright/test';

const pub = new URL('../apps/web/public/', import.meta.url);
const svg = readFileSync(new URL('favicon.svg', pub), 'utf8');
const targets = [
  { file: 'pwa-192.png', size: 192, pad: 0 },
  { file: 'pwa-512.png', size: 512, pad: 0 },
  { file: 'apple-touch-icon.png', size: 180, pad: 0 },
  // Maskable icons need the important content inside the central 80% safe zone.
  { file: 'pwa-maskable-512.png', size: 512, pad: 0.1 },
];

const browser = await chromium.launch();
const page = await browser.newPage();
for (const { file, size, pad } of targets) {
  await page.setViewportSize({ width: size, height: size });
  const inner = Math.round(size * (1 - 2 * pad));
  await page.setContent(
    `<body style="margin:0;background:#121019;display:grid;place-items:center;width:${size}px;height:${size}px">` +
      `<div style="width:${inner}px;height:${inner}px">${svg.replace('<svg ', '<svg width="100%" height="100%" ')}</div></body>`,
  );
  await page.screenshot({
    path: new URL(file, pub).pathname,
    omitBackground: false,
  });
  console.log(`wrote ${file}`);
}
await browser.close();
