# Writing an instructional video that teaches

## Arc (use it even for a 30-second clip)

1. **Hook / problem** (1 frame, 4–6 s) — the pain or question the viewer has. Make it concrete: "Copying files one by one takes an hour."
2. **Promise / overview** (1 frame, 5–8 s) — what they will be able to do at the end, and the number of steps ("Three steps: install, configure, run.").
3. **Steps** (one frame per step, 6–12 s each) — the spine. Each frame = ONE action, shown on screen as a short imperative title + 2–4 short cues, and spoken as 1–3 sentences that add the *why* and the *gotcha*.
4. **Common mistake / tip** (optional 1 frame) — the thing that usually goes wrong.
5. **Recap + next action** (1 frame, 5–8 s) — repeat the steps as a checklist and tell them exactly what to do now.

Total: 5–8 frames for a 60 s video, 8–12 for 90–120 s. Above ~10 frames, consider splitting into parts.

## Per-frame rules

- **One idea per frame.** If the title needs "and", it is two frames.
- **On-screen text ≠ narration.** Screen: ≤ 8 words headline, ≤ 4 cues of ≤ 5 words. Voice: explains, gives an example, warns. Never put the full sentence on screen and read it verbatim.
- **Narration length** ≈ 2.5 words/sec → 15–25 words for a 6–9 s frame. Leave ~0.9 s of air per frame (the narration script adds lead 0.35 s + tail 0.55 s and sizes the frame to fit).
- **Verbs first, second person**: "Click Export", "Name the file", not "The user should now proceed to export".
- **Concrete > abstract**: real menu names, real file names, real numbers, real command lines. If the topic is software, show the command as code text on screen.
- **No walls of text.** Bullets are cues, the voice carries the explanation.
- **Continuity without counters**: keep the same grid, palette, kicker placement and corner radius across frames; vary the layout only for hook/recap. The sequence is carried by the voiceover and kicker chips — **never put "Step 2 of 4" badges, progress bars, "0N / 05" tags, chapter dots or timelines on screen** (they waste space and read as filler).
- **Visual style**: use a plain white/black background and contrasting text by default; limit accents to one or two colors. Avoid decorative gradients and dense, card-heavy infographic layouts.

## Storyboard schema (`storyboard.json`)

```jsonc
{
  "name": "How to back up a folder on Ubuntu",
  "slug": "backup-folder-ubuntu",          // default output name: <slug>.mp4
  "intent": "explainer",                   // free text description for the project
  "synopsis": "One-line summary of the video",
  "aspect": "9:16",                        // default mobile/TikTok; use 16:9 | 1:1 | 4:5 when requested
  "fps": 30,
  "template": "frame-build-minimal",       // style reference (optional, must exist in templates/)
  "voice": "af_heart",                     // Chotu-TTS voice
  "minSec": 3,                             // floor for any frame duration
  "audio": { "leadSec": 0.35, "tailSec": 0.55, "musicVolumeDb": -20, "fadeOutSec": 1.5 },
  "sfx": { "gainDb": 0 },                  // optional: dB shift for every cue (dir: alternate library)
  "output": "final.mp4",                   // optional; default <slug>.mp4 next to the storyboard
  "frames": [
    {
      "id": "hook",                        // stable node id, used in content-graph and filenames
      "kind": "text",                      // text | data | entity  (default text)
      "title": "Backups fail when you need them",  // label in graph UI
      "intent": "intro",                   // optional frameIntent hint
      "minSec": 4,
      "durationSec": 6.2,                  // written by narration.py; you may omit
      "narration": "Your laptop will die one day. Here is how to make sure your files survive it.",
      "html": "frames/01-hook.html",       // path relative to storyboard.json
      "sfx": [                             // optional; SFX on HTML animation beats (scripts/sfx.py)
        { "at": 1.35, "name": "whoosh" },              // at = sec after THIS frame starts
        { "at": 2.40, "name": "pop-7", "gainDb": -10 } // gainDb overrides the category default
      ]
    }
    // ...
  ]
}
```

- `narration.py` fills `durationSec` for every frame and `project_id` is filled by `hv.mjs build`.
- Data frames can carry `"data": {...}` and entity frames `"props": {...}`; for plain instructional frames keep `kind: "text"`.
- `leadSec` = silence before a line inside its frame; `tailSec` = air after it; both are included in the frame's computed duration.
- `frames[].sfx[]` = sound-effect cues for local files in `~/Desktop/instructional-video/sound-effect/` (see `scripts/sfx.py list`). `at` is seconds **relative to the start of that frame** — mirror the CSS `animation-delay` (whooshes 0.15–0.2 s *before* the visual, because they peak at +0.2 s; pops/swipes *at* the visual). Names: `whoosh`, `swipe-2`, `swipe-3`, `pop-1`, `pop-7`, `multi-pop-2` (anything unique in a filename resolves). `name` is required, `gainDb` optional. 3–7 cues per frame on the big beats only; omit `sfx` on frames you want silent. After editing cues run `sfx.py build` then `sfx.py finalize`; `sfx.py` never changes `durationSec`.
- Any extra keys are ignored by the scripts, so keep notes (`"notes"`, `"source"`) in the file freely.

## Quality checklist before export

- [ ] Every step frame has exactly one action verb as its headline.
- [ ] On-screen text fits with generous margins at the requested size (default mobile 1080×1920; use vw/vh units).
- [ ] No progress bar, step badge, "0N / 05" tag, timeline, chapter dots or step counter anywhere on screen.
- [ ] Air between blocks: header → kicker clear, headline → art ≥ 5.5vw (9:16) / ≥ 3vw (16:9), card-to-card ≥ 2.6vw (9:16) / ≥ 1.8vw (16:9); lowest element above the bottom safe zone (~80–82% of height in 9:16).
- [ ] Spoken script reads naturally aloud; numbers/APIs written as spoken.
- [ ] No frame depends on something said in another frame to be legible (viewers scan).
- [ ] Titles, bullets and captions share one font family and at most two accent colors.
- [ ] Contrast is strong (dark text on light or light text on dark; no low-contrast gray body text).
- [ ] Use a consistent Lucide SVG for a distinct point or step only when it aids scanning; keep icons sparse and locally bundled. Use Microillustrations MCP for scene art only when configured and authorized, then save the selected asset locally.
- [ ] Big animation beats (flip, stamp, card/table/core pop, underline swipe, meter fill, CTA) have an `sfx` cue in `storyboard.json` timed to the CSS delay; no two hits < 0.25 s apart; no SFX generated online.
- [ ] Check the project-root `characters/SVG.zip` archive first for a suitable local character illustration. Copy chosen SVGs into the video and active html-video project assets, verify relative paths in the render, and honor known license/attribution requirements. License-safe third-party icons are optional; never hotlink assets or pass off copied artwork as original.
