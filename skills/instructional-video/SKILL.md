---
name: Instructional Video
description: Produce instructional / how-to / explainer videos (MP4) end to end on this machine — storyboard and script, animated HTML/CSS scenes rendered locally by html-video (headless Chromium + ffmpeg), offline English or Sinhala voiceover with Chotu-TTS, Coqui Sinhala VITS, or optional F5-TTS, scene-synced narration, local sound effects on HTML animation beats, export, platform-ready finalize and verification. Use whenever the user asks to create, plan, script, voice over, add sound effects to, or update an instructional, tutorial, explainer, onboarding, or how-to video.
---

# Instructional Video (html-video + local TTS)

**html-video** turns per-scene HTML/CSS animations into an MP4; **Chotu-TTS** is the lightweight English CPU voice, and **Coqui Sinhala VITS** is the preferred Sinhala model with built-in speakers and no reference-recording requirement. Optional **F5-TTS Sinhala** needs a reference recording and has non-commercial licensing. All produce the same scene-synced WAV track. **`scripts/sfx.py`** drops local sound effects onto HTML animation beats. The stock html-video narration uses MiniMax (paid) — **never use it** (no MiniMax voice, music or audio); inject our own WAVs.

Skill dir: `~/Desktop/instructional-video/skills/instructional-video/` (paths below are relative to it).
Everything lives under `~/Desktop/instructional-video/`:

| What | Where |
|---|---|
| html-video repo (built) | `html-video/` — CLI `node html-video/packages/cli/dist/bin.js` |
| Chotu-TTS repo + venv | `chotu-tts/`, `.venv/bin/python` |
| Sinhala VITS venv | `.venv-sinhala/bin/python` — setup in `references/sinhala-vits.md` |
| Optional Sinhala F5-TTS venv | `.venv-f5/bin/python` — setup in `references/f5-sinhala.md` |
| Templates (24 visual styles) | `html-video/templates/<id>/` |
| Sound-effect library | `sound-effect/` — user-supplied MP3s (`whoosh`, `pop-1`, `pop-7`, `swipe-2`, `swipe-3`, `multi-pop-2`), used by `scripts/sfx.py` |
| Video projects | `videos/<slug>/` (you create: `storyboard.json`, `frames/*.html`, `narration/`, `<slug>.mp4`, `.html-video/`) |

Before starting, read `references/storytelling.md` (script + storyboard rules), `references/html-video.md` (renderer rules, project internals, troubleshooting), and the relevant TTS reference (`chotu-tts.md`, `sinhala-vits.md`, or `f5-sinhala.md`).

## 0. Environment check (once per session)

```bash
D=~/Desktop/instructional-video
node --version && ffmpeg -version | head -1
ls $D/html-video/packages/cli/dist/context.js      # built?
$D/.venv/bin/python -c "import chotu_tts, onnxruntime; print('tts ok')"
```

If missing: `cd $D/html-video && pnpm install && pnpm -r build` and `pnpm exec playwright install chromium`.
Chotu setup: see `references/chotu-tts.md`. Sinhala VITS setup and Apache 2.0 attribution: see `references/sinhala-vits.md`. Optional F5-Sinhala setup, large model download, and non-commercial license requirements: see `references/f5-sinhala.md`.

## 1. Brief — ask only what is missing

Topic + what the viewer should be able to DO afterwards · audience/skill level · **language** · length (default ~60–90 s) · aspect (default mobile-first `9:16` for TikTok/Shorts/Reels; use `16:9` only when requested) · voice (default `af_heart`) · background music (default none) · sound effects (default **on** — local SFX from `sound-effect/` on the HTML animation beats, see §6b; only skip if the user asks for silent/voice-only).
Choose `--engine coqui-sinhala-vits` for Sinhala narration and `--engine chotu` for English. Sinhala VITS defaults to the `mettananda` speaker; use `--speaker` to select another bundled voice. It needs no reference recording and the model is Apache 2.0. Use F5 only when specifically requested, with a reference audio clip and its exact transcript; only use reference voices the user has rights to use. The F5 Sinhala model is CC BY-NC 4.0 and must not be used commercially. For other languages, don't use Chotu or either Sinhala-only model.

## 2. Script + storyboard

Create `~/Desktop/instructional-video/videos/<slug>/` and copy `assets/storyboard.example.json` there as `storyboard.json`; rewrite it. Schema and instructional rules: `references/storytelling.md`. In short:

- Arc: hook/problem → what you'll learn → one frame per step → common mistake (optional) → recap + next action.
- **No on-screen step counters or timelines**: never draw a progress bar, "Step 2 of 3" badge, numbered tag ("02 / 05"), chapter dots or a timeline. They eat space and read as clutter — the voiceover and kicker chips carry the sequence.
- 5–8 frames for ≤ 90 s. One action per step frame. Headline ≤ 8 words on screen; narration 15–30 words per frame (≈ 6–10 s of speech), conversational, concrete (real names, numbers, commands).
- Never read the screen text verbatim; screen = cues, voice = why/how/gotcha.
- Each frame entry: `id` (e.g. `hook`, `step_1`), `title`, `minSec`, `narration`, `html` (`frames/NN-name.html`).

## 3. Pick a visual style

```bash
HV="node ~/Desktop/instructional-video/html-video/packages/cli/dist/bin.js"
$HV search-templates --intent "step by step software tutorial" --top 5
$HV inspect-template frame-build-minimal
```

Open the template's HTML (`html-video/templates/<id>/index.html` or `source/index.html`) and reuse its palette, typography, layout and motion language to **author fresh frame HTML yourself** (templates are style references — their input schemas are empty). Good bases: `frame-build-minimal`, `frame-swiss-grid`, `frame-vignelli`, `frame-kinetic-type`, `vfx-text-cursor`, `frame-decision-tree`; `frame-data-chart-nyt`/`frame-data-rollup` for numbers; `frame-logo-outro` for end cards.
Starting points in `assets/`: `example-frame-hook.html`, `example-frame-step.html` (16:9, vw-based, no progress bars — chip → headline → cues/art with room to breathe).

### Visual direction — clean editorial, not infographic-heavy

- Default to a plain white background with near-black text, or a plain near-black background with white text. Use one or two strong accent colors to highlight important words, dates, or illustration details.
- Avoid decorative gradients, glowing effects, dense dashboards, stacks of outlined cards, excessive labels, and ornamental grids. Keep motion restrained and let the narration and illustration carry the story.
- Prefer one clear, locally supplied character illustration over several decorative widgets. Check the project-root `characters/SVG.zip` (its SVG entries are under `SVG/`) first; select a figure that fits the beat and preserve it as an SVG asset.
- For distinct points, steps, or callouts, use a small semantic Lucide SVG when it improves scanning. Keep a consistent stroke and accent color, and don't add an icon to every line or use icons as decoration.

Frame HTML rules (renderer is Playwright Chromium recording + ffmpeg, explicit duration — details in `references/html-video.md`):
- Complete `<!doctype html>…</html>`, full-bleed, `html,body{margin:0;height:100%;overflow:hidden}`, no scrollbars, nothing clipped at the target size (default 1080×1920; use `vw`/`vh`, `clamp()`).
- CSS `@keyframes` that end with `forwards`; message readable within ~1.5 s and held to the end. Time animations with per-element `animation-delay`; no `--dur`/`--progress` timers, progress bars or step counters.
- Point icons: use Lucide's static SVG icons for compact, meaningful markers. Store them in `videos/<slug>/assets/icons/` and the active `.html-video/projects/<id>/assets/icons/` folder, then reference them with a relative path that works from both frame locations (for example `../assets/icons/landmark.svg`). Keep the render offline; preserve Lucide's license notice with the assets.
- Scene illustrations: prefer the local project-root `characters/SVG.zip` pack or, when the Microillustrations MCP server (`https://mcp.microillustrations.com/mcp`) is configured and authorized, a suitable illustration from that service. Save selected illustrations locally in `assets/characters/` and the renderer project's matching assets directory; verify paths and provider terms before use. Never put MCP credentials in project files or hotlink returned assets. If the service isn't available, use the local character pack or original inline SVG artwork.
- Offline-safe: system font stack or Google Fonts `<link>` (renderer waits for fonts); inline SVG/CSS shapes/emoji instead of external images; no videos.
- Tag visible text with `data-hv-text="stable_key"`.
- Retime every animation delay to the `durationSec` that `narration.py` writes back into `storyboard.json` (next step).
- **Sound-effect beats:** as you write each animation (`animation-delay`, `--d`, keyframe start), note the start time of the few big beats the viewer should *hear* — card flip, stamp, art/table rising in, underline swipe, meter fill, card/CTA pop. You will put them in that frame's `sfx` array in `storyboard.json` (§6b), so keep a comment or list next to the CSS delays.

### Spacing & density — give every block air (the #1 thing users complain about)

Elements crammed together ("cluttered", "too tight") ruin otherwise good frames. Budget the vertical rhythm **before** authoring, and cut text/blocks rather than closing gaps:

| Gap (fraction of frame) | 16:9 (1920×1080) | 9:16 (1080×1920) |
|---|---|---|
| brand/header top | 3–4vh | 4.3vh (fixed) |
| header → chip/kicker | ≥ 3.5vh | main starts at **10.6–11vh** (≥ 85px under the brand) |
| chip → headline | 1.2–2vw | 2.4–2.6vw (`h1{margin-top}`) |
| headline (incl. underline) → artwork | 3–4vw | **≥ 5.5–6vw** (`.art{margin-top}`) |
| stacked cards/blocks | 1.8–2.5vw | **≥ 2.6–3vw** |
| inside cards: padding / row gaps | 1.6–2vw / 1vw | 2.2–2.6vw / 1.2–1.5vw |
| lowest element (9:16) | keep within safe area | above **~80–82vh** (bottom ~18–20% free for TikTok/Reels UI + captions) |

- Portrait fits only **2–3 stacked blocks** under the headline. If a fourth block would push the bottom past ~82vh, cut words or merge blocks — never shave the gaps.
- Measure, don't guess: in Playwright (`viewport 1080×1920`), after animations finish, read `getBoundingClientRect()` for header, `h1`, `.art` and each card, and check the gaps against the table before exporting. Real-time stills of the end state confirm it visually.

## 4. Voiceover (Chotu-TTS or Sinhala VITS)

```bash
D=~/Desktop/instructional-video
$D/.venv/bin/python $D/skills/instructional-video/scripts/narration.py \
  --spec $D/videos/<slug>/storyboard.json --voice af_heart
```

For Sinhala, use the isolated VITS environment. The first run downloads the Apache-2.0 model weights from Hugging Face; no reference recording is needed:

```bash
$D/.venv-sinhala/bin/python $D/skills/instructional-video/scripts/narration.py \
  --spec $D/videos/<slug>/storyboard.json --engine coqui-sinhala-vits \
  --speaker mettananda
```

(`<skill>` below = `$D/skills/instructional-video`.) It synthesizes one WAV per narrated frame (`narration/NN-<frameId>.wav`), sizes every frame `durationSec = max(minSec, 0.35 + speech + 0.55)` (rounded up to 0.1 s), writes those durations back into `storyboard.json`, writes `narration/timeline.json`, and lays all lines at their scene starts into `narration/narration.wav` — the single track html-video mixes at export. A 22-word line ≈ 8 s → frame ≈ 9 s.
Check the printed table: each `speech` must be shorter than `duration`; total ≈ the brief. Sinhala VITS speakers are listed in `references/sinhala-vits.md`; the default is `mettananda`. For English, voices: `af_heart` (default), `af_bella`, `af_nicole`, `am_fenrir`, `am_michael`, `am_adam`, `bf_emma`, `bm_lewis`. If a line is mangled, rewrite it as spoken ("forty percent", "A P I") and re-run.
For explicitly requested F5 Sinhala, use `.venv-f5` and provide an authorized reference recording plus its exact transcript; see `references/f5-sinhala.md`.
Non-English or no-TTS videos: skip this step and omit `--narration` when attaching; put the message on screen.

## 5. Build the project (storyboard + frames → html-video)

```bash
node <skill>/scripts/hv.mjs build --spec ~/Desktop/instructional-video/videos/<slug>/storyboard.json
```

Creates the project (id saved to `storyboard.json` as `project_id`), writes `content-graph.json` and every frame HTML into `<slug>/.html-video/projects/<id>/`. Output JSON lists `project_id`, `total_sec`, per-frame files.
Re-running `build` makes a **new** project — do it whenever durations or the frame list change. For HTML-only edits use:

```bash
node <skill>/scripts/hv.mjs frame --spec …/storyboard.json --node step_2 --html videos/<slug>/frames/03-step-2.html
```

## 6. Attach audio

```bash
node <skill>/scripts/hv.mjs attach --spec …/storyboard.json \
  --narration ~/Desktop/instructional-video/videos/<slug>/narration/narration.wav \
  [--music ~/Desktop/instructional-video/videos/<slug>/bgm.mp3]
```

Copies the WAVs into project assets and sets `project.soundtrack` (`narrationAssetId`, `musicAssetId`, volumes from `storyboard.audio`: `musicVolumeDb` default −20, `narrationVolumeDb` 0, optional `fadeInSec`/`fadeOutSec`). Music is optional; only use audio the user owns or that is royalty-free.

## 6b. Sound effects on HTML animation beats (default: on)

The local SFX library is `~/Desktop/instructional-video/sound-effect/` (user-supplied, royalty-free, 48 kHz stereo MP3s). `scripts/sfx.py` resolves short names to those files and mixes cues **on top of the narration** — nothing is generated online and html-video's own soundtrack never needs SFX.

```bash
python3 <skill>/scripts/sfx.py list                     # available names, lengths, default gain
python3 <skill>/scripts/sfx.py build --spec …/storyboard.json   # cues + narration → narration/sfx-track.wav, narration-sfx.wav, sfx-cues.json
```

Cues live on each frame in `storyboard.json`. `at` is **seconds after the start of that frame** — copy it from the CSS animation start (`animation-delay`, or `--d` plus the reveal's own delay). Add `gainDb` to override the category default; optional `sfx: { "gainDb": 0, "dir": "…" }` at spec level shifts all cues / points at another library.

```jsonc
"sfx": [
  { "at": 2.55, "name": "whoosh" },                 // peaks 0.2 s later → start 0.15–0.2 s BEFORE the visual
  { "at": 3.95, "name": "multi-pop-2" },            // hits at +0 and +0.10 s → lands on the visual
  { "at": 6.30, "name": "pop-1", "gainDb": -10 }
]
```

| Name (in `sound-effect/`) | Shape | Cue it for |
|---|---|---|
| `whoosh` (`whoosh-2`, 2.04 s) | swell peaks at +0.20 s, tail ~1.5 s | card flips, scene-change / big art (table, figure) rising in — place 0.15–0.2 s **before** the animation start |
| `swipe-2` (1.30 s) | peaks +0.20–0.45 s | underline swipes, wire/line draws, slow dissolves (phone fading out) — at animation start |
| `swipe-3` (1.10 s) | peaks +0.10 s, tail ~0.6 s | row slides, meter fills, short fades, a burst of icons — at animation start |
| `pop-1`, `pop-7` (0.17 s) | single hit | small elements: pills, tiles, rows, phone/card appearing, underline ticks — at animation start |
| `multi-pop-2` (0.22 s) | two hits (+0, +0.10 s) | two-beat impacts: stamp slamming in, AI-core reveal, question card, CTA button |

How to pick cues (the vertical example has 26 cues over 5 scenes, 3–7 per frame):
- Only on beats the viewer should *feel*: the flip, the stamp, the big card/table/figure/core/CTA reveal, underline swipe, meter fill, key rows. Skip individual items of an icon stagger — cover the group with one `swipe-3` or skip it.
- Never place two hits less than ~0.25 s apart; keep at least one beat free of SFX when narration is dense.
- Whooshes go *before* the visual (peak at +0.2 s); pops/multi-pops *on* it; swipes at or 0.05 s before.
- Keep default gains (SFX sit ~3–6 dB under speech): whoosh −3, swipe −5, multi-pop −5, pop −8 dB. Only nudge: soft scene-intro whoosh −6, table/CTA whoosh −4.
- Changing an animation delay later? Update the matching cue `at` and re-run `sfx.py build` (frame starts come from `narration/timeline.json`; `build` prints the absolute time of every cue).
- Frames without `sfx` are simply silent; `build` refuses only when the storyboard has no cues at all. For a fully silent video, add no cues and `sfx.py finalize` muxes `narration.wav` alone.

## 7. Export, finalize + verify (do not skip)

```bash
V=~/Desktop/instructional-video/videos/<slug>
node <skill>/scripts/hv.mjs export --spec $V/storyboard.json        # → $V/<output|slug>.mp4  (raw: AAC mono 24 kHz, moov at end)
python3 <skill>/scripts/sfx.py finalize --spec $V/storyboard.json   # platform pass + all checks → JSON report with "ok": true
```

`sfx.py finalize` replaces the exported MP4 **in place** (video stream copy — no re-encode): it muxes `narration/narration-sfx.wav` when the storyboard has cues (else `narration/narration.wav`), loudness-normalises to −14 LUFS (TP −1.5 dB), encodes AAC 192k **48 kHz stereo**, moves `moov` to the front (`+faststart`), then verifies and prints JSON. It exits non-zero and lists failed checks if anything is off.

- Require `"ok": true`: video `h264` at expected width×height, fps = storyboard `fps`, duration ≈ `total_sec` (±0.25 s); one AAC 48 kHz stereo audio stream; decode clean; `moov` before `mdat`; `mean_volume` > −40 dB; no clipping.
- `narration-sfx.wav` / `narration.wav` must exist; if audio is missing, the soundtrack did not attach — re-run step 6, export, finalize.
- **Eyeball every scene, start AND end**: extract stills from the **final** MP4 with Read — one ~1.6 s after each `start` in `narration/timeline.json` (add 0 s if no narration) and one at each frame's **held end state** (`start + duration − 0.4`). Check: clipped/overflowing text, overlap, unreadable contrast, typos, missing bullet, **no progress bar / step counter**, and **enough air between blocks** (brand→kicker, headline→art, card→card).
- **Watch for stalled frame renders**: the engine renders one MP4 per frame into `<project>/.html-video/projects/<id>/frames/NN.mp4`. If one is much smaller than its neighbours or its render took far longer, Chromium stalled mid-frame and froze the picture (typically the last frame, ~4 s of frozen animation). `sfx.py finalize` cannot see this — re-run `hv.mjs export` and re-check that frame's end still.
- Fix loop: frame HTML → `hv.mjs frame …` → `hv.mjs export …` → `sfx.py finalize …` → re-check that still. Changing narration or durations → `narration.py` → `hv.mjs build` → `attach` → `export` → `sfx.py build` (cues shift with frame starts!) → `sfx.py finalize`. Changing only cues → `sfx.py build` → `sfx.py finalize`.

## 8. Format variants (mobile-first 9:16, plus landscape/1:1 when requested)

A vertical version is the **default**: create `videos/<slug>/` with `"aspect":"9:16"` → 1080×1920. If an existing landscape cut must be preserved, make the mobile edit a separate project folder (e.g. `videos/<slug>-vertical/`); never crop landscape to portrait. Author fresh frame HTML for portrait:
- Design at 1080×1920 using `vw` (1vw = 10.8px): brand/header at `top:4.3vh`, main column at `top:10.6–11vh` with 6.4vw side margins; one column: chip → headline (`margin-top` 2.4–2.6vw, explicit `.line` blocks, 9–10.4vw font) → art (`margin-top` 5.5–6vw) → optional caption rows. Stacked cards stay ≥ 2.6vw apart; keep the lowest element above ~80–82vh (TikTok/Reels UI and captions cover the bottom). **No progress bar, step counter or timeline** at the top or bottom. 3–4 lines of headline max.
- Scale 16:9 art elements by `×2.3` when reusing them (table `33.5×21.5vw` → `78×50vw`, cards `25×29vw` → `44×50vw`, icon tiles `4.3vw` → `11–12vw`).
- Shorter script for social (~40–50 s): trim each scene to its strongest sentences, update `frames[].narration`, **delete every `frames[].durationSec`** (narration.py keeps an existing longer duration, so shortening won't shrink the frame otherwise), then re-run `narration.py` and re-time the CSS animation delays to the new durations.
- Example to copy from: `~/Desktop/instructional-video/videos/shop-pos-offline-vertical/` (5 scenes, 1080×1920, 60 s, no progress bar, current spacing — best reference). `why-2026-became-2016-vertical/` is an older portrait example whose top progress bar is the old style: copy its grid/palette only, not that bar.

**Platform-ready finalize pass** (after `hv.mjs export`, for any format) is `scripts/sfx.py finalize` from step 7 — don't hand-roll it. The raw export is H.264 High / yuv420p with **AAC mono 24 kHz**, ≈ −20.7 LUFS, and `moov` at the end; `finalize` keeps the video stream untouched and replaces the audio with the narration (or narration+SFX mix), loudness-normalised to −14 LUFS / TP −1.5 dB, **AAC 48 kHz stereo**, `+faststart`, then runs the checks. Without `finalize` (or loudnorm) speech sits around −20.7 LUFS.

## 9. Hand-off

Report: final MP4 path, duration, resolution/fps, frame count, voice used, sound effects used (cue count and the `sfx` arrays in `storyboard.json`), where `storyboard.json` / frame HTML / narration live, and how to change text (edit `frames/*.html` or `storyboard.json`). Optional interactive review: `cd html-video && node packages/cli/dist/bin.js studio --port 3071` → http://127.0.0.1:3071 (projects created by `hv.mjs` appear under the video folder's `.html-video`, so only visible in the studio when run from that folder: `cd videos/<slug> && node ../../html-video/packages/cli/dist/bin.js studio`).

## Hard rules

- After shortening narration: delete `durationSec` from the affected frames before re-running `narration.py` (it never shrinks an existing durationSec).
- **Never** draw a progress bar, "Step 2 of 3" badge, "0N / 05" tag, timeline or chapter dots in a frame — the user has explicitly rejected them. No `--dur` / `--progress` chrome.
- **Never close gaps to make content fit.** Cut words or a block instead. Minimums: headline→art ≥ 5.5vw (9:16), card-to-card ≥ 2.6vw (9:16) / 1.8vw (16:9), brand→kicker ≥ 3.5vh of clear air; measure rects in Playwright before export.
- Work only inside `~/Desktop/instructional-video/`; never create projects inside `html-video/` itself.
- Keep `storyboard.json` the single source of truth; narration text **and `sfx` cues** live there too.
- No MiniMax / paid APIs / online audio; no network at render time (voice, SFX, fonts, images all local). SFX come only from `sound-effect/` (or files the user supplies), mixed by `scripts/sfx.py`.
- `hv.mjs export` overwrites the MP4 with raw audio — `sfx.py build` (if cues/narration changed) and `sfx.py finalize` are always the **last** steps; re-run them after every re-export.
- If you move an animation's start time in a frame, update that cue's `at` in `storyboard.json` in the same edit.
- Don't claim success from a file existing: the `sfx.py finalize` JSON (`"ok": true`) + decode + still-frame check are mandatory.
- One change at a time when fixing a frame; re-export after edits (the MP4 is a snapshot, not live).
