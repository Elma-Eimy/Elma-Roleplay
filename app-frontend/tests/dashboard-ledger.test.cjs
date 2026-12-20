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

test("computeDailyBarGeometry normalizes bars, selects latest active day, and handles empty days", () => {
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

test("model prices handle free tiers, missing prices, cache premiums and reasoning included in output", () => {
  const { ledger } = loadDashboardModules();
  for (const invalid of ["", "  ", "-1", "NaN", "1e10", "1,5", "2.3.4"]) {
    assert.equal(ledger.parsePrice("m", [invalid, "0", "1"]), null);
  }
  const row = { model: "m", prompt_tokens: 1000000, cached_tokens: 750000,
    completion_tokens: 100000, reasoning_tokens: 60000, total_tokens: 1100000 };
  const rate = ledger.parsePrice("m", ["2", ".4", "4"]);
  const quote = ledger.estimateUsage([row, { ...row, model: "other" }], [rate]);
  assert.equal(quote.missing, 1);
  assert.equal(ledger.formatYuan(quote.cost), "¥1.20");
  assert.equal(ledger.formatYuan(quote.saved), "¥1.20");
  assert.equal(ledger.estimateUsage([row], []).cost, null);
  assert.equal(ledger.estimateUsage([row], [ledger.parsePrice("m", ["0", "0", "0"])]).cost, 0);
  assert.equal(ledger.estimateUsage([row], [{ ...rate, cached: 3 }]).saved, -0.75);
  assert.equal(ledger.formatYuan(0.00001), "<¥0.0001");
  assert.equal(ledger.estimateUsage([{ ...row, total_tokens: 42 }], [rate]).incomplete, true);
});

test("cursor helpers clamp sliding windows to real history without inventing empty leading days", () => {
  const { ledger, mockApi } = loadDashboardModules();

  const makePoints = (startIso, count) =>
    Array.from({ length: count }, (_, i) => ({
      date: ledger.addIsoDays(startIso, i),
      calls: 1,
      prompt_tokens: 100,
      cached_tokens: 50,
      uncached_prompt_tokens: 50,
      completion_tokens: 20,
      reasoning_tokens: 0,
      total_tokens: 120,
      cache_hit_rate: 0.5,
    }));

  const sevenPoints = makePoints("2026-12-14", 7);
  assert.equal(ledger.trimDailyPointsToExistingSpan(sevenPoints, "2026-12-20").length, 1);
  assert.equal(ledger.trimDailyPointsToExistingSpan(sevenPoints, "2026-12-20")[0].date, "2026-12-20");
  assert.equal(ledger.trimDailyPointsToExistingSpan(sevenPoints, null).length, 7);

  // 1 天数据：不可往前也不可往后
  assert.deepEqual(
    {
      ...ledger.computePeriodCursorStep(
        {
          days: 7,
          start_date: "2026-12-14",
          end_date: "2026-12-20",
          earliest_date: "2026-12-20",
          today: "2026-12-20",
        },
        -1,
      ),
    },
    { canMove: false, nextEndDate: null },
  );
  assert.deepEqual(
    {
      ...ledger.computePeriodCursorStep(
        {
          days: 7,
          start_date: "2026-12-14",
          end_date: "2026-12-20",
          earliest_date: "2026-12-20",
          today: "2026-12-20",
        },
        1,
      ),
    },
    { canMove: false, nextEndDate: null },
  );

  // 8 天数据（12-13..12-20），7 天窗口：12-14..12-20 -> 12-13..12-19 (end=12-19) -> 不能再往前 -> 往后回到 null
  const prev8 = ledger.computePeriodCursorStep(
    {
      days: 7,
      start_date: "2026-12-14",
      end_date: "2026-12-20",
      earliest_date: "2026-12-13",
      today: "2026-12-20",
    },
    -1,
  );
  assert.deepEqual({ ...prev8 }, { canMove: true, nextEndDate: "2026-12-19" });
  assert.deepEqual(
    {
      ...ledger.computePeriodCursorStep(
        {
          days: 7,
          start_date: "2026-12-13",
          end_date: "2026-12-19",
          earliest_date: "2026-12-13",
          today: "2026-12-20",
        },
        -1,
      ),
    },
    { canMove: false, nextEndDate: null },
  );
  assert.deepEqual(
    {
      ...ledger.computePeriodCursorStep(
        {
          days: 7,
          start_date: "2026-12-13",
          end_date: "2026-12-19",
          earliest_date: "2026-12-13",
          today: "2026-12-20",
        },
        1,
      ),
    },
    { canMove: true, nextEndDate: null },
  );

  // 10 天数据（12-11..12-20），7 天窗口：12-14..12-20 -> 12-11..12-17 (end=12-17)
  assert.deepEqual(
    {
      ...ledger.computePeriodCursorStep(
        {
          days: 7,
          start_date: "2026-12-14",
          end_date: "2026-12-20",
          earliest_date: "2026-12-11",
          today: "2026-12-20",
        },
        -1,
      ),
    },
    { canMove: true, nextEndDate: "2026-12-17" },
  );

  // 20 天数据（12-01..12-20），15 天窗口：12-06..12-20 -> 12-01..12-15 (end=12-15)
  assert.deepEqual(
    {
      ...ledger.computePeriodCursorStep(
        {
          days: 15,
          start_date: "2026-12-06",
          end_date: "2026-12-20",
          earliest_date: "2026-12-01",
          today: "2026-12-20",
        },
        -1,
      ),
    },
    { canMove: true, nextEndDate: "2026-12-15" },
  );

  // clampWindowEnd：贴边保持窗口长度
  assert.equal(ledger.clampWindowEnd(10, 10, 7, -1), 7);
  assert.equal(ledger.clampWindowEnd(10, 7, 7, 1), 10);
  assert.equal(ledger.clampWindowEnd(20, 20, 15, -1), 15);
  assert.equal(ledger.clampWindowEnd(5, 5, 15, -1), 5);

  // Mock dashboard endDate + earliest_date / today
  const fixedNow = Date.UTC(2026, 11, 20, 12, 0, 0);
  const latest = mockApi.getMockTokenUsageDashboard({ days: 7, tzOffsetMinutes: 480 }, fixedNow);
  assert.equal(latest.range.today, "2026-12-20");
  assert.ok(typeof latest.range.earliest_date === "string" && latest.range.earliest_date < latest.range.today);
  const earlier = mockApi.getMockTokenUsageDashboard(
    { days: 7, endDate: "2026-12-13", tzOffsetMinutes: 480 },
    fixedNow,
  );
  assert.equal(earlier.range.end_date, "2026-12-13");
  assert.equal(earlier.range.start_date, "2026-12-07");
  assert.equal(earlier.range.today, "2026-12-20");
  assert.equal(earlier.daily_trend.length, 7);
  assert.equal(earlier.daily_trend[6].date, "2026-12-13");
});
