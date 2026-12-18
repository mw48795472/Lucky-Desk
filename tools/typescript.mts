// Compile each script context independently. Chrome, Gradle and the Python
// server read the checked-in JS directly, without a Node dependency at runtime.
import {existsSync, readFileSync, writeFileSync} from 'node:fs';
import {relative, resolve, sep} from 'node:path';
import ts from 'typescript';

const mode = process.argv[2];
if (!['check', 'build', 'verify'].includes(mode)) throw Error('Expected check, build or verify');
const inputs = new Set<string>();
const outputs = new Map<string, string>();
const source = resolve('src');
const diagnostics: ts.Diagnostic[] = [];
const projects = ['tsconfig', 'tsconfig.insights', 'tsconfig.cloud', 'tsconfig.extension', 'tsconfig.naver', 'tsconfig.tests'];
for (const name of projects) {
  const config = ts.getParsedCommandLineOfConfigFile(
    resolve(name + '.json'), {noEmit: mode === 'check'},
    {...ts.sys, onUnRecoverableConfigFileDiagnostic: d => diagnostics.push(d)}
  );
  if (!config) continue;
  diagnostics.push(...config.errors);
  for (const file of config.fileNames) inputs.add(resolve(file));
  const program = ts.createProgram(config.fileNames, config.options);
  const errors = ts.getPreEmitDiagnostics(program);
  diagnostics.push(...errors);
  if (errors.length || mode === 'check') continue;
  const result = program.emit(undefined, (filename, content) => {
    if (!filename.endsWith('.js')) return;
    const target = relative(source, filename).split(sep).join('/');
    if (target.startsWith('../')) throw Error(filename);
    const code = `// Generated from src/${target.slice(0, -3)}.ts by npm run build.\n${content}`;
    if (outputs.has(target) && outputs.get(target) !== code) throw Error('Inconsistent output for ' + target);
    outputs.set(target, code);
  });
  diagnostics.push(...result.diagnostics);
}

for (const file of ts.sys.readDirectory('src', ['.ts'])) {
  if (!inputs.has(resolve(file))) throw Error('Unchecked source ' + file);
}

// A removed or excluded source must not leave an old script in a package.
if (mode !== 'check' && !diagnostics.length) {
  for (const dir of ['static', 'web', 'extension', 'naver_assist', 'cloud_survey/survey-release']) {
    for (const script of ts.sys.readDirectory(dir, ['.js'])) {
      if (!outputs.has(script)) throw Error('No TypeScript source for ' + script);
    }
  }
}
if (diagnostics.length) {
  console.error(ts.formatDiagnostics(ts.sortAndDeduplicateDiagnostics(diagnostics), {
    getCurrentDirectory: process.cwd, getCanonicalFileName: name => name, getNewLine: () => '\n'
  }));
  process.exit(1);
}
const stale: string[] = [];
for (const [target, code] of outputs) {
  if (existsSync(target) && readFileSync(target, 'utf8').replaceAll('\r\n', '\n') === code) continue;
  if (mode === 'build') writeFileSync(target, code);
  else stale.push(target);
}
if (stale.length) {
  console.error('Run npm run build to refresh:\n' + stale.join('\n'));
  process.exit(1);
}
console.log(`Checked ${inputs.size} TypeScript files across ${projects.length} projects.`);
if (outputs.size) console.log(`Verified ${outputs.size} generated scripts.`);
