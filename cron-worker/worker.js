// Starts the "Update If New" GitHub workflow daily at 1pm Pacific.
// GitHub's own `schedule` trigger often starts hours late; workflow_dispatch doesn't.
// GH_TOKEN: fine-grained PAT, this repo only, Actions: read and write.

const DISPATCH_URL =
  'https://api.github.com/repos/davidgedye/strava/actions/workflows/update-if-new.yml/dispatches';
const RUN_HOUR = 13;

function pacificHour(ms) {
  return Number(new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/Los_Angeles', hour: 'numeric', hourCycle: 'h23',
  }).format(ms));
}

export default {
  async scheduled(event, env) {
    if (pacificHour(event.scheduledTime) !== RUN_HOUR) return;

    const res = await fetch(DISPATCH_URL, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${env.GH_TOKEN}`,
        Accept: 'application/vnd.github+json',
        'User-Agent': 'strava-cron',  // GitHub rejects requests without one
      },
      body: JSON.stringify({ ref: 'master' }),
    });
    if (!res.ok) throw new Error(`GitHub dispatch failed: ${res.status} ${await res.text()}`);
    console.log('Update If New dispatched');
  },
};
