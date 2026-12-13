"""Local media probing and conversion using the bundled FFmpeg executable."""
import math
import re
import subprocess
from pathlib import Path

import imageio_ffmpeg


_AUDIO = {
    "mp3": "libmp3lame", "wav": "pcm_s16le", "flac": "flac", "m4a": "aac",
    "aac": "aac", "opus": "libopus", "ogg": "libvorbis", "aiff": "pcm_s16be",
    "wma": "wmav2",
}
_VIDEO = {
    "mp4": "libx264", "mov": "libx264", "mkv": "libx264", "webm": "libvpx-vp9",
    "avi": "mpeg4", "wmv": "wmv2", "m4v": "libx264", "mpeg": "mpeg2video",
    "flv": "libx264", "ts": "libx264", "gif": "gif",
}
AUDIO, VIDEO = set(_AUDIO), set(_VIDEO)
TARGETS = {fmt: AUDIO.copy() for fmt in AUDIO}
TARGETS.update({fmt: VIDEO | {"png"} | (AUDIO if fmt != "gif" else set()) for fmt in VIDEO})

# Restrict demuxers as well as protocols. A local playlist could otherwise
# reference other files even when network protocols are disabled.
_DEMUXERS = (
    "mp3,wav,flac,mov,mp4,m4a,3gp,3g2,mj2,aac,ogg,aiff,asf,matroska,webm,"
    "avi,mpeg,mpegvideo,flv,mpegts,gif,gif_pipe"
)


def _input(source, start=0, length=0):
    return [
        "-protocol_whitelist", "file", "-format_whitelist", _DEMUXERS,
        *(["-ss", str(start)] if start else []),
        *(["-t", str(length)] if length else []),
        "-i", str(source.absolute()),
    ]


def _run(source, args, cancelled=None, start=0, length=0):
    if cancelled and cancelled():
        raise ValueError("Conversion cancelled.")
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-nostats",
        "-loglevel", "error" if args else "info", "-n",
        *_input(source, start, length), *args,
    ]
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.PIPE,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process:
        try:
            while True:
                try:
                    _, log = process.communicate(timeout=0.15)
                    break
                except subprocess.TimeoutExpired:
                    if cancelled and cancelled():
                        raise ValueError("Conversion cancelled.")
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()
    # Probing intentionally has no output and exits with nonzero status.
    if args and process.returncode:
        raise ValueError("FFmpeg could not convert this file. Check the file and output settings.")
    return log.decode("utf-8", "replace")


def _probe(path, cancelled):
    if path.suffix.lower()[1:] not in TARGETS or str(path.absolute()).startswith(("//", "\\\\")):
        raise ValueError("Choose a supported local media file.")
    if not path.is_file():
        raise ValueError("Media file not found.")
    log = _run(path, [], cancelled)
    duration = re.search(r"Duration: (\d+):(\d+):([\d.]+)", log)
    seconds = 0.0
    if duration:
        h, m, s = map(float, duration.groups())
        seconds = h * 3600 + m * 60 + s
    streams = [line for line in log.splitlines() if line.strip().startswith("Stream #0:")]
    audio = any("Audio:" in line for line in streams)
    video = next((line for line in streams if "Video:" in line and "attached pic" not in line), "")
    size = re.search(r"\b([1-9]\d*)x([1-9]\d*)\b", video)
    if not size and not audio:
        raise ValueError("No readable audio or video stream was found.")
    width, height = map(int, size.groups()) if size else (0, 0)
    return dict(duration=seconds, width=width, height=height, has_audio=audio)


def metadata(path: Path):
    """Return duration in seconds (0 when unknown), frame size, and audio presence."""
    return _probe(Path(path), None)


def _audio(codec, options, speed, bitrate):
    filters = []
    # Chaining keeps each tempo change in the high-quality 0.5–2 range.
    while speed > 2 or speed < 0.5:
        factor = 2 if speed > 2 else 0.5
        filters.append(f"atempo={factor}")
        speed /= factor
    if speed != 1:
        filters.append(f"atempo={speed}")
    if options.get("normalize"):
        filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")
    volume = int(options.get("volume", 100))
    if volume != 100:
        filters.append(f"volume={volume / 100}")
    args = ["-map", "0:a:0", "-c:a", codec]
    if filters:
        args += ["-af", ",".join(filters)]
    if codec not in {"pcm_s16le", "pcm_s16be", "flac"}:
        minimum = 48 if codec == "libvorbis" else 32
        if codec == "mp2":
            rates = (32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
            bitrate = max((rate for rate in rates if rate <= bitrate), default=32)
        args += ["-b:a", f"{max(minimum, min(320, bitrate))}k"]
        args += ["-ac", str(options.get("channels") or 2)]
        rate = options.get("sample_rate") or (48000 if codec == "libopus" else 44100)
    else:
        if options.get("channels"):
            args += ["-ac", str(options["channels"])]
        rate = options.get("sample_rate") or (48000 if options.get("normalize") else 0)
    if rate:
        args += ["-ar", str(rate)]
    return args


def _video(target, options, speed, rate):
    args = ["-map", "0:V:0"]
    filters = []
    angle = int(options.get("rotate", 0)) % 360
    if angle not in {0, 90, 180, 270}:
        raise ValueError("Rotation must be a multiple of 90 degrees.")
    if angle:
        filters.append({90: "transpose=clock", 180: "hflip,vflip", 270: "transpose=cclock"}[angle])
    height = int(options.get("height", 0))
    if height > 0:
        if target not in {"gif", "png"}:
            if height < 2:
                raise ValueError("Video height must be at least two pixels.")
            height -= height % 2
        filters.append(f"scale=-2:'min(ih,{height})'")
    if target == "png":
        args += ["-frames:v", "1", "-c:v", "png", "-f", "image2pipe"]
    else:
        if speed != 1:
            filters.append(f"setpts=(PTS-STARTPTS)/{speed}")
        fps = int(options.get("fps", 0))
        if target == "mpeg":
            fps = min((24, 25, 30, 50, 60), key=lambda x: abs(x - (fps or 25)))
        if fps > 0:
            filters.append(f"fps={fps}")
        codec = _VIDEO[target]
        args += ["-c:v", codec]
        quality = max(1, min(100, int(options.get("quality", 80))))
        if target == "gif":
            colors = round(4 + quality * 2.52)
            filters.append(f"split[a][b];[a]palettegen=max_colors={colors}:stats_mode=single[p];"
                           "[b][p]paletteuse=new=1")
            args += ["-loop", "0"]
        else:
            filters.append("pad=ceil(iw/2)*2:ceil(ih/2)*2")
            args += ["-pix_fmt", "yuv420p"]
            if codec == "libx264":
                args += ["-preset", "veryfast"]
            elif codec == "libvpx-vp9":
                args += ["-deadline", "good", "-cpu-used", "5"]
            if rate:
                args += ["-b:v", f"{rate}k"]
            elif codec in {"libx264", "libvpx-vp9"}:
                args += ["-crf", str(round(43 - quality * 0.28))]
                if codec == "libvpx-vp9":
                    args += ["-b:v", "0"]
            else:
                args += ["-q:v", str(round(30 - quality * 0.28))]
            if target == "m4v":
                args += ["-f", "mp4"]
    if filters:
        args += ["-vf", ",".join(filters)]
    return args


def transcode(source: Path, output: Path, options: dict) -> None:
    """Encode to a new staging file, removing partial or oversized output."""
    source, output = Path(source), Path(output)
    target = output.suffix.lower()[1:]
    if target not in TARGETS.get(source.suffix.lower()[1:], set()):
        raise ValueError("Unsupported media conversion.")
    if output.exists():
        raise ValueError("The output file already exists.")
    cancelled = options.get("cancelled")
    info = _probe(source, cancelled)
    video = target not in AUDIO
    if video and not info["width"]:
        raise ValueError("This file has no video stream.")
    if not video and not info["has_audio"]:
        raise ValueError("This file has no audio stream.")
    audio = not video or (info["has_audio"] and target not in {"gif", "png"} and not options.get("mute"))
    start = float(options.get("start", 0))
    length = float(options.get("duration", 0))
    speed = float(options.get("speed", 1))
    if not all(map(math.isfinite, (start, length, speed))) or min(start, length) < 0 or speed <= 0:
        raise ValueError("Enter a positive speed and nonnegative trim times.")
    if info["duration"] and start >= info["duration"]:
        raise ValueError("The start time exceeds the media duration.")
    args = ["-abort_on", "empty_output", "-map_metadata", "-1", "-map_chapters", "-1"]
    remaining = max(0, info["duration"] - start)
    seconds = min(length or math.inf, remaining or math.inf) / speed
    limit = int(options.get("target_bytes", 0))
    # Reserve 10% for container overhead. Try normal quality first for
    # generous limits so a large ceiling never inflates a small source.
    budget = min(100000, int(limit * 0.0072 / seconds)) if limit > 0 else 0
    if options.get("preview"):
        # Estimate bitrate for the full clip before shortening preview playback.
        length = min(length or math.inf, 5 * speed)
    for attempt in range(4):
        bitrate = int(options.get("bitrate", 192))
        if budget:
            bitrate = min(bitrate, max(32, budget // 4 if video else budget))
        rate = max(10, budget - (bitrate if audio else 0)) if budget else 0
        if attempt == 0 and limit >= source.stat().st_size:
            rate = 0
        command = args.copy()
        if video:
            command += _video(target, options, speed, rate)
        if audio:
            codec = _AUDIO.get(target, {"webm": "libopus", "avi": "libmp3lame",
                                       "wmv": "wmav2", "mpeg": "mp2"}.get(target, "aac"))
            command += _audio(codec, options, speed, bitrate)
        try:
            _run(source, [*command, str(output.absolute())], cancelled, start, length)
            size = output.stat().st_size
            if size == 0:
                raise ValueError("No media was produced for this time range.")
            if limit <= 0 or size <= limit:
                return
        except BaseException:
            output.unlink(missing_ok=True)
            raise
        output.unlink()
        if not budget or target in {"gif", "png", "wav", "aiff", "flac"}:
            break
        if rate:
            budget = int(budget * limit / size * 0.85)
    raise ValueError("Cannot meet this file size. Increase the limit or shorten the clip.")


def merge(sources: list[Path], output: Path, cancelled=None) -> None:
    """Join clips in queue order with a common frame size and audio layout."""
    sources = [Path(path) for path in sources]
    output = Path(output)
    if len(sources) < 2:
        raise ValueError("Select at least two clips to join.")
    if output.exists():
        raise ValueError("The output file already exists.")
    if output.suffix.lower() not in {".mp3", ".mp4"}:
        raise ValueError("Choose MP3 or MP4 for joined clips.")
    video = output.suffix.lower() == ".mp4"
    clips = [_probe(source, cancelled) for source in sources]
    audio = any(clip["has_audio"] for clip in clips)
    if video and any(not clip["width"] for clip in clips):
        raise ValueError("Every MP4 input must contain video.")
    if not video and not all(clip["has_audio"] for clip in clips):
        raise ValueError("Every MP3 input must contain audio.")
    width = (clips[0]["width"] + 1) // 2 * 2
    height = (clips[0]["height"] + 1) // 2 * 2
    filters, labels = [], []
    for i, clip in enumerate(clips):
        if video:
            filters.append(
                f"[{i}:V:0]setpts=PTS-STARTPTS,fps=30,"
                f"scale={width}:{height}:force_original_aspect_ratio=decrease:reset_sar=1,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,format=yuv420p[v{i}]"
            )
            labels.append(f"[v{i}]")
        if audio:
            if clip["has_audio"]:
                filters.append(f"[{i}:a:0]asetpts=PTS-STARTPTS,"
                               f"aformat=sample_rates=44100:channel_layouts=stereo[a{i}]")
            else:
                # A short silent stream lets concat pad up to the video end.
                duration = clip["duration"] or 0.01
                filters.append(f"anullsrc=r=44100:cl=stereo:d={duration}[a{i}]")
            labels.append(f"[a{i}]")
    streams = ("[video]" if video else "") + ("[audio]" if audio else "")
    filters.append("".join(labels) + f"concat=n={len(clips)}:v={int(video)}:a={int(audio)}{streams}")
    args = []
    for source in sources[1:]:
        args.extend(_input(source))
    args += ["-filter_complex", ";".join(filters), "-abort_on", "empty_output",
             "-map_metadata", "-1", "-map_chapters", "-1"]
    if video:
        args += ["-map", "[video]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20"]
    if audio:
        args += ["-map", "[audio]", "-c:a", "aac" if video else "libmp3lame", "-b:a", "192k"]
    try:
        _run(sources[0], [*args, str(output.absolute())], cancelled)
    except BaseException:
        output.unlink(missing_ok=True)
        raise


def waveform(source, output, start, cancelled):
    """Render only the audition interval. Bound audio before accumulating samples."""
    args = ["-filter_complex", "[0:a:0]aformat=channel_layouts=mono,"
            "showwavespic=s=960x200:colors=0x315de5[wave]", "-map", "[wave]",
            "-frames:v", "1", "-c:v", "png", "-f", "image2pipe", str(output)]
    _run(source, args, cancelled, start, 5)
