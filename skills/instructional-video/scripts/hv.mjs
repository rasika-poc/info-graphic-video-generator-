#!/usr/bin/env node
/**
 * hv.mjs — drive the local html-video pipeline from a storyboard.json.
 * No browser UI, no LLM in the loop: this script IS the agent's hands.
 *
 *   node hv.mjs build  --spec storyboard.json
 *   node hv.mjs frame  --spec storyboard.json --node frame_2 --html frames/02.html
 *   node hv.mjs attach --spec storyboard.json --narration narration/narration.wav [--music bgm.mp3]
 *   node hv.mjs export --spec storyboard.json [--out final.mp4]
 *   node hv.mjs list   --spec storyboard.json
 *
 * Project id is remembered in storyboard.json ("project_id"), so only `build`
 * needs to print it.
 */
import { readFile, writeFile, mkdir, copyFile } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { dirname, resolve, join, basename } from 'node:path';
import { pathToFileURL } from 'node:url';
import { homedir } from 'node:os';

const HV_REPO =
  process.env.HV_REPO ?? join(homedir(), 'Desktop', 'instructional-video', 'html-video');

const RES = {
  '16:9': { width: 1920, height: 1080 },
  '9:16': { width: 1080, height: 1920 },
  '1:1': { width: 1080, height: 1080 },
  '4:5': { width: 1080, height: 1350 },
};

function parseArgs(argv) {
  const out = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith('--')) {
      const key = a.slice(2);
      const next = argv[i + 1];
      if (next === undefined || next.startsWith('--')) out[key] = true;
      else {
        out[key] = next;
        i++;
      }
    } else out._.push(a);
  }
  return out;
}

const args = parseArgs(process.argv.slice(2));
const cmd = args._[0];
if (!cmd) {
  console.error('usage: node hv.mjs <build|frame|attach|export|list> --spec storyboard.json [...]');
  process.exit(2);
}
if (!args.spec) {
  console.error('--spec <storyboard.json> is required');
  process.exit(2);
}

const specPath = resolve(args.spec);
const specDir = dirname(specPath);
const spec = JSON.parse(await readFile(specPath, 'utf8'));
const workspace = resolve(specDir, spec.workspace ?? '.');
await mkdir(join(workspace, '.html-video'), { recursive: true });

const contextUrl = pathToFileURL(join(HV_REPO, 'packages', 'cli', 'dist', 'context.js')).href;
if (!existsSync(new URL(contextUrl))) {
  console.error(
    `html-video is not built yet: ${contextUrl} missing.\nRun: cd ${HV_REPO} && pnpm install && pnpm -r build`,
  );
  process.exit(1);
}
const { bootstrap } = await import(contextUrl);
const ctx = await bootstrap({ cwd: workspace });

const out = (obj) => console.log(JSON.stringify(obj, null, 2));
const saveSpec = () => writeFile(specPath, JSON.stringify(spec, null, 2) + '\n', 'utf8');

function resolutionFor(spec) {
  if (spec.resolution && spec.resolution.width && spec.resolution.height) return spec.resolution;
  return RES[spec.aspect ?? '16:9'] ?? RES['16:9'];
}

function nodeFor(f, i) {
  const kind = f.kind ?? (f.data !== undefined ? 'data' : 'text');
  const base = {
    id: f.id ?? `frame_${i + 1}`,
    kind,
    label: f.title ?? f.id ?? `frame_${i + 1}`,
    ...(f.intent !== undefined && { frameIntent: f.intent }),
    durationSec: Number(f.durationSec ?? 5),
  };
  if (kind === 'data') return { ...base, data: f.data ?? {} };
  if (kind === 'entity') return { ...base, props: f.props ?? {} };
  return { ...base, text: f.text ?? f.title ?? f.narration ?? base.id };
}

function graphFor(spec) {
  const nodes = spec.frames.map(nodeFor);
  const edges = nodes.slice(1).map((n, i) => ({
    from: nodes[i].id,
    to: n.id,
    kind: 'sequence',
  }));
  return {
    schemaVersion: 1,
    intent: spec.intent ?? 'explainer',
    ...(spec.synopsis !== undefined && { synopsis: spec.synopsis }),
    nodes,
    edges,
  };
}

if (cmd === 'build') {
  if (!Array.isArray(spec.frames) || spec.frames.length === 0) {
    console.error('storyboard.json has no frames[]');
    process.exit(2);
  }
  const preferences = {
    aspect: spec.aspect ?? '16:9',
    resolution: resolutionFor(spec),
    fps: Number(spec.fps ?? 30),
    ...(spec.language !== undefined && { language: spec.language }),
    ...(spec.commercial !== undefined && { commercial: spec.commercial }),
  };
  const project = await ctx.orchestrator.create({
    name: spec.name ?? 'Instructional video',
    ...(spec.intent !== undefined && { intent: spec.intent }),
    ...(spec.description !== undefined && spec.intent === undefined && { intent: spec.description }),
    preferences,
  });
  if (spec.template) await ctx.orchestrator.setTemplate(project.id, spec.template);

  const graph = graphFor(spec);
  await ctx.orchestrator.writeContentGraph(project.id, graph);

  const written = [];
  for (const f of spec.frames) {
    if (!f.html) throw new Error(`frame ${f.id}: missing "html" path in storyboard`);
    const htmlPath = resolve(specDir, f.html);
    const html = await readFile(htmlPath, 'utf8');
    if (!/<\/html>/i.test(html)) throw new Error(`frame ${f.id}: ${htmlPath} is not a complete HTML document`);
    await ctx.orchestrator.writeFrameHtml(project.id, f.id, html);
    written.push({ node: f.id, html: htmlPath, durationSec: Number(f.durationSec ?? 5) });
  }

  spec.project_id = project.id;
  await saveSpec();
  out({
    ok: true,
    project_id: project.id,
    project_dir: join(workspace, '.html-video', 'projects', project.id),
    resolution: preferences.resolution,
    fps: preferences.fps,
    total_sec: graph.nodes.reduce((s, n) => s + (n.durationSec ?? 0), 0),
    frames: written,
  });
} else if (cmd === 'frame') {
  const projectId = args.project ?? spec.project_id;
  if (!projectId) throw new Error('no project id: pass --project or run build first');
  if (!args.node || !args.html) throw new Error('frame needs --node <frame id> --html <file.html>');
  const html = await readFile(resolve(process.cwd(), String(args.html)), 'utf8');
  if (!/<\/html>/i.test(html)) throw new Error('not a complete HTML document');
  const { frame } = await ctx.orchestrator.writeFrameHtml(projectId, String(args.node), html);
  out({ ok: true, project_id: projectId, frame });
} else if (cmd === 'list') {
  const projects = await ctx.orchestrator.list();
  out({ workspace, projects: projects.map((p) => ({ id: p.id, name: p.name, status: p.status, frames: p.frames?.length ?? 0, mp4: p.lastOutputMp4Path ?? null })) });
} else if (cmd === 'attach') {
  const projectId = args.project ?? spec.project_id;
  if (!projectId) throw new Error('no project id: pass --project or run build first');
  const narrationPath = args.narration
    ? resolve(process.cwd(), String(args.narration))
    : resolve(specDir, 'narration', 'narration.wav');
  if (!existsSync(narrationPath)) throw new Error(`narration not found: ${narrationPath}`);

  // AssetStore keys files by sha1(content) — identical bytes reuse the same asset.
  const newAsset = async (file, caption) => {
    const { createHash } = await import('node:crypto');
    const id = createHash('sha1').update(await readFile(file)).digest('hex');
    const existing = (await ctx.orchestrator.load(projectId)).assets.find((a) => a.id === id);
    if (existing) return existing;
    const after = await ctx.orchestrator.addFileAsset(projectId, file, caption);
    return after.assets.find((a) => a.id === id);
  };

  const narr = await newAsset(narrationPath, 'narration (Chotu-TTS)');
  let music;
  if (args.music) {
    const musicPath = resolve(process.cwd(), String(args.music));
    if (!existsSync(musicPath)) throw new Error(`music not found: ${musicPath}`);
    music = await newAsset(musicPath, 'background music');
  }

  const project = await ctx.orchestrator.load(projectId);
  const audio = spec.audio ?? {};
  const narrationByFrame = {};
  for (const f of spec.frames) if (f.narration) narrationByFrame[f.id] = f.narration;
  const narrationText = Object.values(narrationByFrame).join(' ').trim();

  project.soundtrack = {
    ...(project.soundtrack ?? {}),
    narrationAssetId: narr.id,
    ...(narrationText && { narrationText }),
    ...(Object.keys(narrationByFrame).length > 0 && { narrationByFrame }),
    ...(music && { musicAssetId: music.id }),
    musicVolumeDb: Number(audio.musicVolumeDb ?? -20),
    narrationVolumeDb: Number(audio.narrationVolumeDb ?? 0),
    ...(audio.fadeInSec !== undefined && { fadeInSec: Number(audio.fadeInSec) }),
    ...(audio.fadeOutSec !== undefined && { fadeOutSec: Number(audio.fadeOutSec) }),
  };
  if (!music) delete project.soundtrack.musicAssetId;
  await ctx.projects.save(project);
  out({
    ok: true,
    project_id: projectId,
    narration: { asset: narr.id, file: narrationPath },
    music: music ? { asset: music.id, file: args.music } : null,
    soundtrack: project.soundtrack,
  });
} else if (cmd === 'export') {
  const projectId = args.project ?? spec.project_id;
  if (!projectId) throw new Error('no project id: pass --project or run build first');
  const defaultOut = join(specDir, spec.output ?? `${spec.slug ?? 'final'}.mp4`);
  const outputPath = args.out ? resolve(process.cwd(), String(args.out)) : defaultOut;
  let last = -1;
  const { project, outputPath: produced } = await ctx.orchestrator.exportMp4({
    projectId,
    outputPath,
    onProgress: (pct, stage) => {
      const step = Math.floor(pct / 10) * 10;
      if (step !== last) {
        last = step;
        process.stderr.write(`[export ${Math.round(pct)}%] ${stage}\n`);
      }
    },
  });
  if (resolve(produced) !== resolve(defaultOut)) await copyFile(produced, defaultOut);
  out({
    ok: true,
    project_id: projectId,
    output: resolve(produced),
    also_at: resolve(produced) !== resolve(defaultOut) ? defaultOut : undefined,
    status: project.status,
    frames: project.frames?.length ?? 0,
    soundtrack: project.soundtrack ? { narration: !!project.soundtrack.narrationAssetId, music: !!project.soundtrack.musicAssetId } : null,
  });
} else {
  console.error(`unknown command: ${cmd}`);
  process.exit(2);
}
