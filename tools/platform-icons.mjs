// Draw the app's platform badges from the web's icon module.
// Run after `npm run build`, where Playwright and Chromium are installed:
//   node tools/platform-icons.mjs
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'
const { chromium } = createRequire(import.meta.url)('playwright')

const files = { 인스타그램: 'instagram', 페이스북: 'facebook', 유튜브: 'youtube', 블로그: 'blog', 카카오: 'kakao',
  스레드: 'threads', 'X(트위터)': 'x', 틱톡: 'tiktok', 네이버폼: 'naver', 구글폼: 'google-forms', '기타 SNS': 'sns' }
const read = path => readFileSync(new URL('../' + path, import.meta.url), 'utf8')
const out = new URL('../mobile/assets/platforms/', import.meta.url)
mkdirSync(out, { recursive: true })
const browser = await chromium.launch(process.env.CHROMIUM ? { executablePath: process.env.CHROMIUM } : {})
const page = await browser.newPage({ viewport: { width: 96, height: 96 } })
await page.setContent(`<style>body{margin:0;background:transparent}${read('static/style.css').match(/\.pf[^\n]*/g).join('')}</style><div></div>`)
await page.addScriptTag({ content: read('static/platforms.js').replace("'use strict';", '') + ';window.icons=PlatformIcons' })
for (const [name, file] of Object.entries(files)) {
  await page.evaluate(n => { document.querySelector('div').innerHTML = window.icons.badge(n, 96) }, name)
  writeFileSync(new URL(file + '.png', out), await page.screenshot({ omitBackground: true }))
}
await browser.close()
