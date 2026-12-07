"""Finalize a portable edit decision list, or verify its frozen media and subtitles."""
import argparse
import json
import math
import re
import subprocess
import sys
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def integer(value, name, minimum=0):
    require(type(value) is int and value >= minimum, f"Invalid {name}: {value}")
    return value


def local(root, name):
    require(isinstance(name, str) and name and not re.search(r'[\\:<>"|?*\x00-\x1f]', name),
            f"Invalid portable path: {name}")
    require(all(p not in ("", ".", "..") and not p.endswith((" ", "."))
                and not re.fullmatch(r"(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?", p, re.I)
                for p in name.split("/")), f"Invalid path: {name}")
    path = (root / name).resolve()
    require(path.is_relative_to(root), f"Outside job: {name}")
    return path


@lru_cache(maxsize=None)
def probe(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams",
                        "-of", "json", str(path)], capture_output=True, text=True)
    require(p.returncode == 0, f"{path}: {p.stderr.strip()}")
    return json.loads(p.stdout)


def stream(path, kind):
    data = probe(path)
    item = next((s for s in data["streams"] if s["codec_type"] == kind), None)
    require(item is not None, f"Missing {kind} in {path}")
    return item


def duration_ms(path, kind):
    item = stream(path, kind)
    duration = item.get("duration")
    if duration in (None, "N/A"):
        duration = probe(path)["format"]["duration"]
    return Fraction(duration) * 1000


def stamp(frame, fps):
    ms = round(frame * 1000 / fps)
    seconds, ms = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


def write_file(path, content):
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                            dir=path.parent, delete=False) as tmp:
        tmp.write(content)
    Path(tmp.name).replace(path)


def run(root, check):
    def read(name):
        return json.loads((root / name).read_text(encoding="utf-8"))

    plan = read("edit.json")
    seq = plan["sequence"]
    require(plan["version"] == 1 and seq["name"].strip(), "Expected a named v1 sequence")
    num, den = seq["fps"]
    fps = Fraction(integer(num, "fps numerator", 1), integer(den, "fps denominator", 1))
    for key in ("width", "height"):
        integer(seq[key], key, 1)
    if check:
        require((root / "brief.txt").read_text(encoding="utf-8").strip(), "Missing brief")
        if plan["graphics"]:
            for name in ("package.json", "package-lock.json", "src/index.ts", "src/Title.tsx"):
                require((root / "motion-src" / name).is_file(), f"Missing motion source: {name}")
    candidates = {}
    for c in read("analysis/shots.json")["clips"]:
        require(c["clip_id"] not in candidates, "Duplicate analysis clip_id")
        source = local(root, c["file"])
        require(source.is_file(), f"Missing original: {source}")
        if "thumbnail" in c:
            require(local(root, c["thumbnail"]).is_file(), "Missing thumbnail")
        candidates[c["clip_id"]] = c
    edits = plan["shots"]
    require(edits, "Empty timeline")
    elapsed = 0
    speech = []
    previous_tail = 0
    previous_duration = 0
    def frame(ms):
        return round(ms * fps / 1000)

    for shot in edits:
        c = candidates[shot["clip_id"]]
        path = local(root, shot["file"])
        require(c["file"] == shot["file"], f"Source mismatch: {path}")
        first, last = (integer(shot[k], k) for k in ("in_ms", "out_ms"))
        start, end = (integer(c[k], k) for k in ("start_ms", "end_ms"))
        media_end = duration_ms(path, "video")
        require(start <= first < last <= end and last <= media_end + 1, f"Invalid trim: {path}")
        at = frame(elapsed)
        require(frame(elapsed + last - first) > at, "Shot shorter than one sequence frame")
        if check:
            require(shot["at_f"] == at, f"Timeline gap/overlap at {path}")
        shot["at_f"] = at
        if "transition_in" in shot:
            trans = shot["transition_in"]
            length = integer(trans["frames"], "transition frames", 1)
            require(trans["type"] == "cross_dissolve" and elapsed > 0 and
                    min(previous_tail, first - start, previous_duration, last - first) * fps / 1000 >= math.ceil(length / 2),
                    f"Insufficient transition handles: {path}")
        previous_tail = min(media_end, end) - last
        previous_duration = last - first
        for sentence in c["speech"]:
            a, b = (integer(sentence[k], k) for k in ("start_ms", "end_ms"))
            require(start <= a < b <= end and sentence["text"].strip(), "Invalid source ASR")
            a, b = max(first, a), min(last, b)
            if a < b:
                begin, finish = frame(elapsed + a - first), frame(elapsed + b - first)
                if begin < finish:
                    require(not speech or begin >= speech[-1]["end_f"], "Overlapping dialogue")
                    speech.append(dict(start_f=begin, end_f=finish, text=sentence["text"]))
        elapsed += last - first
    if check:
        require(plan["speech"] == speech, "Stale speech timings")
    plan["speech"] = speech
    total = frame(elapsed)
    music = plan["music"]
    require(duration_ms(local(root, music["file"]), "audio") >= total * 1000 / fps,
            "Music shorter than sequence")
    require(math.isfinite(music["base_db"]) and math.isfinite(music["duck_db"])
            and music["duck_db"] <= music["base_db"], "Invalid music levels")
    last_graphic_end = 0
    for g in sorted(plan["graphics"], key=lambda item: item["at_f"]):
        path = local(root, g["file"])
        at, length = integer(g["at_f"], "graphic start"), integer(g["len_f"], "graphic length", 1)
        require(at + length <= total and g["text"].strip(), f"Invalid graphic: {path}")
        require(at >= last_graphic_end, f"Graphics overlap on V2: {path}")
        last_graphic_end = at + length
        if check:
            v = stream(path, "video")
            require(v["codec_name"] == "prores" and "4444" in v["profile"] and
                    v["pix_fmt"].startswith("yuva") and int(v["nb_frames"]) == length and
                    Fraction(v["avg_frame_rate"]) == fps and v["width"] == seq["width"] and
                    v["height"] == seq["height"] and
                    not any(s["codec_type"] == "audio" for s in probe(path)["streams"]),
                    f"Wrong graphic format, frame count or audio track: {path}")
    srt = "".join(f"{i}\n{stamp(s['start_f'], fps)} --> {stamp(s['end_f'], fps)}\n{s['text']}\n\n"
                  for i, s in enumerate(speech, 1))
    if check:
        require((root / "captions.srt").read_text(encoding="utf-8") == srt, "Stale SRT")
    else:
        write_file(root / "captions.srt", srt)
        write_file(root / "edit.json", json.dumps(plan, ensure_ascii=False, indent=2) + "\n")
    print(f"{total} frames at {fps} fps, {len(edits)} shots, {len(speech)} captions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("finalize", "check"))
    parser.add_argument("job", type=Path)
    args = parser.parse_args()
    try:
        run(args.job.resolve(), args.mode == "check")
    except (KeyError, ValueError, OSError, TypeError) as error:
        sys.exit(f"Preparation failed: {error}")
