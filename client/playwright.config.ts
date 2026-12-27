import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir: './tests',
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  use: {
    baseURL: 'http://127.0.0.1:5080',
    browserName: 'chromium',
    // Without this, contrast checks can read a color halfway through a transition.
    contextOptions: { reducedMotion: 'reduce' },
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  webServer: {
    command: 'dotnet run --no-build --configuration Release --no-launch-profile --project ../UISampleSpark.UI --urls http://127.0.0.1:5080',
    url: 'http://127.0.0.1:5080/health',
    reuseExistingServer: !process.env.CI,
    env: { ASPNETCORE_ENVIRONMENT: 'Development', ApiSecurity__RequireApiKey: 'false', RateLimiting__RequestsPerMinute: '5000' },
  },
});
