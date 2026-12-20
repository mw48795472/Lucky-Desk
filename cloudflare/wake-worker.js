// Cloudflare Worker: start the "Luck Bunny cloud AI worker" GitHub workflow on a
// Cron Trigger (*/10 * * * *), because GitHub's own schedule fires irregularly.
// Secret GITHUB_TOKEN: fine-grained token for mw48795472/Lucky-Desk with
// "Actions: Read and write" only. Visiting the Worker URL does nothing.
const DISPATCH = 'https://api.github.com/repos/mw48795472/Lucky-Desk/actions/workflows/cloud-ai-worker.yml/dispatches'

export default {
  async scheduled(controller, env, ctx) {
    ctx.waitUntil(wake(env))
  },
  async fetch() {
    return new Response('Luck Bunny wake worker', { status: 200 })
  },
}

async function wake(env) {
  if (!env.GITHUB_TOKEN) {
    console.log('GITHUB_TOKEN secret is missing')
    return
  }
  const res = await fetch(DISPATCH, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${env.GITHUB_TOKEN}`,
      Accept: 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
      'User-Agent': 'luck-bunny-wake',
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ ref: 'main' }),
  })
  console.log(res.status === 204 ? 'dispatched' : `dispatch failed: HTTP ${res.status}`)
}
