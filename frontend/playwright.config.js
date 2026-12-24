import { defineConfig } from '@playwright/test';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const dbDir = mkdtempSync(join(tmpdir(), 'expim-e2e-'));
process.on('exit', () => rmSync(dbDir, { recursive: true, force: true }));

export default defineConfig({
  testDir: './e2e',
  use: { baseURL: 'http://127.0.0.1:5174' },
  webServer: [
    {
      command: '../.venv/bin/python -m uvicorn app.main:app --port 8001',
      cwd: '../backend',
      env: { EXPIM_DB: join(dbDir, 'test.sqlite') },
      url: 'http://127.0.0.1:8001/api/products',
      reuseExistingServer: false,
    },
    {
      command: 'npm run dev -- --port 5174 --strictPort',
      env: { EXPIM_API_URL: 'http://127.0.0.1:8001' },
      url: 'http://127.0.0.1:5174',
      reuseExistingServer: false,
    },
  ],
});
