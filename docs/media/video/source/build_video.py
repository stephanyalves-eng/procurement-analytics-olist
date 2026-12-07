"""Render the Procurement Analytics: Olist portfolio video (1920x1080, 30 fps, H.264 + AAC).

Run from the repository root:

    python docs/media/video/source/build_video.py            # full render
    python docs/media/video/source/build_video.py --stills   # key frames only, for review

Inputs: narration.json (script); the committed exports in data/processed and dashboard/data
(the spoken figures are checked against them, and the drawn charts read them); README.md and
docs/findings.md (test counts, order count, ranking robustness); the Power BI page screenshots in
dashboard/powerbi/screenshots; assets/sa-monogram-1024.png.

Narration: for each scene, narration/scene_<id>.mp3 with its character timings is used when
present (ElevenLabs take). Otherwise a draft clip per cue is made with the Windows System.Speech
voice named by --draft-voice. Timing, subtitles and motion follow the takes.

Needs: Python 3.11+, Pillow, numpy, pandas, imageio-ffmpeg; IBM Plex Sans, IBM Plex Mono and
Newsreader installed (Windows font folders are searched).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import wave
from dataclasses import dataclass, field
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont


SRC = Path(__file__).resolve().parent
OUT = SRC.parent
ROOT = SRC.parents[3]
PROC = ROOT / "data" / "processed"
DASH = ROOT / "dashboard" / "data"
SHOTS = ROOT / "dashboard" / "powerbi" / "screenshots"
CACHE = SRC / ".cache"
NARR = SRC / "narration"
FF = imageio_ffmpeg.get_ffmpeg_exe()

W, H, FPS, SR = 1920, 1080, 30, 48000
NAME = "procurement-analytics-olist-portfolio"
PROJECT = "Procurement Analytics: Olist"
REPO = "github.com/stephanyalves-eng/procurement-analytics-olist"

# Images shown in the panel: Power BI page screenshots committed with the report (1440x810)
IMAGES = {
    "spend": SHOTS / "02_spend.jpg",
    "delivery": SHOTS / "03_delivery.jpg",
    "scorecard": SHOTS / "04_scorecard.jpg",
    "weights": SHOTS / "05_weights.jpg",
    "action": SHOTS / "06_action.jpg",
}

# SA Design System 2.0 (brief values; text, muted and grid from the design system tokens)
FOREST, SAGE, IVORY, BRONZE = "#06402B", "#8FAF9E", "#F6F3E8", "#C97A3A"
TEXT, MUTED, GRID, APPBG = "#2B2F2E", "#4F615A", "#E2DCCB", "#FBF9F4"

# timing (seconds)
LEAD, GAP, TAIL, XFADE = 0.4, 0.25, 0.45, 0.4
# narration clean-up: rumble high-pass at 80 Hz, light non-local-means denoise (removes the
# clone's mic hiss in pauses without dulling speech), loudness to -16 LUFS. The denoiser is
# ffmpeg's anlmdn (s=0.0005, p=0.002, r=0.006, m=15) reimplemented in numpy (`nlmeans`), because
# anlmdn in the bundled ffmpeg 9.0.2 crashes intermittently with heap corruption on Windows.
NLM = {"s": 0.0005, "p": 0.002, "r": 0.006, "m": 15.0}


# ----------------------------------------------------------------------------- helpers
def hexrgb(h: str | tuple) -> tuple[int, int, int]:
    if isinstance(h, tuple):
        return h  # type: ignore[return-value]
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def mix(c1: str | tuple, c2: str | tuple, a: float) -> tuple[int, int, int]:
    """Colour c1 blended over c2 with opacity a."""
    a = max(0.0, min(1.0, a))
    x, y = hexrgb(c1), hexrgb(c2)
    return tuple(round(y[i] + (x[i] - y[i]) * a) for i in range(3))  # type: ignore[return-value]


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (6 * t - 15) + 10)  # smootherstep


def fade(t: float, t0: float, dur: float = 0.45) -> float:
    return ease((t - t0) / dur)


def lerp(a: float, b: float, e: float) -> float:
    return a + (b - a) * e


def ffpipe(args: list, data: np.ndarray | None) -> bytes:
    """Run ffmpeg with mono float32 PCM on stdin (when data is given) or stdout (when not)."""
    cmd = [FF, "-y", "-hide_banner", "-loglevel", "error"]
    if data is not None:
        cmd += ["-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", *map(str, args)]
        stdin = data.astype(np.float32).tobytes()
    else:
        cmd += [*map(str, args), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
        stdin = None
    return subprocess.run(cmd, input=stdin, capture_output=True, check=True).stdout


def nlmeans(
    x: np.ndarray,
    s: float = NLM["s"],
    p: float = NLM["p"],
    r: float = NLM["r"],
    m: float = NLM["m"],
) -> np.ndarray:
    """Audio non-local means, as ffmpeg's anlmdn computes it (libavfilter/af_anlmdn.c).

    Each sample becomes a weighted mean of the samples within +/- r seconds whose surrounding
    patch (+/- p seconds) is similar: weight exp(-ssd * sw), sw = 65536 / (4K + 2) / sqrt(s),
    dropped when ssd * sw >= m. Checked against anlmdn's own output on the FlowForge narration:
    correlation 0.99999, residual -52 dB, same pause noise (anlmdn adds an 8 ms delay, this
    does not).
    """
    k, srch = round(p * SR), round(r * SR)
    sw = (65536.0 / (4 * k + 2)) / math.sqrt(s)
    pad = k + srch
    xp = np.concatenate([np.zeros(pad), x.astype(np.float64), np.zeros(pad)])
    n = len(xp)
    num, den = xp.copy(), np.ones(n)
    for d in range(1, srch + 1):
        c = np.concatenate([[0.0], np.cumsum((xp[: n - d] - xp[d:]) ** 2)])
        i = np.arange(k, n - d - k)
        w = np.zeros(n - d)
        ssd = (c[i + k + 1] - c[i - k]) * sw
        w[k : n - d - k] = np.where(ssd < m, np.exp(-np.minimum(ssd, m)), 0.0)
        num[: n - d] += w * xp[d:]
        den[: n - d] += w
        num[d:] += w * xp[: n - d]
        den[d:] += w
    return (num / den)[pad : pad + len(x)].astype(np.float32)


def ffrun(*args: object) -> None:
    subprocess.run([FF, "-y", "-hide_banner", "-loglevel", "error", *map(str, args)], check=True)


_FONT_DIRS = [
    Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts",
    Path("C:/Windows/Fonts"),
    Path.home() / ".fonts",
    Path("/usr/share/fonts"),
    Path("/Library/Fonts"),
]
_font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(file: str, size: int) -> ImageFont.FreeTypeFont:
    key = (file, size)
    if key not in _font_cache:
        for d in _FONT_DIRS:
            hits = list(d.rglob(file)) if d.is_dir() else []
            if hits:
                _font_cache[key] = ImageFont.truetype(str(hits[0]), size)
                break
        else:
            sys.exit(f"Font {file} not found; install IBM Plex Sans/Mono and Newsreader.")
    return _font_cache[key]


def serif(s: int) -> ImageFont.FreeTypeFont:
    return font("Newsreader-Medium.ttf", s)


def serif_i(s: int) -> ImageFont.FreeTypeFont:
    return font("Newsreader-Italic.ttf", s)


def sans(s: int) -> ImageFont.FreeTypeFont:
    return font("IBMPlexSans-Regular.ttf", s)


def sans_m(s: int) -> ImageFont.FreeTypeFont:
    return font("IBMPlexSans-Medium.ttf", s)


def sans_sb(s: int) -> ImageFont.FreeTypeFont:
    return font("IBMPlexSans-SemiBold.ttf", s)


def mono(s: int) -> ImageFont.FreeTypeFont:
    return font("IBMPlexMono-Regular.ttf", s)


def mono_m(s: int) -> ImageFont.FreeTypeFont:
    return font("IBMPlexMono-Medium.ttf", s)


def wrap(text: str, f: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        trial = f"{cur} {w}".strip()
        if f.getlength(trial) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def tracked(d: ImageDraw.ImageDraw, xy, text, f, fill, track=0.12, anchor="l"):
    """Letter-spaced text (mono kickers). anchor: l, m or r on the x axis; y is the top."""
    x, y = xy
    total = sum(f.getlength(c) for c in text) + track * f.size * (len(text) - 1)
    x = x - total / 2 if anchor == "m" else x - total if anchor == "r" else x
    for c in text:
        d.text((x, y), c, font=f, fill=fill)
        x += f.getlength(c) + track * f.size
    return total



# ----------------------------------------------------------------------------- data
@dataclass
class Facts:
    sellers: pd.DataFrame  # scorecard_sellers.csv: every seller, eligibility, score, priority
    weights: pd.Series  # scorecard weights by metric (scorecard_parameters.csv)
    params: pd.Series  # tier cuts, shrinkage, minimum orders
    cats: pd.DataFrame  # category_concentration.csv with spend share
    delay: pd.DataFrame  # delay_matrix.csv: customer outcome by seller dispatch outcome
    pareto: pd.DataFrame  # pareto.csv: cumulative spend share by share of sellers
    orders: int  # valid orders in the window (README)
    tests: tuple[int, int]  # pytest checks: staging, marts (README)
    spearman: tuple[float, float]  # rank correlation vs alternative weightings (findings.md)
    readme: str

    @property
    def active(self) -> pd.DataFrame:
        return self.sellers[self.sellers.spend_brl > 0]

    @property
    def eligible(self) -> pd.DataFrame:
        return self.sellers[self.sellers.eligible]

    @property
    def priority(self) -> pd.DataFrame:
        e = self.eligible
        return e[e.priority]

    @property
    def pareto80(self) -> int:
        s = self.active.spend_brl.sort_values(ascending=False)
        return int((s.cumsum() / s.sum() < 0.8).sum() + 1)

    @property
    def single_source(self) -> pd.DataFrame:
        c = self.cats
        return c[(c.share >= 0.01) & c.single_source_risk]

    def late_on_time(self) -> float:
        d = self.delay
        return float(
            d[(d.seller_dispatch == "Seller late") & (d.outcome == "Delivered on time")].share.iloc[0]
        )


def load_facts() -> Facts:
    sellers = pd.read_csv(PROC / "scorecard_sellers.csv")
    par = pd.read_csv(PROC / "scorecard_parameters.csv").set_index("metric").weight
    wkeys = [
        "dispatch_on_time", "review_bayes", "freight_ratio", "lead_p90", "cancel",
        "negative_reviews",
    ]
    cats = pd.read_csv(PROC / "category_concentration.csv")
    cats["share"] = cats.spend_brl / cats.spend_brl.sum()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    findings = (ROOT / "docs" / "findings.md").read_text(encoding="utf-8")
    orders = re.search(r"20 months, ([\d,]+) orders", readme)
    tests = re.findall(r"`tests/test_(?:staging|marts)\.py` \((\d+) tests\)", readme)
    sp = re.search(r"Spearman is (0\.\d+) to (0\.\d+)", findings)
    if not (orders and len(tests) == 2 and sp):
        sys.exit("README.md / findings.md: order count, test counts or Spearman range not found.")
    return Facts(
        sellers=sellers,
        weights=par[wkeys],
        params=par.drop(wkeys),
        cats=cats,
        delay=pd.read_csv(DASH / "delay_matrix.csv"),
        pareto=pd.read_csv(DASH / "pareto.csv"),
        orders=int(orders[1].replace(",", "")),
        tests=(int(tests[0]), int(tests[1])),
        spearman=(float(sp[1]), float(sp[2])),
        readme=readme,
    )


def check_narration(f: Facts) -> None:
    """The narration states these figures in words; stop if the data no longer supports them."""
    e, p = f.eligible, f.priority
    ss = f.single_source
    checks = {
        "about three thousand sellers (3,029 with spend in the window)": len(f.active) == 3029,
        "ninety-nine thousand orders (README, 99,092)": round(f.orders / 1000) == 99,
        "thirty-eight tests (20 staging + 18 marts)": sum(f.tests) == 38,
        "a Power BI report (public link in README)": "app.powerbi.com/view?r=" in f.readme,
        "eighteen percent of sellers hold eighty percent of spend (537 of 3,029)": f.pareto80 == 537
        and round(f.pareto80 / len(f.active) * 100) == 18,
        "two single-source categories, under four percent of spend": sorted(ss.category)
        == ["computers", "office_furniture"]
        and 0.03 < ss.share.sum() < 0.04,
        "seventy-nine percent of late dispatches arrived on time": round(f.late_on_time() * 100)
        == 79,
        "six weighted metrics (weights sum to 100%)": len(f.weights) == 6
        and abs(f.weights.sum() - 1) < 1e-9,
        "six hundred thirty-three sellers scored": len(e) == 633,
        "77.1% of spend covered (on screen)": round(
            e.spend_brl.sum() / f.active.spend_brl.sum() * 100, 1
        )
        == 77.1,
        "ranking holds under alternative weights (Spearman >= 0.9)": min(f.spearman) >= 0.9,
        "sixty priority sellers": len(p) == 60,
        "14.7% of scored spend (on screen)": round(p.spend_brl.sum() / e.spend_brl.sum() * 100, 1)
        == 14.7,
        "gap is reliability: dispatch is the main gap for most priority sellers": (
            p.main_driver == "dispatch_on_time"
        ).mean()
        >= 0.5,
        "not cost: priority freight ratio below all scored sellers (median)": p.freight_ratio.median()
        < e.freight_ratio.median(),
        "a median of seventy-eight percent dispatched on time": round(
            p.dispatch_on_time_rate.median() * 100
        )
        == 78,
        "against ninety-five for all scored sellers": round(e.dispatch_on_time_rate.median() * 100)
        == 95,
    }
    bad = [k for k, ok in checks.items() if not ok]
    if bad:
        sys.exit(f"Narration no longer matches the data: {bad}")
    print(f"narration figures verified against the data ({len(checks)} checks)")


# ----------------------------------------------------------------------------- audio
def draft_tts(text: str, voice: str, rate: int) -> Path:
    key = hashlib.sha1(f"{voice}|{rate}|{text}".encode()).hexdigest()[:16]
    out = CACHE / f"tts_{key}.wav"
    if out.exists():
        return out
    CACHE.mkdir(exist_ok=True)
    txt = CACHE / f"tts_{key}.txt"
    txt.write_text(text, encoding="utf-8")
    ps = (
        "Add-Type -AssemblyName System.Speech;"
        "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        f"$s.SelectVoice('{voice}');$s.Rate={rate};"
        f"$s.SetOutputToWaveFile('{out}');"
        f"$s.Speak([IO.File]::ReadAllText('{txt}'));$s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    return out


def decode(path: Path) -> np.ndarray:
    """Decode any audio file to 48 kHz mono float32 (cached)."""
    key = hashlib.sha1(f"{path}|{path.stat().st_mtime_ns}".encode()).hexdigest()[:16]
    wav = CACHE / f"pcm_{key}.wav"
    if not wav.exists():
        CACHE.mkdir(exist_ok=True)
        ffrun("-i", path, "-ac", 1, "-ar", SR, "-sample_fmt", "s16", wav)
    with wave.open(str(wav)) as w:
        return (
            np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        )


def edge_fades(a: np.ndarray, ms: float = 25) -> np.ndarray:
    """Short raised-cosine fades so no clip starts or stops on a non-zero sample."""
    n = min(int(SR * ms / 1000), len(a) // 2)
    if n:
        r = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n, dtype=np.float32))
        a = a.copy()
        a[:n] *= r
        a[-n:] *= r[::-1]
    return a


def trim_quiet(a: np.ndarray, thr_db: float = -50, pad: float = 0.12) -> np.ndarray:
    """Trim leading/trailing silence with a low threshold and a generous pad (draft clips)."""
    loud = np.flatnonzero(np.abs(a) > 10 ** (thr_db / 20))
    if len(loud):
        p = int(pad * SR)
        a = a[max(0, loud[0] - p) : loud[-1] + p]
    return edge_fades(a)


@dataclass
class Cue:
    id: str
    text: str
    caption: str
    start: float = 0.0
    end: float = 0.0
    show_end: float = 0.0  # subtitle end: 0.15 s after speech, never past the next cue


@dataclass
class Scene:
    id: str
    cues: list[Cue]
    start: float = 0.0
    end: float = 0.0
    segments: list[tuple[float, np.ndarray]] = field(default_factory=list)
    words: list[tuple[str, float]] = field(default_factory=list)  # (word, absolute start)

    def c(self, i: int) -> float:
        """Start time of the scene's i-th cue, relative to the scene."""
        return self.cues[i].start - self.start

    def w(self, word: str, n: int = 0) -> float:
        """Start of the n-th spoken word beginning with `word`, relative to the scene."""
        hits = [t for w, t in self.words if w.lower().startswith(word.lower())]
        if len(hits) <= n:
            sys.exit(f"Scene {self.id}: no word {word!r} (#{n}) in the narration.")
        return hits[n] - self.start


def scene_text(scene: dict) -> str:
    return " ".join(c["text"] for c in scene["cues"])


def recorded_label() -> str:
    meta = NARR / "voice.json"
    if meta.exists():
        m = json.loads(meta.read_text(encoding="utf-8"))
        return f"{m['provider']} voice '{m['voice']}' ({m['model_id']}, one take per scene)"
    return "recorded takes"


def elevenlabs_takes(
    voice_name: str, model: str, stability: float, similarity: float, speed: float
) -> None:
    """Write narration/scene_<id>.mp3 and its character timings for scenes that have no take yet.

    One continuous take per scene keeps the prosody natural; the character timestamps place the
    subtitles. The API key is read from ELEVENLABS_API_KEY and never stored. Delete a scene's
    .mp3 and .json to regenerate it.
    """
    import base64
    import urllib.error
    import urllib.request

    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        sys.exit("Set ELEVENLABS_API_KEY in this shell to generate ElevenLabs narration.")
    hdr = {
        "xi-api-key": key,
        "Content-Type": "application/json",
        "User-Agent": "portfolio-video/1.0",
    }

    def call(req):
        try:
            with urllib.request.urlopen(req) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            sys.exit(
                f"ElevenLabs {e.code} on {req.full_url.split('?')[0]}: "
                f"{e.read().decode(errors='replace')[:500]}"
            )

    voices = json.loads(
        call(urllib.request.Request("https://api.elevenlabs.io/v1/voices", headers=hdr))
    )["voices"]
    match = [v for v in voices if v["name"].strip().lower() == voice_name.strip().lower()]
    if not match:
        sys.exit(f"Voice {voice_name!r} not found. Voices: {[v['name'] for v in voices]}")
    vid = match[0]["voice_id"]
    scenes = json.loads((SRC / "narration.json").read_text(encoding="utf-8"))["scenes"]
    texts = [scene_text(sc) for sc in scenes]
    NARR.mkdir(exist_ok=True)
    settings = {
        "stability": stability,
        "similarity_boost": similarity,
        "style": 0.0,
        "use_speaker_boost": False,
        "speed": speed,
    }
    for i, sc in enumerate(scenes):
        mp3, js = NARR / f"scene_{sc['id']}.mp3", NARR / f"scene_{sc['id']}.json"
        if mp3.exists() and js.exists():
            continue
        body = {
            "text": texts[i],
            "model_id": model,
            "voice_settings": settings,
            "previous_text": texts[i - 1] if i else None,
            "next_text": texts[i + 1] if i + 1 < len(texts) else None,
        }
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{vid}/with-timestamps?output_format=mp3_44100_128"
        res = json.loads(
            call(
                urllib.request.Request(
                    url, data=json.dumps(body).encode(), headers=hdr, method="POST"
                )
            )
        )
        mp3.write_bytes(base64.b64decode(res["audio_base64"]))
        js.write_text(
            json.dumps({"text": texts[i], "alignment": res["alignment"]}), encoding="utf-8"
        )
        print(f"  ElevenLabs take for scene {sc['id']} written")
    (NARR / "voice.json").write_text(
        json.dumps(
            {
                "provider": "ElevenLabs",
                "voice": voice_name,
                "model_id": model,
                **settings,
                "takes": "one per scene, with character timestamps",
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def build_timeline(voice: str, rate: int) -> tuple[list[Scene], float, str]:
    spec = json.loads((SRC / "narration.json").read_text(encoding="utf-8"))
    scenes, t, sources = [], 0.0, set()
    for s in spec["scenes"]:
        cues = [Cue(c["id"], c["text"], c.get("caption", c["text"])) for c in s["cues"]]
        sc = Scene(s["id"], cues, start=t)
        t += LEAD
        mp3, js = NARR / f"scene_{s['id']}.mp3", NARR / f"scene_{s['id']}.json"
        if mp3.exists() and js.exists():
            sources.add(recorded_label())
            al = json.loads(js.read_text(encoding="utf-8"))
            text, st, en = (
                al["text"],
                al["alignment"]["character_start_times_seconds"],
                al["alignment"]["character_end_times_seconds"],
            )
            if text != scene_text(s):
                sys.exit(
                    f"Scene {s['id']}: narration.json changed; "
                    f"delete {mp3.name} and {js.name} to regenerate."
                )
            audio = decode(mp3)
            t0 = max(0.0, st[0] - 0.15)
            t1 = min(len(audio) / SR, en[-1] + 0.35)
            seg = edge_fades(audio[int(t0 * SR) : int(t1 * SR)], 30)
            pos = 0
            for cue, c in zip(cues, s["cues"], strict=True):
                i = text.index(c["text"], pos)
                j = i + len(c["text"]) - 1
                pos = j + 1
                cue.start, cue.end = t + st[i] - t0, t + en[j] - t0
            for m in re.finditer(r"[\w$'-]+", text):
                sc.words.append((m[0], t + st[m.start()] - t0))
            sc.segments.append((t, seg))
            t += len(seg) / SR
        else:
            for cue, c in zip(cues, s["cues"], strict=True):
                rec = next(
                    (p for e in ("wav", "mp3", "m4a") if (p := NARR / f"{c['id']}.{e}").exists()),
                    None,
                )
                sources.add("recorded clips" if rec else f"draft ({voice})")
                seg = trim_quiet(decode(rec or draft_tts(c["text"], voice, rate)))
                cue.start, cue.end = t + 0.1, t + len(seg) / SR - 0.1
                for m in re.finditer(r"[\w$'-]+", c["text"]):
                    k = m.start() / max(1, len(c["text"]))
                    sc.words.append((m[0], cue.start + k * (cue.end - cue.start)))
                sc.segments.append((t, seg))
                t += len(seg) / SR + GAP
            t -= GAP
        t += TAIL + float(s.get("hold", 0))
        sc.end = t
        scenes.append(sc)
    allc = [c for sc in scenes for c in sc.cues]
    for c, nxt in zip(allc, [*allc[1:], None], strict=True):
        c.show_end = c.end + 0.15 if nxt is None else min(c.end + 0.15, nxt.start - 0.04)
    return scenes, t, " + ".join(sorted(sources))


def write_narration(scenes: list[Scene], total: float) -> Path:
    buf = np.zeros(int(math.ceil(total * SR)) + SR, dtype=np.float32)
    for s in scenes:
        for t, seg in s.segments:
            i = int(round(t * SR))
            buf[i : i + len(seg)] += seg
    pcm = (np.clip(buf[: int(total * SR)], -1, 1) * 32767).astype(np.int16)
    out = CACHE / "narration_raw.wav"
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    clean = CACHE / "narration.wav"
    hp = ffpipe(["-i", out, "-af", "highpass=f=80"], None)
    den = nlmeans(np.frombuffer(hp, np.float32))
    ffpipe(["-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", SR, "-c:a", "pcm_s16le", clean], den)
    return clean


def ts(t: float, sep: str) -> str:
    ms = round(t * 1000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02}{sep}{ms:03}"


def write_subtitles(scenes: list[Scene]) -> None:
    """SRT and VTT: at most two lines of about 46 characters; longer cues are split in time."""
    import textwrap

    srt, vtt, n = [], ["WEBVTT", ""], 0
    for c in (c for s in scenes for c in s.cues):
        lines = textwrap.wrap(c.caption, 46)
        chunks = [lines[i : i + 2] for i in range(0, len(lines), 2)]
        total = sum(len(" ".join(ch)) for ch in chunks)
        t0, span = c.start, c.show_end - c.start
        for ch in chunks:
            t1 = t0 + span * len(" ".join(ch)) / total
            n += 1
            srt += [str(n), f"{ts(t0, ',')} --> {ts(t1, ',')}", *ch, ""]
            vtt += [f"{ts(t0, '.')} --> {ts(t1, '.')}", *ch, ""]
            t0 = t1
    (OUT / f"{NAME}.en.srt").write_text("\n".join(srt), encoding="utf-8")
    (OUT / f"{NAME}.en.vtt").write_text("\n".join(vtt), encoding="utf-8")



# ----------------------------------------------------------------------------- visuals
_img_cache: dict[str, Image.Image] = {}
PAD = 600


def source(name: str) -> Image.Image:
    """A dashboard screenshot, padded with its own edge colour so the camera can leave its edges."""
    if name not in _img_cache:
        im = Image.open(IMAGES[name]).convert("RGB")
        bg = Image.new(
            "RGB", (im.width + 2 * PAD, im.height + 2 * PAD), im.getpixel((4, im.height - 4))
        )
        bg.paste(im, (PAD, PAD))
        _img_cache[name] = bg
    return _img_cache[name]


LOGO = Image.open(SRC / "assets" / "sa-monogram-1024.png").convert("RGBA")
LOGO = LOGO.crop(LOGO.getbbox())
_logo_cache: dict[int, Image.Image] = {}


def logo(h: int) -> Image.Image:
    if h not in _logo_cache:
        _logo_cache[h] = LOGO.resize((round(LOGO.width * h / LOGO.height), h), Image.LANCZOS)
    return _logo_cache[h]


# panel (image viewport) geometry: 16:9, like the 1440x810 screenshots
PX, PY, PW, PH = 688, 190, 1136, 639
LX, LW = 96, 520  # left text column
FULL = None  # set below: the whole screenshot


@dataclass
class Cam:
    cx: float
    cy: float
    w: float


FULL = Cam(720, 405, 1440)


def cam_at(a: Cam, b: Cam, e: float) -> Cam:
    return Cam(lerp(a.cx, b.cx, e), lerp(a.cy, b.cy, e), lerp(a.w, b.w, e))


def cam_path(t: float, keys: list[tuple[float, Cam]], dur: float = 1.2) -> Cam:
    """Eased moves: keys are (start time, camera); each move lasts `dur` seconds."""
    cam = keys[0][1]
    for t0, nxt in keys[1:]:
        cam = cam_at(cam, nxt, ease((t - t0) / dur))
    return cam


def panel_view(name: str, cam: Cam, hl: list[tuple[tuple, float]]) -> Image.Image:
    """Image viewport with highlight boxes given in source pixels and opacity."""
    src = source(name)
    h = cam.w * PH / PW
    x0, y0 = cam.cx - cam.w / 2 + PAD, cam.cy - h / 2 + PAD
    view = src.resize((PW, PH), Image.BICUBIC, box=(x0, y0, x0 + cam.w, y0 + h))
    if any(a > 0 for _, a in hl):
        ov = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        k = PW / cam.w
        for (bx0, by0, bx1, by1), a in hl:
            if a <= 0:
                continue
            r = [(bx0 + PAD - x0) * k - 6, (by0 + PAD - y0) * k - 6]
            r += [(bx1 + PAD - x0) * k + 6, (by1 + PAD - y0) * k + 6]
            od.rounded_rectangle(r, radius=10, outline=(*hexrgb(BRONZE), round(255 * a)), width=5)
        view = Image.alpha_composite(view.convert("RGBA"), ov).convert("RGB")
    return view


def put_panel(img: Image.Image, view: Image.Image, label: str) -> None:
    img.paste(view, (PX, PY))
    d = ImageDraw.Draw(img)
    d.rectangle((PX - 1, PY - 1, PX + PW, PY + PH), outline=GRID, width=1)
    d.text((PX + PW, PY + PH + 12), label, font=mono(15), fill=MUTED, anchor="ra")


def chrome(img: Image.Image, d: ImageDraw.ImageDraw) -> None:
    lg = logo(46)
    img.paste(lg, (LX, 52), lg)
    x = LX + lg.width + 18
    d.text((x, 50), PROJECT, font=sans_sb(23), fill=FOREST)
    tracked(d, (x, 82), "SIGNAL & STRUCTURE", mono(15), MUTED, 0.18)
    label, f = "PUBLIC DATA  ·  OLIST, KAGGLE", mono_m(16)
    wch = f.getlength(label) + 0.16 * 16 * (len(label) - 1) + 40
    d.rounded_rectangle((W - 96 - wch, 56, W - 96, 92), radius=18, outline=FOREST, width=2)
    tracked(d, (W - 96 - wch / 2, 64), label, f, FOREST, 0.16, anchor="m")


def kicker(d, t, t0, num, label, y=210):
    a = fade(t, t0)
    tracked(d, (LX, y), f"{num}  {label}", mono_m(18), mix(BRONZE, IVORY, a), 0.2)


def text_block(d, t, t0, xy, text, f, color, width, lh=1.22, rise=14):
    a = fade(t, t0, 0.5)
    if a <= 0:
        return xy[1]
    x, y = xy
    y += (1 - a) * rise
    for line in wrap(text, f, width):
        d.text((x, y), line, font=f, fill=mix(color, IVORY, a))
        y += f.size * lh
    return y


def stat(d, t, t0, x, y, value, label, color=FOREST, size=64, width=LW):
    a = fade(t, t0, 0.5)
    if a <= 0:
        return
    y += (1 - a) * 12
    d.text((x, y), value, font=serif(size), fill=mix(color, IVORY, a))
    yy = y + size * 1.08
    for line in wrap(label, sans(21), width):
        d.text((x, yy), line, font=sans(21), fill=mix(MUTED, IVORY, a))
        yy += 28


def caption(d: ImageDraw.ImageDraw, scenes: list[Scene], T: float) -> None:
    for s in scenes:
        for c in s.cues:
            if c.start - 0.05 <= T <= c.show_end:
                a = min(fade(T, c.start - 0.05, 0.12), 1 - fade(T, c.show_end - 0.12, 0.12))
                f = sans_m(36)
                lines = wrap(c.caption, f, 1500)
                y = 1012 - len(lines) * 46
                for ln in lines:
                    d.text((W / 2, y), ln, font=f, fill=mix(FOREST, IVORY, a), anchor="ma")
                    y += 46
                return


def card(d, box, a: float) -> None:
    d.rectangle(box, fill=mix(APPBG, IVORY, a), outline=mix(GRID, IVORY, a))


def pct(v: float, nd: int = 1) -> str:
    return f"{v * 100:.{nd}f}%"


# ----------------------------------------------------------------------------- scenes
def lens_card(d, f: Facts, s: Scene, t) -> None:
    """How the marketplace is read as a supply base (README, Context and framing)."""
    a0 = fade(t, s.w("Brazilian") - 0.2, 0.55)
    if a0 <= 0:
        return
    y0 = PY + (1 - a0) * 18
    card(d, (PX, y0, PX + PW, y0 + PH), a0)
    x0, x1 = PX + 48, PX + 470
    tracked(d, (x0, y0 + 40), "IN THE DATA", mono_m(16), mix(MUTED, APPBG, a0), 0.18)
    tracked(d, (x1, y0 + 40), "READ AS", mono_m(16), mix(MUTED, APPBG, a0), 0.18)
    spend = f.active.spend_brl.sum()
    rows = [
        ("Olist, the marketplace", "The buying organization"),
        (f"{len(f.active):,} sellers with sales", "The supplier base"),
        (f"Item price, BRL {spend / 1e6:.1f}M", "Spend"),
        ("Seller shipping limit", "Delivery commitment"),
        ("Customer review score", "Perceived quality"),
    ]
    t1 = s.w("three")
    step = (s.w("first") - t1) / len(rows)
    for i, (l, r) in enumerate(rows):
        a = fade(t, t1 + i * step, 0.45) * a0
        if a <= 0:
            continue
        y = y0 + 92 + i * 86
        d.line((x0, y, PX + PW - 48, y), fill=mix(GRID, APPBG, a), width=1)
        d.text((x0, y + 24), l, font=sans(27), fill=mix(TEXT, APPBG, a))
        ay, ac = y + 43, mix(BRONZE, APPBG, a)
        d.line((x1 - 64, ay, x1 - 26, ay), fill=ac, width=3)
        d.polygon([(x1 - 22, ay), (x1 - 34, ay - 7), (x1 - 34, ay + 7)], fill=ac)
        d.text((x1, y + 20), r, font=serif(34), fill=mix(FOREST, APPBG, a))
    a = fade(t, s.w("first") - 0.3, 0.5) * a0
    if a > 0:
        yy = y0 + PH - 96
        for ln in wrap(
            "Sellers are not contracted suppliers: there are no purchase orders or negotiated "
            "prices. The method transfers; the context is an adaptation.",
            sans(21),
            PW - 96,
        ):
            d.text((x0, yy), ln, font=sans(21), fill=mix(MUTED, APPBG, a))
            yy += 30


def sc_problem(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "01", "THE QUESTION")
    y = text_block(d, t, s.c(1) - 0.3, (LX, 262), "Which suppliers", serif(60), FOREST, 900, 1.1)
    y = text_block(d, t, s.c(1) - 0.2, (LX, y), "deserve action", serif(60), FOREST, 900, 1.1)
    text_block(d, t, s.c(1) + 0.1, (LX, y), "first?", serif_i(60), BRONZE, 900, 1.1)
    text_block(
        d, t, 0.4, (LX, 560),
        "A Brazilian e-commerce marketplace, read through a procurement lens: spend "
        "concentration, supplier performance, a scorecard and a shortlist for action.",
        sans(23), MUTED, LW, 1.4,
    )
    lens_card(d, f, s, t)


METHOD = [
    (
        "01  SOURCE",
        "Public Olist dataset",
        "Brazilian E-Commerce Public Dataset by Olist on Kaggle, CC BY-NC-SA 4.0. Nine tables; "
        "a SHA-256 manifest records every source file.",
    ),
    (
        "02  TRANSFORM",
        "SQL in three layers",
        "DuckDB raw, staging and marts. Rates per seller-order; exclusions per metric; data "
        "issues flagged, never silently dropped.",
    ),
    (
        "03  TEST & REPORT",
        "Tested, then reported",
        "pytest on grain, spend reconciled to the cent and rates in range. A seven-page Power "
        "BI report, checked against Python.",
    ),
]


def sc_method(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "02", "DATA & METHOD")
    text_block(d, t, 0.2, (LX, 262), "Public data, tested end to end.", serif(46), FOREST, LW)
    rows = [
        ("PUBLIC", f"{f.orders:,} orders, Jan 2017 to Aug 2018", s.w("public")),
        ("ADAPTED", "Sellers read as suppliers", s.w("suppliers") - 0.3),
        ("ADAPTED", "Item price read as spend", s.w("spend") - 0.3),
        ("REAL ONLY", "No synthetic records added", s.w("spend") + 0.5),
    ]
    for i, (tag, txt, t0) in enumerate(rows):
        a = fade(t, t0)
        if a <= 0:
            continue
        y = 440 + i * 52
        col = FOREST if tag != "ADAPTED" else BRONZE
        tracked(d, (LX, y + 3), tag, mono_m(15), mix(col, IVORY, a), 0.16)
        d.text((LX + 140, y), txt, font=sans(21), fill=mix(TEXT, IVORY, a))
    cw, gap = (PW - 2 * 28) / 3, 28
    starts = [s.w("public") - 0.1, s.w("DuckDB") - 0.1, s.w("tests") - 0.3]
    foot = [
        ["9 tables · CSV", "data/manifest.csv", "window: 20 months"],
        ["sql/00_raw", "sql/01_staging", "sql/02_marts"],
        [f"{f.tests[0]} + {f.tests[1]} tests pass", "VALIDATION.md", "Power BI, public link"],
    ]
    for i, (k, title, body) in enumerate(METHOD):
        a = fade(t, starts[i], 0.55)
        if a <= 0:
            continue
        x = PX + i * (cw + gap)
        y = PY + (1 - a) * 22
        card(d, (x, y, x + cw, y + PH), a)
        tracked(d, (x + 26, y + 28), k, mono_m(16), mix(BRONZE, IVORY, a), 0.18)
        yy = y + 64
        for ln in wrap(title, serif(32), cw - 52):
            d.text((x + 26, yy), ln, font=serif(32), fill=mix(FOREST, IVORY, a))
            yy += 38
        yy += 10
        for ln in wrap(body, sans(19), cw - 52):
            d.text((x + 26, yy), ln, font=sans(19), fill=mix(MUTED, IVORY, a))
            yy += 27
        by = y + PH - 140
        d.line((x + 26, by - 18, x + cw - 26, by - 18), fill=mix(GRID, IVORY, a))
        for j, ln in enumerate(foot[i]):
            d.text((x + 26, by + j * 34), ln, font=mono(18), fill=mix(FOREST, IVORY, a))


def sc_spend(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "03", "SPEND CONCENTRATION")
    text_block(d, t, 0.2, (LX, 262), "Concentrated in sellers, not in categories.", serif(46), FOREST, LW)
    stat(
        d, t, s.w("Eighteen"), LX, 430, pct(f.pareto80 / len(f.active)),
        f"of sellers hold 80% of item spend: {f.pareto80} of {len(f.active):,}",
        size=72,
    )
    ss = f.single_source.set_index("category")
    stat(
        d, t, s.w("two"), LX, 640, pct(ss.share.sum()),
        f"of spend in the two material single-source categories: computers (top seller "
        f"{ss.top1_share_pct['computers']:.0f}%) and office furniture "
        f"({ss.top1_share_pct['office_furniture']:.0f}%)",
        color=BRONZE, size=72,
    )
    pareto = Cam(1040, 330, 800)
    table = Cam(1040, 560, 800)
    cam = cam_path(t, [(0, FULL), (s.w("Eighteen") - 0.5, pareto), (s.w("Single") - 0.4, table)])
    hl = [
        ((866, 184, 1133, 270), fade(t, s.w("hold")) * (1 - fade(t, s.w("Single") - 0.4))),
        ((736, 285, 1413, 508), fade(t, s.w("eighty")) * (1 - fade(t, s.w("Single") - 0.4))),
        ((880, 590, 1335, 636), fade(t, s.w("two"))),
    ]
    put_panel(img, panel_view("spend", cam, hl), "POWER BI  ·  SPEND & CONCENTRATION")


def sc_dispatch(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "04", "DISPATCH VS DELIVERY")
    text_block(d, t, 0.2, (LX, 262), "Measure the hand-off the seller controls.", serif(46), FOREST, LW)
    stat(
        d, t, s.w("Seventy"), LX, 430, pct(f.late_on_time()),
        "of orders a seller dispatched late still reached the customer on time",
        color=BRONZE, size=72,
    )
    stat(
        d, t, s.w("hand-off"), LX, 640, "12 days",
        "median slack between delivery and the promised date, which hides late dispatch",
        size=72,
    )
    outcome = Cam(1040, 590, 800)
    cam = cam_path(t, [(0, FULL), (s.w("Seventy") - 0.6, outcome)])
    hl = [
        ((24, 284, 829, 509), fade(t, s.w("Delivery")) * (1 - fade(t, s.w("Seventy") - 0.6))),
        ((955, 619, 1411, 645), fade(t, s.w("late") - 0.1)),
        ((952, 708, 1400, 760), fade(t, s.w("hand-off") - 0.1)),
    ]
    put_panel(img, panel_view("delivery", cam, hl), "POWER BI  ·  DISPATCH & DELIVERY")


def weight_bars(d, f: Facts, t, t0, y0) -> None:
    """The six default weights (scorecard_parameters.csv)."""
    labels = {
        "dispatch_on_time": "Dispatch on time",
        "review_bayes": "Review (Bayesian)",
        "freight_ratio": "Freight / price",
        "lead_p90": "Lead time p90",
        "cancel": "Cancellation",
        "negative_reviews": "1-2 star reviews",
    }
    for i, (k, w) in enumerate(f.weights.items()):
        a = fade(t, t0 + i * 0.12, 0.4)
        if a <= 0:
            continue
        y = y0 + i * 40
        d.text((LX, y), labels[k], font=sans(20), fill=mix(TEXT, IVORY, a))
        bx = LX + 210
        d.rectangle((bx, y + 6, bx + 230 * w / 0.35 * ease((t - t0 - i * 0.12) / 0.6), y + 22),
                    fill=mix(FOREST if i == 0 else SAGE, IVORY, a))
        d.text((LX + LW, y), f"{w * 100:.0f}%", font=mono(19), fill=mix(FOREST, IVORY, a), anchor="ra")


def sc_scorecard(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "05", "SUPPLIER SCORECARD")
    text_block(d, t, 0.2, (LX, 262), "Six metrics, ranked within category.", serif(46), FOREST, LW)
    weight_bars(d, f, t, s.w("Six"), 410)
    stat(
        d, t, s.w("ranking"), LX, 680, f"{f.spearman[0]:.2f} to {f.spearman[1]:.2f}",
        "Spearman rank correlation against three alternative weightings",
        size=60,
    )
    tw = s.w("ranking") - 0.4
    left = Cam(420, 330, 840)
    cam = cam_path(t, [(0, FULL), (s.w("six", 1) - 0.4, left)])
    hl = [
        ((24, 184, 290, 270), fade(t, s.w("six", 1))),
        ((305, 184, 571, 270), fade(t, s.w("sellers"))),
        ((24, 284, 718, 509), fade(t, s.w("category") - 0.2)),
    ]
    a = fade(t, tw, 0.6)
    view = panel_view("scorecard", cam, hl) if a < 1 else None
    if a > 0:
        cam_w = cam_path(t, [(tw, FULL), (s.w("alternative") - 0.4, Cam(560, 420, 1120))])
        wv = panel_view("weights", cam_w, [((24, 110, 270, 765), fade(t, s.w("alternative")))])
        view = wv if view is None else Image.blend(view, wv, a)
    label = "SCORE WEIGHTS" if a > 0.5 else "SUPPLIER SCORECARD"
    put_panel(img, view, f"POWER BI  ·  {label}")


def sc_action(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "06", "ACTION PRIORITIES")
    text_block(d, t, 0.2, (LX, 262), "High spend, bottom-tier score.", serif(46), FOREST, LW)
    e, p = f.eligible, f.priority
    stat(
        d, t, s.w("sixty"), LX, 400, f"{len(p)} sellers",
        f"hold {pct(p.spend_brl.sum() / e.spend_brl.sum())} of scored spend; for "
        f"{(p.main_driver == 'dispatch_on_time').mean() * 100:.0f}% the main gap is dispatch",
        size=64,
    )
    stat(
        d, t, s.w("seventy"), LX, 600,
        f"{pct(p.dispatch_on_time_rate.median())} vs {pct(e.dispatch_on_time_rate.median())}",
        "median dispatch on time, priority sellers vs all scored sellers",
        color=BRONZE, size=60,
    )
    text_block(
        d, t, s.w("cost") + 0.2, (LX, 790),
        f"Freight ratio {pct(p.freight_ratio.median())} vs {pct(e.freight_ratio.median())}: "
        "the problem is reliability, not price.",
        sans_m(21), FOREST, LW,
    )
    kpis = Cam(560, 300, 1120)
    cam = cam_path(t, [(0, FULL), (s.w("sixty") - 0.3, kpis)])
    hl = [
        ((24, 284, 829, 509), fade(t, s.w("Crossing")) * (1 - fade(t, s.w("sixty") + 0.6))),
        ((24, 184, 290, 270), fade(t, s.w("sixty"))),
        ((305, 184, 571, 270), fade(t, s.w("priority") + 0.3)),
        ((866, 184, 1133, 270), fade(t, s.w("seventy"))),
    ]
    put_panel(img, panel_view("action", cam, hl), "POWER BI  ·  ACTION MATRIX")


def sc_close(img, d, s: Scene, t, f: Facts):
    a = fade(t, 0.15, 0.6)
    if a > 0:
        lg = logo(150).copy()
        lg.putalpha(lg.getchannel("A").point(lambda v: round(v * a)))
        img.paste(lg, (W // 2 - lg.width // 2, 200), lg)
    d.text((W / 2, 390), PROJECT, font=serif(92), fill=mix(FOREST, IVORY, a), anchor="ma")
    rw = 160 * ease((t - 0.4) / 0.6)
    if rw > 0:
        d.rectangle((W / 2 - rw / 2, 538, W / 2 + rw / 2, 542), fill=BRONZE)
    b = fade(t, s.w("Signal") - 0.1)
    tracked(
        d, (W / 2, 568), "SIGNAL & STRUCTURE", mono_m(28), mix(FOREST, IVORY, b), 0.3, anchor="m"
    )
    d.text(
        (W / 2, 630),
        "Supplier intelligence with SQL (DuckDB), Python and Power BI on the public Olist dataset",
        font=sans(24),
        fill=mix(MUTED, IVORY, b),
        anchor="ma",
    )
    c = fade(t, s.c(1))
    d.text(
        (W / 2, 714),
        f"{REPO}   ·   live Power BI report linked in the README",
        font=mono(22),
        fill=mix(MUTED, IVORY, c),
        anchor="ma",
    )
    d.text(
        (W / 2, 760),
        "Public Olist data (Kaggle, CC BY-NC-SA 4.0), sellers read as suppliers. "
        "Associations, not causes; no savings are claimed.",
        font=sans_m(22),
        fill=mix(BRONZE, IVORY, c),
        anchor="ma",
    )


SCENES = {
    "problem": sc_problem,
    "method": sc_method,
    "spend": sc_spend,
    "dispatch": sc_dispatch,
    "scorecard": sc_scorecard,
    "action": sc_action,
    "close": sc_close,
}


def scene_frame(s: Scene, T: float, f: Facts) -> Image.Image:
    img = Image.new("RGB", (W, H), IVORY)
    d = ImageDraw.Draw(img)
    SCENES[s.id](img, d, s, T - s.start, f)
    return img


def frame(scenes: list[Scene], T: float, f: Facts, captions: bool) -> Image.Image:
    i = next((k for k, s in enumerate(scenes) if s.end > T), len(scenes) - 1)
    s = scenes[i]
    img = scene_frame(s, T, f)
    if i > 0 and T - s.start < XFADE:
        prev = scene_frame(scenes[i - 1], T, f)
        img = Image.blend(prev, img, ease((T - s.start) / XFADE))
    if captions:
        caption(ImageDraw.Draw(img), scenes, T)
    return img



# ----------------------------------------------------------------------------- outputs
def thumbnail(f: Facts) -> None:
    img = Image.new("RGB", (W, H), IVORY)
    d = ImageDraw.Draw(img)
    chrome(img, d)
    tracked(d, (LX, 222), "SUPPLIER INTELLIGENCE", mono_m(20), BRONZE, 0.2)
    y = 272
    for ln, fnt, col in (
        ("Which suppliers", serif(76), FOREST),
        ("deserve action", serif(76), FOREST),
        ("first?", serif_i(76), BRONZE),
    ):
        d.text((LX, y), ln, font=fnt, fill=col)
        y += 86
    for i, ln in enumerate(
        (
            f"{len(f.active):,} Olist sellers read as suppliers.",
            f"Spend, dispatch and a {len(f.eligible)}-seller scorecard.",
            f"{len(f.priority)} priority sellers, in Power BI.",
        )
    ):
        d.text((LX, y + 40 + i * 42), ln, font=sans(27), fill=MUTED)
    hl = [((24, 184, 290, 270), 1.0)]
    put_panel(img, panel_view("action", FULL, hl), "POWER BI  ·  ACTION MATRIX")
    img.save(OUT / f"{NAME}-thumbnail.png", optimize=True)


def render(scenes, total, f, captions, out: Path, audio: Path) -> None:
    n = int(round(total * FPS))
    tmp = out.with_suffix(".partial.mp4")
    cmd = [
        FF,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-i",
        str(audio),
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-c:v",
        "libx264",
        "-preset",
        "slow",
        "-crf",
        "18",
        "-profile:v",
        "high",
        "-level",
        "4.1",
        "-x264-params",
        "colorprim=bt709:transfer=bt709:colormatrix=bt709",
        "-pix_fmt",
        "yuv420p",
        "-g",
        str(FPS * 2),
        "-bf",
        "2",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-colorspace",
        "bt709",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-t",
        f"{n / FPS:.3f}",
        "-movflags",
        "+faststart",
        str(tmp),
    ]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert p.stdin
    for k in range(n):
        p.stdin.write(frame(scenes, k / FPS, f, captions).tobytes())
        if k % (FPS * 5) == 0:
            print(f"  {k / FPS:5.1f}s / {total:.1f}s", flush=True)
    p.stdin.close()
    if p.wait():
        sys.exit("ffmpeg failed")
    try:
        os.replace(tmp, out)
    except PermissionError:
        sys.exit(
            f"{out.name} is open in another program; close it and rename {tmp.name} to {out.name}."
        )



def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft-voice", default="Microsoft Zira Desktop")
    ap.add_argument("--draft-rate", type=int, default=0)
    ap.add_argument(
        "--elevenlabs-voice", help="generate missing takes with this ElevenLabs voice name"
    )
    ap.add_argument("--elevenlabs-model", default="eleven_multilingual_v2")
    ap.add_argument("--stability", type=float, default=0.55)
    ap.add_argument("--similarity", type=float, default=0.7)
    ap.add_argument(
        "--speed", type=float, default=1.12, help="ElevenLabs speaking speed (0.7 to 1.2)"
    )
    ap.add_argument("--stills", action="store_true", help="write key frames to .cache/stills only")
    ap.add_argument(
        "--no-captions",
        action="store_true",
        help="also render a version without burned-in captions",
    )
    a = ap.parse_args()
    f = load_facts()
    check_narration(f)
    if a.elevenlabs_voice:
        elevenlabs_takes(a.elevenlabs_voice, a.elevenlabs_model, a.stability, a.similarity, a.speed)
    scenes, total, source_ = build_timeline(a.draft_voice, a.draft_rate)
    print(f"narration: {source_}; duration {total:.2f} s")
    if a.stills:
        st = CACHE / "stills"
        st.mkdir(parents=True, exist_ok=True)
        for s in scenes:
            for k, T in enumerate((s.start + 0.2, (s.start + s.end) / 2, s.end - 0.1)):
                frame(scenes, T, f, True).save(st / f"{s.id}_{k}.png")
        thumbnail(f)
        return
    audio = write_narration(scenes, total)
    write_subtitles(scenes)
    thumbnail(f)
    render(scenes, total, f, True, OUT / f"{NAME}.mp4", audio)
    if a.no_captions:
        render(scenes, total, f, False, OUT / f"{NAME}-nocaptions.mp4", audio)
    (OUT / f"{NAME}.render.json").write_text(
        json.dumps(
            {
                "duration_s": round(total, 3),
                "fps": FPS,
                "size": [W, H],
                "narration": source_,
                "cues": [
                    {"id": c.id, "start": round(c.start, 3), "end": round(c.end, 3)}
                    for s in scenes
                    for c in s.cues
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print("done")


if __name__ == "__main__":
    main()
