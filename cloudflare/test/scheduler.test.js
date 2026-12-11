import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import worker, { runScheduled } from "../src/index.js";

const env = {
  GITHUB_OWNER: "hdwills",
  GITHUB_REPO: "kindle-dashboard",
  GITHUB_WORKFLOW: "deploy-dashboard.yml",
  GITHUB_REF: "main",
  GITHUB_TOKEN: "test-token-never-log",
};
const at = text => Date.parse(text);
const time = (hour = 6, minute = 0) => at(`2026-12-12T${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}:00+08:00`);
const run = (overrides = {}) => ({
  id: 123,
  head_branch: "main",
  status: "completed",
  conclusion: "failure",
  created_at: "2026-12-12T06:00:00+08:00",
  ...overrides,
});

function harness(runs = [], options = {}) {
  const calls = [];
  const logs = [];
  const fetchImpl = async (url, init) => {
    calls.push({ url: new URL(url), ...init });
    if (options.fetchImpl) return options.fetchImpl(url, init);
    if (init.method === "POST") return new Response(null, { status: options.postStatus ?? 204 });
    return Response.json({ total_count: runs.length, workflow_runs: runs }, { status: options.getStatus ?? 200 });
  };
  const check = (hour = 6, extra = {}) => runScheduled({ scheduledTime: time(hour) }, env, {
    now: time(hour), fetchImpl, logger: { log: text => logs.push(text) }, ...extra,
  });
  return { check, calls, logs };
}

test("exactly three Cloudflare slots map to Beijing 06:00, 12:00, 18:00", () => {
  const source = readFileSync(new URL("../wrangler.jsonc", import.meta.url), "utf8");
  const config = JSON.parse(source.replace(/^\s*\/\/.*$/gm, ""));
  assert.deepEqual(config.triggers.crons, ["0 4,10,22 * * *"]);
  assert.equal(config.workers_dev, false);
  assert.equal(config.preview_urls, false);
  assert.equal(config.vars.GITHUB_TOKEN, undefined);
  const utcHours = config.triggers.crons[0].split(" ")[1].split(",").map(Number);
  assert.deepEqual(utcHours.map(hour => (hour + 8) % 24).sort((a, b) => a - b), [6, 12, 18]);
  const workflow = readFileSync(new URL("../../.github/workflows/deploy-dashboard.yml", import.meta.url), "utf8");
  assert.doesNotMatch(workflow, /^\s+schedule:/m);
  assert.match(workflow, /^\s+workflow_dispatch:/m);
});

for (const hour of [6, 12, 18]) {
  test(`${hour}:00 dispatch uses the current slot, main branch and authenticated API`, async () => {
    const h = harness();
    assert.equal((await h.check(hour)).action, "dispatched");
    assert.equal(h.calls.length, 2);
    const [get, post] = h.calls;
    assert.equal(get.url.origin, "https://api.github.com");
    assert.equal(get.url.pathname, "/repos/hdwills/kindle-dashboard/actions/workflows/deploy-dashboard.yml/runs");
    assert.equal(get.url.searchParams.get("branch"), "main");
    assert.equal(get.url.searchParams.get("created"), `>=${new Date(time(hour)).toISOString()}`);
    assert.equal(post.method, "POST");
    assert.equal(post.url.pathname, "/repos/hdwills/kindle-dashboard/actions/workflows/deploy-dashboard.yml/dispatches");
    assert.deepEqual(JSON.parse(post.body), { ref: "main" });
    assert.equal(post.headers.Authorization, `Bearer ${env.GITHUB_TOKEN}`);
    assert.equal(post.redirect, "error");
    assert.ok(post.signal instanceof AbortSignal);
    assert.ok(!h.logs.join("").includes(env.GITHUB_TOKEN));
  });

  test(`${hour}:00 success only suppresses duplicate builds for the same slot`, async () => {
    const h = harness([run({ conclusion: "success", created_at: new Date(time(hour)).toISOString() })]);
    assert.equal((await h.check(hour)).action, "already_deployed");
    assert.equal(h.calls.length, 1);
  });
}

test("morning success does not suppress noon or evening updates", async () => {
  for (const hour of [12, 18]) {
    const h = harness([run({ conclusion: "success" })]);
    assert.equal((await h.check(hour)).action, "dispatched");
  }
});

test("yesterday, a different branch or a future run cannot count as this slot", async () => {
  const h = harness([
    run({ conclusion: "success", created_at: "2026-12-11T23:59:59+08:00" }),
    run({ conclusion: "success", head_branch: "other" }),
    run({ conclusion: "success", created_at: "2026-12-12T07:00:00+08:00" }),
  ]);
  assert.equal((await h.check()).action, "dispatched");
});

for (const status of ["queued", "in_progress", "waiting", "requested", "pending"]) {
  test(`${status} run in the same slot prevents duplicate dispatch`, async () => {
    const h = harness([run({ status, conclusion: null })]);
    assert.equal((await h.check()).action, "waiting_for_run");
    assert.equal(h.calls.length, 1);
  });
}

for (const conclusion of ["failure", "cancelled", "timed_out", "skipped", "action_required"]) {
  test(`${conclusion} result does not suppress a valid invocation`, async () => {
    const h = harness([run({ conclusion })]);
    assert.equal((await h.check()).action, "dispatched");
  });
}

test("a slightly delayed Cloudflare event can still dispatch before download", async () => {
  const h = harness();
  assert.equal((await h.check(6, { now: time(6, 1) })).action, "dispatched");
});

test("the 10-minute deadline and cross-day events cause no network requests", async () => {
  const h = harness();
  for (const now of [time(6, 10), time(12), at("2026-12-13T06:00:00+08:00")]) {
    assert.equal((await h.check(6, { now })).action, "skipped_outside_window");
  }
  assert.equal(h.calls.length, 0);
});

test("there are no extra retry or final-verification slots", async () => {
  let called = false;
  for (const scheduledTime of [time(5), time(6, 5), time(6, 20), time(6, 55)]) {
    const result = await runScheduled({ scheduledTime }, env, { now: scheduledTime,
      fetchImpl: async () => { called = true; }, logger: { log() {} } });
    assert.equal(result.action, "skipped_outside_window");
  }
  assert.equal(called, false);
});

test("year rollover queries the correct previous-day UTC slot", async () => {
  const now = at("2027-01-01T06:00:00+08:00");
  await runScheduled({ scheduledTime: now }, env, { now, fetchImpl: async (url, init) => {
    if (init.method === "GET") {
      assert.equal(new URL(url).searchParams.get("created"), ">=2026-12-31T22:00:00.000Z");
      return Response.json({ total_count: 0, workflow_runs: [] });
    }
    return new Response(null, { status: 204 });
  }, logger: { log() {} } });
});

for (const getStatus of [401, 403, 429, 500]) {
  test(`HTTP ${getStatus} while checking runs fails without dispatch`, async () => {
    const h = harness([], { getStatus });
    await assert.rejects(h.check(), new RegExp(`HTTP ${getStatus}`));
    assert.equal(h.calls.length, 1);
  });
}

test("a rejected dispatch is an error; POST is never retried immediately", async () => {
  const h = harness([], { postStatus: 403 });
  await assert.rejects(h.check(), /GitHub POST returned HTTP 403/);
  assert.equal(h.calls.length, 2);
  assert.equal(h.logs.length, 0);
});

test("malformed JSON is not interpreted as an empty run list", async () => {
  const h = harness([], { fetchImpl: async () => new Response("not json") });
  await assert.rejects(h.check(), /invalid JSON/);
  assert.equal(h.calls.length, 1);
});

test("missing configuration causes no network request", async () => {
  let called = false;
  await assert.rejects(runScheduled({ scheduledTime: time() }, { ...env, GITHUB_TOKEN: "" }, {
    now: time(), fetchImpl: async () => { called = true; },
  }), /Missing configuration: GITHUB_TOKEN/);
  assert.equal(called, false);
});

test("network failure errors do not expose tokens", async () => {
  const h = harness([], { fetchImpl: async () => { throw new Error(env.GITHUB_TOKEN); } });
  await assert.rejects(h.check(), error => !error.message.includes(env.GITHUB_TOKEN)
    && /request failed or timed out/.test(error.message));
  assert.equal(h.calls.length, 1);
});

test("success on a second page still prevents duplicate dispatch", async () => {
  let calls = 0;
  const h = harness([], { fetchImpl: async (url, init) => {
    calls++;
    assert.equal(init.method, "GET");
    const page = new URL(url).searchParams.get("page");
    return Response.json({ total_count: 101, workflow_runs: page === "1"
      ? Array.from({ length: 100 }, () => run()) : [run({ conclusion: "success" })] });
  } });
  assert.equal((await h.check()).action, "already_deployed");
  assert.equal(calls, 2);
});

test("an incomplete run list stops instead of dispatching", async () => {
  const h = harness([], { fetchImpl: async () => Response.json({ total_count: 101, workflow_runs: [] }) });
  await assert.rejects(h.check(), /run list is incomplete/);
  assert.equal(h.calls.length, 1);
});

test("the worker has no HTTP endpoint that triggers builds", async () => {
  assert.equal((await worker.fetch(new Request("https://example.com/trigger"), env)).status, 404);
});
