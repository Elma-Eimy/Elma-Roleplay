const test = require("node:test");
const assert = require("node:assert/strict");
const { createLoader } = require("./helpers/load-ts.cjs");

function loadDashboardModules() {
  const load = createLoader({
    mocks: {
      "./config": { request: async () => ({}), USE_MOCK: true },
    },
  });
  return {
    ledger: load("utils/dashboardLedger.ts"),
    mockApi: load("api/mock/dashboard.ts"),
  };
}

test("dashboardLedger formats compact tokens, percentages, latencies, and deltas", () => {
  const { ledger } = loadDashboardModules();
  assert.equal(ledger.formatCompactTokens(0), "0");
  assert.equal(ledger.formatCompactTokens(9060), "9,060");
  assert.equal(ledger.formatCompactTokens(45200), "45.2K");
  assert.equal(ledger.formatCompactTokens(1480000), "1.48M");

  assert.equal(ledger.formatPercent(0.6954), "69.5%");
  assert.equal(ledger.formatPercent(1.5), "100.0%");
  assert.equal(ledger.formatPercent(-0.2), "0.0%");

  assert.equal(ledger.formatLatency(null), "—");
  assert.equal(ledger.formatLatency(640), "640ms");
  assert.equal(ledger.formatLatency(2430), "2.4s");

  assert.deepEqual(
    { ...ledger.formatDeltaBadge(0.7, 0.6, "percent_points") },
    { text: "+10.0 pt", tone: "up" },
  );
  assert.deepEqual(
    { ...ledger.formatDeltaBadge(800, 1000, "ratio") },
    { text: "-20%", tone: "down" },
  );
  assert.equal(ledger.formatDeltaBadge(100, null, "ratio"), null);
});

test("computeDailyBarGeometry normalizes bars, selects latest active day, and builds ring gradient", () => {
  const { ledger } = loadDashboardModules();
  const points = [
    {
      date: "2026-12-14",
      calls: 2,
      prompt_tokens: 1000,
      cached_tokens: 600,
      uncached_prompt_tokens: 400,
      completion_tokens: 200,
      reasoning_tokens: 0,
      total_tokens: 1200,
      cache_hit_rate: 0.6,
    },
    {
      date: "2026-12-15",
      calls: 4,
      prompt_tokens: 2000,
      cached_tokens: 1500,
      uncached_prompt_tokens: 500,
      completion_tokens: 400,
      reasoning_tokens: 100,
      total_tokens: 2400,
      cache_hit_rate: 0.75,
    },
    {
      date: "2026-12-16",
      calls: 0,
      prompt_tokens: 0,
      cached_tokens: 0,
      uncached_prompt_tokens: 0,
      completion_tokens: 0,
      reasoning_tokens: 0,
      total_tokens: 0,
      cache_hit_rate: 0,
    },
  ];

  const geom = ledger.computeDailyBarGeometry(points, "tokens");
  assert.equal(geom.maxTotalTokens, 2400);
  assert.equal(geom.defaultActiveIndex, 1);
  assert.equal(geom.items[0].totalHeightPct, 50);
  assert.equal(geom.items[1].totalHeightPct, 100);
  assert.equal(geom.items[2].hasActivity, false);
  assert.equal(geom.items[2].totalHeightPct, 0);

  // 0% 缓存命中率在命中率视角下应显示 0 高度而非 6%；仅含 total_tokens 时仍保留柱高
  const zeroRateAndTotalOnly = ledger.computeDailyBarGeometry(
    [
      {
        date: "2026-12-15",
        calls: 1,
        prompt_tokens: 0,
        cached_tokens: 0,
        uncached_prompt_tokens: 0,
        completion_tokens: 0,
        reasoning_tokens: 0,
        total_tokens: 1000,
        cache_hit_rate: 0,
      },
    ],
    "cache_rate",
  );
  assert.equal(zeroRateAndTotalOnly.items[0].totalHeightPct, 100);
  assert.equal(zeroRateAndTotalOnly.items[0].rateHeightPct, 0);

  // 超过 30 天按本地自然日输出 MM/DD
  const oldIso = new Date(2026, 9, 5, 23, 30, 0).toISOString();
  const nowRef = new Date(2026, 11, 16, 10, 0, 0).getTime();
  assert.equal(ledger.formatRelativeTime(oldIso, nowRef), "10/05");

  const grad = ledger.buildRingConicGradient(0.5, "#427a6a", "#e6efec");
  assert.equal(grad, "conic-gradient(#427a6a 0deg 180deg, #e6efec 180deg 360deg)");
});

test("mock dashboard filters by days, taskType, and model consistently", () => {
  const { mockApi } = loadDashboardModules();
  const fixedNow = Date.UTC(2026, 11, 16, 12, 0, 0);

  const full30 = mockApi.getMockTokenUsageDashboard({ days: 30, tzOffsetMinutes: 480 }, fixedNow);
  assert.equal(full30.daily_trend.length, 30);
  assert.ok(full30.summary.total_calls > 0);
  assert.ok(full30.by_task.length >= 4);
  assert.ok(full30.by_model.length >= 2);
  assert.ok(full30.previous_summary !== null);

  const chatOnly = mockApi.getMockTokenUsageDashboard(
    { days: 7, tzOffsetMinutes: 480, taskType: "chat" },
    fixedNow,
  );
  assert.equal(chatOnly.daily_trend.length, 7);
  assert.equal(chatOnly.by_task.length, 1);
  assert.equal(chatOnly.by_task[0].task_type, "chat");
  assert.ok(chatOnly.recent_calls.every((row) => row.task_type === "chat"));

  const allTime = mockApi.getMockTokenUsageDashboard({ days: 0, tzOffsetMinutes: 480 }, fixedNow);
  assert.equal(allTime.previous_summary, null);
  assert.ok(allTime.summary.total_calls >= full30.summary.total_calls);
});
