# html-video internals (what actually happens)

Repo: `~/Desktop/instructional-video/html-video` (nexu-io/html-video, Apache-2.0).
Default engine: **hyperframes adapter** = Playwright headless Chromium records the HTML page to webm → ffmpeg encodes H.264 mp4. Frames are concatenated, then the soundtrack is mixed in with ffmpeg. No cloud, no fees.

## Layout

| Path | What |
|---|---|
| `packages/core/src/project.ts` | `ProjectOrchestrator`: create, writeContentGraph, writeFrameHtml, addFileAsset, exportMp4, applySoundtrack |
| `packages/core/src/registry.ts` | `ProjectStore` → `<workspace>/.html-video/projects/<projectId>/project.json` |
| `packages/core/src/asset-store.ts` | assets copied to `<projectDir>/assets/<sha1><ext>`; type from extension (`.wav/.mp3` → audio) |
| `packages/core/src/types/index.ts` | `Project`, `ProjectSoundtrack`, `FrameRecord`, `UserPreferences` |
| `packages/adapter-hyperframes/src/render.ts` | Chromium recording + ffmpeg per-frame encode |
| `packages/content-graph/src/index.ts` | ContentGraph schema + `validate` + `topoSort` |
| `packages/cli/src/context.ts` | `bootstrap({cwd})` → orchestrator/projects/assets/templates (imported by `scripts/hv.mjs`) |
| `packages/cli/src/studio-server.ts` | Studio HTTP API (browser UI + optional local coding agent) |
| `templates/<id>/` | 24 templates: `template.html-video.yaml` (metadata, license, best_for), `index.html` or `source/index.html`, poster, sometimes `SKILL.md`/`example.md` |
| `packages/cli/src/bin.ts` | CLI: `doctor, list-engines, search-templates, inspect-template, project-*, studio` |

## Project folder

`<workspace>/.html-video/projects/<id>/`
- `project.json` — name, templateId, preferences (`aspect`, `resolution:{width,height}`, `fps`), frames[], assets[], soundtrack, exports[]
- `content-graph.json` — nodes (id, kind: text|data|entity, durationSec, label, frameIntent) + edges (`sequence` between consecutive)
- `frames/NN-<nodeId>.html` — our frame HTML, rewritten by `writeFrameHtml`
- `assets/<sha1>.<ext>` — copied narration/music
- `output-<timestamp>.mp4` + `output.mp4` alias; per-frame mp4s under `frames/NN.mp4`

Find the root: `bootstrap` walks up from cwd looking for `.html-video`, else `pnpm-workspace.yaml`, else `package.json`+`templates`. Templates directory falls back to `<repo>/templates` relative to `packages/cli/dist`, so running from a separate `videos/` workspace still finds all templates.

## Multi-frame export (`exportMp4`)

For each frame in topo order:
- `adapter.render({template:{id, engine:'hyperframes', sourcePath: frame.htmlPath}, config:{resolution, fps, duration: frame.durationSec, durationMode:'explicit'}})`
- renderer launches headless Chromium at viewport WxH, `recordVideo`, injects CSS that **pauses all animations until fonts are ready**, loads `file://…`, waits for fonts, unfreezes, records, ffmpeg → H.264 mp4. Explicit duration = video is cut/held (`tpad`) to exactly `durationSec`.
- `fps` defaults to **60** when `preferences.fps` is missing — set `fps` in the storyboard (usually 30) to keep renders fast.
- all frames share one engine → `concat` demuxer with `-c copy` (fast).
- then `applySoundtrack`: if `project.soundtrack` has `narrationAssetId` / `musicAssetId`, ffmpeg mixes: music at `musicVolumeDb` (default −18) with optional `afade` in/out, narration at `narrationVolumeDb` (default 0), `amix=duration=longest`, `-shortest`, `-c:v copy -c:a aac -b:a 192k`.

`ProjectSoundtrack` fields: `musicAssetId, narrationAssetId, musicVolumeDb, narrationVolumeDb, narrationText, narrationByFrame, musicPrompt, fadeInSec, fadeOutSec`.

**Narration is ONE track** — html-video never schedules per-frame audio. `narrationByFrame` is metadata for the UI. So per-scene timing must be baked into the WAV (that is what `scripts/narration.py` does with `adelay`-style placement in numpy).

**No SFX / cue system in html-video.** `soundtrack` only has `narrationAssetId` + `musicAssetId`, and the renderer only captures pixels (nothing in frame HTML plays audio; `<audio>` / Web Audio is ignored). The Studio's `generate-audio` only calls MiniMax (speech / music) — don't use it. Sound effects on HTML animation beats are done outside html-video: `scripts/sfx.py` reads `frames[].sfx` cues from `storyboard.json`, places the MP3s from `sound-effect/` at absolute times (frame start from `narration/timeline.json` + cue `at`), mixes them with `narration.wav` into `narration/narration-sfx.wav` (48 kHz stereo) using ffmpeg `adelay` + `amix normalize=0`, and `sfx.py finalize` muxes that over the exported video. Music beds, if ever used, still go through `hv.mjs attach --music`; SFX never do.

## Studio (optional, interactive)

```bash
cd ~/Desktop/instructional-video/html-video
node packages/cli/dist/bin.js studio --port 3071     # http://127.0.0.1:3071
```

- Drives a local coding agent detected on PATH (`opencode` is installed); agent emits ` ```json#content-graph ` + ` ```html#<nodeId> ` blocks that the server parses into the same graph/frames files.
- Useful endpoints (JSON):
  - `GET /api/projects`, `POST /api/projects {name, preferences}`, `GET /api/projects/:id`, `PATCH/DELETE`
  - `POST /api/projects/:id/assets` (`{kind:'file', path}` or multipart or `{kind:'text'|'data', content}`) → returns project with new asset id
  - `GET /api/projects/:id/content-graph`
  - `GET|PUT /api/projects/:id/frames/:nodeId/raw-html` (body `{html}` or text/html) — edit one frame keeping the storyboard
  - `POST /api/projects/:id/export` — blocking JSON, or SSE when `Accept: text/event-stream`
  - `POST /api/projects/:id/generate-audio` — MiniMax music + narration (needs paid key; we do NOT use it)
  - `POST /api/projects/:id/fit-durations` — re-pace frame durations from narration text length
- The studio has no endpoint to set an existing narration WAV — that is why `hv.mjs attach` writes `project.soundtrack` through the core store.

## CLI cheat-sheet

```bash
HV="node ~/Desktop/instructional-video/html-video/packages/cli/dist/bin.js"
$HV doctor
$HV list-engines
$HV search-templates --intent "step by step software tutorial" --top 5
$HV inspect-template frame-build-minimal
$HV project-list
$HV studio --port 3071
```

`--cwd <dir>` is a global option. When the CLI runs inside the repo, projects land in `<repo>/.html-video/` — avoid; run from the video workspace instead (`scripts/hv.mjs` does this via `bootstrap({cwd: workspace})`).

## Templates (24)

`frame-bold-poster, frame-bold-signal, frame-build-minimal, frame-creative-voltage, frame-data-chart-nyt, frame-data-rollup, frame-decision-tree, frame-electric-studio, frame-glitch-title, frame-kinetic-type, frame-light-leak-cinema, frame-liquid-bg-hero, frame-logo-outro, frame-nyt-graph, frame-pentagram-stat, frame-play-mode, frame-product-promo, frame-product-promo-30s, frame-swiss-grid, frame-takram-organic, frame-vignelli, frame-warm-grain, vfx-text-cursor` (+ `NOTICE.md`).

How templates are meant to be used: **as a visual style reference, not a fill-in-the-blanks form.** Every template's `inputs.schema.properties` is empty. You read its HTML (palette, fonts, layout, motion language) and write fresh per-frame HTML in that style. `frame-build-minimal`, `frame-swiss-grid`, `frame-vignelli`, `frame-kinetic-type`, `vfx-text-cursor`, `frame-decision-tree` are good bases for instructional content; `frame-data-chart-nyt` / `frame-data-rollup` for numbers; `frame-logo-outro` for the end card.
Template HTML may be a single file (`index.html`) or an entry that stitches `compositions/*.html` via `data-composition-src`. Either way, inline everything into each frame file we author.

## Frame HTML rules (what the renderer needs)

- Complete `<!doctype html><html>…</html>`; full-bleed; `html,body{margin:0;height:100%;overflow:hidden;background:…}`. No scrollbars, nothing outside the viewport.
- Sizes in `vw`/`vh` or `%` work at any resolution; fixed px values designed for 1920×1080 need scaling for 1080×1920. Use `clamp()`/vw units.
- Animations: CSS `@keyframes` (start immediately on load, so end state with `animation-fill-mode: forwards`), WAAPI, or CDN GSAP. Animations are frozen while fonts load, then released — so a `0% {opacity:0}` opening is safe.
- Key message must be readable within ~1.5 s and stay until the end. Do not loop away the content; do not rely on timers longer than `durationSec`.
- A frame's duration is fixed by the graph (`durationSec`); time animations with per-element `animation-delay`. Don't add progress bars, step counters or timelines — the frame doesn't need to show time (`--dur` / `--progress` timers are unnecessary chrome).
- Google Fonts `<link>` is fine (renderer waits for them) but offline-safe = system font stack (`system-ui, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif`; mono: `ui-monospace, "Cascadia Code", Menlo, Consolas, monospace`). If a font fails to load, text flashes/falls back.
- No hotlinked images/videos that may 404 or be slow. SVGs in the project-root `characters/SVG.zip` archive can be copied into `<video>/assets/characters/` and the active `.html-video/projects/<id>/assets/characters/` directory, then referenced from frame HTML with a project-relative URL such as `../assets/characters/Feliz.svg`. Bundle Lucide point icons similarly under each `assets/icons/` directory and include the icon library's license notice. Microillustrations MCP (`https://mcp.microillustrations.com/mcp`) is an optional illustration source when configured and authorized; save chosen outputs locally and check provider terms. Verify asset URLs from both source-frame and renderer-frame locations. Inline SVG/CSS shapes are also safe offline choices. Base64 small logos if needed.
- Tag visible text nodes with `data-hv-text="stable_key"` (studio inline-edit convention; harmless otherwise).

## Install notes (this machine, done 2026-12-29)

```bash
sudo apt-get install -y git nodejs npm ffmpeg build-essential && sudo npm install -g pnpm@9.15.0
cd ~/Desktop/instructional-video/html-video
ONNXRUNTIME_NODE_INSTALL=skip pnpm install      # without the env var, onnxruntime-node's postinstall
                                                # hangs downloading ~200 MB of GPU binaries from nuget
pnpm -r build
pnpm --filter @html-video/adapter-hyperframes exec playwright install chromium
```

`node packages/cli/dist/bin.js doctor` → node ok, ffmpeg ok, chromium ok (after the install above), hyperframes + remotion adapters ok, templates discovered. `packages/adapter-remotion` builds and the adapter registers, but native Remotion is optional and not used by this skill.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Executable doesn't exist at …/ms-playwright/chromium…` | `cd ~/Desktop/instructional-video/html-video && pnpm --filter @html-video/adapter-hyperframes exec playwright install chromium` |
| `pnpm install` stuck at `onnxruntime-node postinstall` | Ctrl-C, then `ONNXRUNTIME_NODE_INSTALL=skip pnpm install` (not needed for rendering) |
| `playwright not installed` | `pnpm install` in repo |
| `dist/context.js` missing | `cd repo && pnpm -r build` |
| `ffmpeg not found` | `sudo apt-get install -y ffmpeg` |
| Export hangs/fails on a frame | open that frame's HTML in Chromium; look for external resources that never load; remove them |
| A frame in the exported MP4 freezes partway (often the last frame) and its `<project>/frames/NN.mp4` is much smaller / rendered much longer than the others | Chromium capture stalled mid-frame (transient). Re-run `hv.mjs export`, confirm `NN.mp4` size/duration is normal, then `sfx.py finalize` and re-check that frame's end still |
| Audio missing in mp4 | `project.soundtrack.narrationAssetId` must match an asset id in `project.assets` whose `path` exists; re-run `hv.mjs attach` then `hv.mjs export` |
| Video longer/shorter than expected | durations come from `content-graph.json` nodes `durationSec`; re-run `narration.py` then `hv.mjs build` (new project) |
| Frames look tiny/wrong aspect | set `"aspect"` (and optionally `"resolution": {width,height}`) in storyboard; portrait = `9:16` |
