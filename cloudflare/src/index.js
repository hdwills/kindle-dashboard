const HOUR = 60 * 60 * 1000;
const BEIJING_OFFSET = 8 * HOUR;
const BUILD_HOURS = new Set([6, 12, 18]);
const DOWNLOAD_DELAY = 10 * 60 * 1000;
const PAGE_SIZE = 100;
const MAX_PAGES = 5;

function beijingTime(epoch) {
  const shifted = new Date(epoch + BEIJING_OFFSET);
  return {
    day: shifted.toISOString().slice(0, 10),
    hour: shifted.getUTCHours(),
    minute: shifted.getUTCMinutes(),
  };
}

function configFrom(env) {
  const config = {};
  for (const key of ["GITHUB_OWNER", "GITHUB_REPO", "GITHUB_WORKFLOW", "GITHUB_REF", "GITHUB_TOKEN"]) {
    if (typeof env[key] !== "string" || !env[key].trim()) {
      throw new Error(`Missing configuration: ${key}`);
    }
    config[key] = env[key].trim();
  }
  return config;
}

async function githubRequest(fetchImpl, url, config, { method = "GET", body } = {}) {
  let response;
  try {
    response = await fetchImpl(url, {
      method,
      redirect: "error",
      headers: {
        "Accept": "application/vnd.github+json",
        "Authorization": `Bearer ${config.GITHUB_TOKEN}`,
        "Content-Type": "application/json",
        "User-Agent": "kindle-dashboard-scheduler",
        "X-GitHub-Api-Version": "2026-03-10",
      },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
      signal: AbortSignal.timeout(15000),
    });
  } catch {
    // Do not include a request, response body, or token in errors/logs.
    throw new Error(`GitHub ${method} request failed or timed out`);
  }
  if (!response.ok) {
    throw new Error(`GitHub ${method} returned HTTP ${response.status}`);
  }
  return response;
}

async function listSlotRuns(fetchImpl, workflowUrl, config, scheduledTime) {
  const runs = [];
  for (let page = 1; page <= MAX_PAGES; page++) {
    const url = new URL(`${workflowUrl}/runs`);
    url.searchParams.set("branch", config.GITHUB_REF);
    url.searchParams.set("created", `>=${new Date(scheduledTime).toISOString()}`);
    url.searchParams.set("per_page", String(PAGE_SIZE));
    url.searchParams.set("page", String(page));
    const response = await githubRequest(fetchImpl, url.href, config);
    let data;
    try {
      data = await response.json();
    } catch {
      throw new Error("GitHub returned invalid JSON; no dispatch sent");
    }
    if (!Array.isArray(data.workflow_runs) || !Number.isInteger(data.total_count)
      || data.total_count < 0 || data.workflow_runs.length > PAGE_SIZE) {
      throw new Error("GitHub returned an invalid run list; no dispatch sent");
    }
    for (const run of data.workflow_runs) {
      if (!run || typeof run.status !== "string" || !Number.isFinite(Date.parse(run.created_at))) {
        throw new Error("GitHub returned an invalid run; no dispatch sent");
      }
    }
    runs.push(...data.workflow_runs);
    if (page * PAGE_SIZE >= data.total_count) return runs;
    if (data.workflow_runs.length < PAGE_SIZE) break;
  }
  throw new Error("GitHub run list is incomplete; no dispatch sent");
}

export async function runScheduled(controller, env, {
  fetchImpl = globalThis.fetch,
  now = Date.now(),
  logger = console,
} = {}) {
  if (!Number.isFinite(now) || !Number.isFinite(controller.scheduledTime)) {
    throw new Error("Invalid scheduler time");
  }
  const scheduled = beijingTime(controller.scheduledTime);
  function report(action, details = {}) {
    const result = { action, beijing_day: scheduled.day, beijing_hour: scheduled.hour, ...details };
    logger.log(JSON.stringify(result));
    return result;
  }

  // Only the three configured slots can dispatch, before their Kindle download time.
  if (!BUILD_HOURS.has(scheduled.hour) || scheduled.minute !== 0
    || controller.scheduledTime > now || now >= controller.scheduledTime + DOWNLOAD_DELAY) {
    return report("skipped_outside_window");
  }

  const config = configFrom(env);
  const repositoryPath = `${encodeURIComponent(config.GITHUB_OWNER)}/${encodeURIComponent(config.GITHUB_REPO)}`;
  const workflowUrl = `https://api.github.com/repos/${repositoryPath}/actions/workflows/${encodeURIComponent(config.GITHUB_WORKFLOW)}`;
  const runs = (await listSlotRuns(fetchImpl, workflowUrl, config, controller.scheduledTime))
    .filter(run => run.head_branch === config.GITHUB_REF
      && Date.parse(run.created_at) >= controller.scheduledTime
      && Date.parse(run.created_at) <= now);

  // A morning success cannot suppress a fresh noon or evening build.
  // Complete workflow success includes Pages deployment, not just rendering.
  const successful = runs.find(run => run.status === "completed" && run.conclusion === "success");
  if (successful) return report("already_deployed", { run_id: successful.id });

  const active = runs.find(run => run.status !== "completed");
  if (active) return report("waiting_for_run", { run_id: active.id, status: active.status });

  // Do not immediately retry this POST: a lost response can still have created a run.
  await githubRequest(fetchImpl, `${workflowUrl}/dispatches`, config, {
    method: "POST",
    body: { ref: config.GITHUB_REF },
  });
  return report("dispatched");
}

export default {
  async scheduled(controller, env) {
    return runScheduled(controller, env);
  },
  async fetch() {
    // No public endpoint that can consume the GitHub token or start a build.
    return new Response("Not found", { status: 404 });
  },
};
