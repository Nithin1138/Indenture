import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

// Ensure localhost/127.0.0.1 E2E probes bypass system HTTP proxies cleanly.
for (const key of ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"]) {
  delete process.env[key];
}
process.env.NO_PROXY = "127.0.0.1,localhost";

const apiPort = process.env.E2E_API_PORT ?? "18000";
const webPort = process.env.E2E_WEB_PORT ?? "13000";
const repoRoot = path.resolve(__dirname, "..");
const pythonBin =
  process.env.INDENTURE_PYTHON ?? path.join(repoRoot, ".venv", "bin", "python");

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  timeout: process.env.CI ? 90_000 : 45_000,
  expect: {
    timeout: process.env.CI ? 30_000 : 15_000,
  },
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: `http://127.0.0.1:${webPort}`,
    trace: "on-first-retry",
    acceptDownloads: true,
    launchOptions: {
      args: ["--no-proxy-server"],
    },
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
  webServer: [
    {
      command: `"${pythonBin}" -m uvicorn indenture.api.app:app --host 127.0.0.1 --port ${apiPort}`,
      cwd: repoRoot,
      env: {
        ...process.env,
        PYTHONPATH: path.join(repoRoot, "src"),
        INDENTURE_CORS_ORIGINS: `http://127.0.0.1:${webPort},http://localhost:${webPort}`,
        NO_PROXY: "127.0.0.1,localhost",
      },
      url: `http://127.0.0.1:${apiPort}/api/v1/health`,
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: `./node_modules/.bin/next start --hostname 127.0.0.1 --port ${webPort}`,
      cwd: __dirname,
      env: {
        ...process.env,
        NEXT_TELEMETRY_DISABLED: "1",
        INDENTURE_API_ORIGIN: `http://127.0.0.1:${apiPort}`,
        NO_PROXY: "127.0.0.1,localhost",
      },
      url: `http://127.0.0.1:${webPort}/`,
      reuseExistingServer: false,
      timeout: 30_000,
    },
  ],
});
