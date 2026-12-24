// Download the source files of the latest production deployment of a Vercel
// project (deployments made with the Vercel CLI keep their uploaded files).
// Usage (after `vercel.cmd login`):
//   node vercel-source.mjs lucky-desk C:\temp\web-src
// The token is read from the Vercel CLI login on this PC and is never printed.
import { readFileSync, mkdirSync, writeFileSync, existsSync } from 'node:fs'
import { join, dirname, resolve, sep } from 'node:path'
import { homedir } from 'node:os'

const [project, outArg] = process.argv.slice(2)
if (!project || !outArg) {
  console.error('사용법: node vercel-source.mjs <프로젝트이름> <저장할 새 폴더>')
  process.exit(2)
}
const out = resolve(outArg)
if (existsSync(out)) {
  console.error('저장할 폴더가 이미 있습니다. 새 폴더 이름을 지정하세요.')
  process.exit(2)
}
const authFiles = [
  process.env.APPDATA && join(process.env.APPDATA, 'com.vercel.cli', 'Data', 'auth.json'),
  join(homedir(), '.local', 'share', 'com.vercel.cli', 'auth.json'),
  join(homedir(), 'Library', 'Application Support', 'com.vercel.cli', 'auth.json'),
].filter(Boolean)
let token = process.env.VERCEL_TOKEN
for (const file of authFiles) {
  if (token) break
  try { token = JSON.parse(readFileSync(file, 'utf8')).token } catch {}
}
if (!token) {
  console.error('먼저 vercel.cmd login 으로 로그인하세요.')
  process.exit(1)
}

async function api(path) {
  const res = await fetch('https://api.vercel.com' + path, { headers: { Authorization: 'Bearer ' + token } })
  if (!res.ok) throw new Error(`Vercel API ${res.status} (${path.split('?')[0]})`)
  return res
}

async function findDeployment() {
  const scopes = [''] // personal account first, then each team
  try {
    const teams = await (await api('/v2/teams?limit=50')).json()
    for (const t of teams.teams || []) scopes.push(t.id)
  } catch {}
  // The deployment behind the live address. After a rollback it is not the newest one.
  for (const team of scopes) {
    const q = team ? '?teamId=' + team : ''
    try {
      const live = await (await api(`/v13/deployments/${project}.vercel.app${q}`)).json()
      if (live.id && live.target === 'production') return { id: live.id, team, created: live.createdAt }
    } catch {}
  }
  for (const team of scopes) {
    const q = new URLSearchParams({ app: project, target: 'production', state: 'READY', limit: '1' })
    if (team) q.set('teamId', team)
    try {
      const list = await (await api('/v6/deployments?' + q)).json()
      if (list.deployments?.length) return { id: list.deployments[0].uid, team, created: list.deployments[0].created }
    } catch {}
  }
  throw new Error('프로젝트의 운영 배포를 찾지 못했습니다. 프로젝트 이름을 확인하세요.')
}

const { id, team, created } = await findDeployment()
const scope = team ? '?teamId=' + team : ''
console.log('배포:', new Date(created).toLocaleString('ko-KR'))
const tree = await (await api(`/v6/deployments/${id}/files${scope}`)).json()
let count = 0
async function walk(nodes, base) {
  for (const node of nodes) {
    const target = resolve(base, node.name)
    if (!target.startsWith(out + sep)) throw new Error('잘못된 파일 경로')
    if (node.type === 'directory') {
      await walk(node.children || [], target)
    } else if (node.type === 'file' && node.uid) {
      const res = await api(`/v7/deployments/${id}/files/${node.uid}${scope}`)
      let bytes = Buffer.from(await res.arrayBuffer())
      if ((res.headers.get('content-type') || '').includes('application/json')) {
        try {
          const body = JSON.parse(bytes.toString('utf8'))
          if (typeof body?.data === 'string' && Object.keys(body).length === 1) bytes = Buffer.from(body.data, 'base64')
        } catch {}
      }
      mkdirSync(dirname(target), { recursive: true })
      writeFileSync(target, bytes)
      count++
    }
  }
}
// CLI uploads appear under "src"; built output is not needed.
const src = tree.find(n => n.name === 'src' && n.type === 'directory')
if (!src) throw new Error('이 배포에는 업로드된 원본이 없습니다 (Git 배포이거나 빌드 결과만 있음).')
mkdirSync(out, { recursive: true })
await walk(src.children || [], out)
// Link the copy to the same project, so the CLI deploys there without asking.
// The CLI never uploads .vercel. "previous" is the rollback target.
const { id: projectId, accountId: orgId } = await (await api(`/v9/projects/${project}${scope}`)).json()
if (!projectId || !orgId) throw new Error('Vercel 프로젝트 정보를 확인하지 못했습니다.')
mkdirSync(join(out, '.vercel'), { recursive: true })
writeFileSync(join(out, '.vercel', 'project.json'), JSON.stringify({ projectId, orgId }))
writeFileSync(join(out, '.vercel', 'previous'), id)
console.log(`원본 파일 ${count}개를 ${out} 에 저장했습니다.`)
