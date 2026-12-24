import { defineConfig } from '@playwright/test';
import config from './playwright.config.js';

export default defineConfig({
  ...config,
  testDir: './e2e-demo',
  workers: 1,
  webServer: config.webServer.map((server, index) => index === 0 ? {
    ...server,
    command: '../.venv/bin/python -m app.demo && ' + server.command,
  } : server),
});
