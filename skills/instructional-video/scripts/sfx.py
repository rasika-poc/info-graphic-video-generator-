#!/usr/bin/env python3
"""
sfx.py — sound effects on HTML animation beats + platform-ready finalize pass.

The sound library lives outside the video projects:
    ~/Desktop/instructional-video/sound-effect/*.mp3   (override: --sfx-dir / $SFX_DIR)

Cues are declared per frame in storyboard.json, with `at` in seconds from the
start of that frame (match the CSS animation-delay of the element):

    "frames": [{
      "id": "hook", ...,
      "sfx": [
        { "at": 2.55, "name": "whoosh" },              // gain from category default
        { "at": 3.95, "name": "multi-pop-2", "gainDb": -6 }
      ]
    }]

Subcommands
    python3 sfx.py list
    python3 sfx.py build    --spec storyboard.json      # -> narration/sfx-track.wav + narration-sfx.wav
    python3 sfx.py finalize --spec storyboard.json      # remux mp4: video copy + mix + loudnorm + 48k stereo + faststart

`build` never changes the video and is safe to re-run. `finalize` replaces the
exported MP4 in place (call it LAST, after `hv.mjs export`; re-run it whenever
you re-export or change cues).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]                      # ~/Desktop/instructional-video
DEFAULT_SFX_DIR = ROOT / "sound-effect"
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac"}
OUT_SR = 48000
TARGET_LUFS = -14.0
TARGET_TP = -1.5

# Default cue gain (dB) by sound category — SFX sit under the voice. Override per cue
# with "gainDb", or shift the whole set with storyboard.sfx.gainDb.
CATEGORY_GAIN = {"whoosh": -3.0, "swipe": -5.0, "multi-pop": -5.0, "pop": -8.0}
GENERIC_GAIN = -6.0


def die(msg: str, code: int = 2) -> None:
    print(f"sfx.py: {msg}", file=sys.stderr)
    raise SystemExit(code)


def run(cmd: list[str], quiet: bool = True) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        if quiet:
            print("command failed:", " ".join(map(str, cmd)), file=sys.stderr)
            print(p.stderr[-3000:], file=sys.stderr)
        raise SystemExit(p.returncode or 1)
    return p


def category_for(stem: str) -> str | None:
    s = stem.lower()
    for cat in ("whoosh", "swipe", "multi-pop", "pop"):
        if cat in s:
            return cat
    return None


def default_gain(stem: str) -> float:
    return CATEGORY_GAIN.get(category_for(stem) or "", GENERIC_GAIN)


def key_for(stem: str) -> str:
    """Short human name: floraphonic-infographic-pop-1-197868 -> pop-1"""
    s = re.sub(r"^floraphonic-", "", stem.lower())
    s = re.sub(r"-\d{4,}$", "", s)
    s = re.sub(r"^(infographic|ambient-metal)-", "", s)
    return s


def probe_duration(path: Path) -> float:
    p = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)])
    return float(p.stdout.strip())


def load_library(sfx_dir: Path) -> list[dict]:
    if not sfx_dir.is_dir():
        die(f"sound-effect directory not found: {sfx_dir}")
    lib = []
    for f in sorted(sfx_dir.iterdir()):
        if f.is_file() and f.suffix.lower() in AUDIO_EXT:
            stem = f.stem
            key = key_for(stem)
            aliases = {
                stem.lower(),
                re.sub(r"^floraphonic-", "", stem.lower()),
                key,
                re.sub(r"-\d+$", "", key),       # bare category: pop, swipe, ...
            }
            lib.append({
                "file": f,
                "key": key,
                "aliases": aliases,
                "category": category_for(stem),
                "gainDb": default_gain(stem),
                "duration": probe_duration(f),
            })
    if not lib:
        die(f"no audio files ({', '.join(sorted(AUDIO_EXT))}) in {sfx_dir}")
    return lib


def resolve(name: str, lib: list[dict]) -> dict:
    q = name.strip().lower()
    if not q:
        die("cue with empty name")
    exact = [s for s in lib if q in s["aliases"] or q == s["key"]]
    if len(exact) == 1:
        return exact[0]
    pool = exact or [s for s in lib if q in s["file"].stem.lower()]
    if len(pool) == 1:
        return pool[0]
    names = ", ".join(sorted(s["key"] for s in (pool or lib)))
    die(f"cue '{name}' is {'ambiguous' if pool else 'not found'}; available: {names}")


def sfx_dir_for(args, spec: dict, spec_dir: Path) -> Path:
    if getattr(args, "sfx_dir", None):
        return Path(args.sfx_dir).expanduser().resolve()
    cfg = spec.get("sfx") or {}
    if cfg.get("dir"):
        return (spec_dir / cfg["dir"]).resolve()
    if os.environ.get("SFX_DIR"):
        return Path(os.environ["SFX_DIR"]).expanduser().resolve()
    return DEFAULT_SFX_DIR


def timeline_for(spec: dict, spec_dir: Path, total_hint: float | None = None) -> tuple[dict, float]:
    """frame id -> {start, duration}; from narration/timeline.json when present."""
    tl_path = spec_dir / "narration" / "timeline.json"
    if tl_path.is_file():
        tl = json.loads(tl_path.read_text())
        frames = {f["id"]: {"start": float(f["start"]), "duration": float(f["duration"])} for f in tl["frames"]}
        return frames, float(tl.get("total") or max(f["start"] + f["duration"] for f in frames.values()))
    frames, t = {}, 0.0
    for i, f in enumerate(spec.get("frames", [])):
        fid = f.get("id") or f"frame_{i + 1}"
        d = float(f.get("durationSec") or 0.0)
        frames[fid] = {"start": t, "duration": d}
        t += d
    return frames, t


def collect_cues(spec: dict, spec_dir: Path, lib: list[dict], total_override: float | None = None) -> tuple[list[dict], float]:
    frames_tl, total = timeline_for(spec, spec_dir)
    if total_override:
        total = total_override
    global_gain = float((spec.get("sfx") or {}).get("gainDb", 0.0))
    cues: list[dict] = []
    for i, f in enumerate(spec.get("frames", [])):
        fid = f.get("id") or f"frame_{i + 1}"
        ft = frames_tl.get(fid, {"start": 0.0, "duration": float(f.get("durationSec") or 0.0)})
        for j, c in enumerate(f.get("sfx") or []):
            if "at" not in c or "name" not in c:
                die(f"frame '{fid}' sfx[{j}] needs both 'at' (sec) and 'name'")
            snd = resolve(str(c["name"]), lib)
            at = float(c["at"])
            if at < 0:
                die(f"frame '{fid}' sfx[{j}] has negative 'at' ({at})")
            if ft["duration"] and at > ft["duration"] + 0.001:
                print(f"warning: frame '{fid}' cue '{c['name']}' at {at:.2f}s is past the frame's {ft['duration']:.1f}s", file=sys.stderr)
            g = float(c["gainDb"]) if c.get("gainDb") is not None else snd["gainDb"]
            cues.append({
                "frame": fid,
                "at": round(at, 3),
                "abs": round(ft["start"] + at, 3),
                "name": str(c["name"]),
                "key": snd["key"],
                "file": snd["file"].name,
                "path": str(snd["file"]),
                "gainDb": round(g + global_gain, 2),
                "durationSec": round(snd["duration"], 3),
                "category": snd["category"],
            })
    cues.sort(key=lambda c: c["abs"])
    for c in cues:
        if total and c["abs"] >= total:
            print(f"warning: cue '{c['name']}' at {c['abs']:.2f}s is outside the {total:.1f}s timeline (cut at export)", file=sys.stderr)
    return cues, total


# --------------------------------------------------------------------------- list
def cmd_list(args) -> int:
    lib = load_library(sfx_dir_for(args, {}, ROOT))
    print(f"sound-effect library: {sfx_dir_for(args, {}, ROOT)}")
    print(f"{'use as name':<20}{'dur':>7}{'gain*':>8}  file")
    for s in lib:
        print(f"{s['key']:<20}{s['duration']:>6.2f}s{s['gainDb']:>+7.1f}dB  {s['file'].name}")
    print("\n* default cue gain; override per cue with \"gainDb\". Any unique part of a filename also resolves.\n"
          "Categories: whoosh = flips / big reveals / scene changes; swipe = underline, row slides, meter fills, fades;\n"
          "pop = small element pops, stamps, icons; multi-pop = two-beat impact on the biggest reveal / CTA.")
    return 0


# --------------------------------------------------------------------------- build
def cmd_build(args) -> int:
    spec_path = Path(args.spec).resolve()
    spec_dir = spec_path.parent
    spec = json.loads(spec_path.read_text())
    sfx_dir = sfx_dir_for(args, spec, spec_dir)
    lib = load_library(sfx_dir)
    out_dir = Path(args.out_dir).resolve() if args.out_dir else spec_dir / "narration"
    out_dir.mkdir(parents=True, exist_ok=True)

    cues, total = collect_cues(spec, spec_dir, lib, total_override=args.total)
    if not cues:
        die("no sound-effect cues in storyboard.json — add frames[].sfx = [{at, name}, ...]")
    total = round(total, 3)

    narration = out_dir / "narration.wav"
    if not narration.is_file():
        die(f"narration track not found: {narration} (run narration.py first)")

    def graph(include_narration: bool) -> tuple[list[str], str]:
        cmd = ["ffmpeg", "-v", "error", "-y"]
        n_voice = 0
        if include_narration:
            cmd += ["-i", str(narration)]
            n_voice = 1
        for c in cues:
            cmd += ["-i", c["path"]]
        chains, labels = [], []
        if include_narration:
            chains.append("[0:a]aresample=48000,pan=stereo|c0=c0|c1=c0[vo]")
            labels.append("[vo]")
        for i, c in enumerate(cues):
            idx = n_voice + i
            ms = int(round(c["abs"] * 1000))
            gain = max(-60.0, min(24.0, c["gainDb"]))
            chains.append(
                f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,"
                f"volume={gain:.2f}dB,adelay={ms}:all=1[c{i}]"
            )
            labels.append(f"[c{i}]")
        chains.append(
            "".join(labels)
            + f"amix=inputs={len(labels)}:duration=longest:dropout_transition=0:normalize=0,"
            f"apad,atrim=end={total:.3f},alimiter=limit=0.95:level=false[aout]"
        )
        return cmd, ";".join(chains)

    # 1) cues only (audition / archive)  2) voice + cues (what finalize muxes in)
    for include, out_name in ((False, "sfx-track.wav"), (True, "narration-sfx.wav")):
        cmd, fc = graph(include)
        cmd += ["-filter_complex", fc, "-map", "[aout]", "-ar", str(OUT_SR), "-ac", "2", "-c:a", "pcm_s16le", str(out_dir / out_name)]
        run(cmd)

    (out_dir / "sfx-cues.json").write_text(json.dumps({
        "total": total,
        "sfx_dir": str(sfx_dir),
        "track": "sfx-track.wav",
        "mixed": "narration-sfx.wav",
        "cues": [{k: c[k] for k in ("frame", "at", "abs", "name", "key", "gainDb", "durationSec", "file")} for c in cues],
    }, indent=2) + "\n")

    print(f"mixed {len(cues)} cues over {total:.1f}s -> {out_dir / 'narration-sfx.wav'}")
    print(f"{'abs':>7}{'frame':>10}{'cue':>14}{'gain':>7}  sound")
    for c in cues:
        print(f"{c['abs']:>7.2f}{c['frame']:>10}{c['name']:>14}{c['gainDb']:>+6.1f}dB  {c['key']}")
    return 0


# --------------------------------------------------------------------------- finalize
def top_level_atoms(path: Path) -> list[tuple[str, int, int]]:
    atoms, off = [], 0
    size_total = path.stat().st_size
    with path.open("rb") as fh:
        while off + 8 <= size_total:
            fh.seek(off)
            hdr = fh.read(8)
            if len(hdr) < 8:
                break
            size = int.from_bytes(hdr[:4], "big")
            kind = hdr[4:8].decode("latin-1")
            if size == 1:
                ext = fh.read(8)
                size = int.from_bytes(ext, "big")
            elif size == 0:
                size = size_total - off
            if size < 8:
                break
            atoms.append((kind, off, size))
            off += size
    return atoms


def parse_volumedetect(stderr: str) -> dict:
    out = {}
    for key in ("mean_volume", "max_volume"):
        m = re.search(rf"{key}:\s*(-?[\d.]+|-inf)\s*dB", stderr)
        if m:
            out[key] = float(m.group(1)) if m.group(1) != "-inf" else None
    return out


def measure_loudness(path: Path) -> dict:
    p = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
         f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TP}:LRA=11:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    m = re.search(r"\{\s*\"input_i\".*?\}", p.stderr, re.S)
    if not m:
        return {}
    try:
        d = json.loads(m.group(0))
        return {"integrated_lufs": float(d["input_i"]), "true_peak_dbtp": float(d["input_tp"])}
    except Exception:
        return {}


def cmd_finalize(args) -> int:
    spec_path = Path(args.spec).resolve()
    spec_dir = spec_path.parent
    spec = json.loads(spec_path.read_text())
    video = Path(args.video).resolve() if args.video else (spec_dir / (spec.get("output") or f"{spec.get('slug', 'final')}.mp4"))
    if not video.is_file():
        die(f"video not found: {video} (run hv.mjs export first)")

    tl_frames, tl_total = timeline_for(spec, spec_dir)
    expected = tl_total or sum(float(f.get("durationSec") or 0) for f in spec.get("frames", []))
    expected_fps = float(spec.get("fps") or 30)

    has_cues = any(f.get("sfx") for f in spec.get("frames", []))
    mix = spec_dir / "narration" / "narration-sfx.wav"
    plain = spec_dir / "narration" / "narration.wav"
    if args.audio:
        audio = Path(args.audio).resolve()
    elif has_cues and mix.is_file():
        audio = mix
    elif plain.is_file():
        audio = plain
    else:
        die(f"no audio to mux: neither {mix} nor {plain} exists")
    if not audio.is_file():
        die(f"audio track not found: {audio}")
    if has_cues and audio == plain:
        print(f"warning: storyboard has SFX cues but {mix.name} is missing — run `sfx.py build` first; muxing voice only.", file=sys.stderr)
    if audio == mix and has_cues:
        newest = max([spec_path.stat().st_mtime] + [plain.stat().st_mtime] if plain.is_file() else [spec_path.stat().st_mtime])
        if mix.stat().st_mtime + 1 < newest:
            print(f"warning: {mix.name} is older than storyboard.json / narration.wav — re-run `sfx.py build`.", file=sys.stderr)

    tmp = video.with_name(f".{video.stem}.finalizing.mp4")
    loudnorm = f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TP}:LRA=11"
    run([
        "ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(audio),
        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
        "-af", f"{loudnorm},aresample={OUT_SR}", "-c:a", "aac", "-b:a", "192k",
        "-ar", str(OUT_SR), "-ac", "2", "-movflags", "+faststart", str(tmp),
    ])
    os.replace(tmp, video)

    # ---- verify (hard checks; never claim success from a file existing)
    probe = run(["ffprobe", "-v", "error", "-show_entries",
                 "format=duration,size,bit_rate:stream=codec_type,codec_name,profile,pix_fmt,width,height,r_frame_rate,sample_rate,channels,bit_rate",
                 "-of", "json", str(video)])
    pj = json.loads(probe.stdout)
    v = next((s for s in pj["streams"] if s.get("codec_type") == "video"), {})
    a = next((s for s in pj["streams"] if s.get("codec_type") == "audio"), {})
    fmt = pj.get("format", {})
    dur = float(fmt.get("duration") or 0)
    fps = v.get("r_frame_rate", "0/0")
    try:
        n, d = (int(x) for x in fps.split("/"))
        fps_f = n / d if d else 0.0
    except Exception:
        fps_f = 0.0

    decode = run(["ffmpeg", "-v", "error", "-i", str(video), "-f", "null", "-"])
    vol = parse_volumedetect(run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-vn", "-af", "volumedetect", "-f", "null", "-"]).stderr)
    loud = measure_loudness(video)
    atoms = top_level_atoms(video)
    order = [k for k, _, _ in atoms]
    faststart = "moov" in order and "mdat" in order and order.index("moov") < order.index("mdat")

    checks = {
        "video_h264": v.get("codec_name") == "h264",
        "audio_aac": a.get("codec_name") == "aac",
        "audio_48k_stereo": str(a.get("sample_rate")) == str(OUT_SR) and a.get("channels") == 2,
        "fps_matches": bool(expected_fps) and abs(fps_f - expected_fps) < 0.01,
        "duration_matches": (not expected) or abs(dur - expected) <= 0.25,
        "decode_ok": decode.returncode == 0,
        "faststart_moov_first": faststart,
        "audio_audible": (vol.get("mean_volume") or -99) > -40,
        "not_clipping": (vol.get("max_volume") or 0) <= -0.05,
    }
    ok = all(checks.values())
    out = {
        "ok": ok,
        "file": str(video),
        "video": {k: v.get(k) for k in ("codec_name", "profile", "width", "height", "pix_fmt", "r_frame_rate")},
        "audio": {k: a.get(k) for k in ("codec_name", "profile", "sample_rate", "channels", "bit_rate")},
        "duration_sec": round(dur, 3),
        "size_bytes": int(fmt.get("size") or video.stat().st_size),
        "audio_source": str(audio),
        "sfx_cues": len([c for f in spec.get("frames", []) for c in (f.get("sfx") or [])]),
        "levels": {**vol, **loud},
        "atom_order": order,
        "checks": checks,
    }
    print(json.dumps(out, indent=2))
    if not ok:
        print("FINALIZE CHECKS FAILED: " + ", ".join(k for k, val in checks.items() if not val), file=sys.stderr)
        return 1
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    pl = sub.add_parser("list", help="list available sound effects and their default gains")
    pl.add_argument("--sfx-dir", default=None)
    pl.set_defaults(func=cmd_list)

    pb = sub.add_parser("build", help="mix storyboard SFX cues with narration -> narration-sfx.wav")
    pb.add_argument("--spec", required=True)
    pb.add_argument("--sfx-dir", default=None)
    pb.add_argument("--out-dir", default=None)
    pb.add_argument("--total", type=float, default=None, help="override timeline total (sec)")
    pb.set_defaults(func=cmd_build)

    pf = sub.add_parser("finalize", help="remux MP4: video copy + narration/SFX mix + loudnorm + 48k stereo + faststart")
    pf.add_argument("--spec", required=True)
    pf.add_argument("--video", default=None)
    pf.add_argument("--audio", default=None)
    pf.set_defaults(func=cmd_finalize)

    args = ap.parse_args()
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        die("ffmpeg / ffprobe not on PATH")
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
