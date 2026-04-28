from __future__ import annotations

import argparse
import json
import random
import re
import secrets
import shutil
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}
SUPPORTED_OUTPUT_EXTENSIONS = {"mp4"}

DEFAULT_PRESET_NAME = "strong"
DEFAULT_COUNT = 3
FLASH_TEXT_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

DEFAULT_PRESETS: dict[str, dict[str, Any]] = {
    "light": {
        "zoom": [1.06, 1.12],
        "rotate": [-3.5, 3.5],
        "crop_shift_x": [-0.35, 0.35],
        "crop_shift_y": [-0.28, 0.28],
        "brightness": [-0.04, 0.04],
        "contrast": [0.96, 1.07],
        "saturation": [0.82, 1.28],
        "gamma": [0.88, 1.12],
        "hue": [-5.0, 5.0],
        "noise": [2, 4],
        "speed": [0.96, 1.045],
        "volume": [0.90, 1.12],
        "audio_noise": [0.00025, 0.0010],
        "audio_volume_pulse": [0.008, 0.020],
        "audio_volume_period": [2.4, 6.0],
        "trim_start": [0, 0.7],
        "crf": [22, 25],
        "maxrate": "10M",
        "edge_frame_probability": 0.45,
        "edge_frame_opacity": [0.010, 0.018],
        "edge_frame_size": [0.010, 0.022],
        "soft_blur": [0.12, 0.28],
        "flash_text_probability": 1.0,
        "flash_text_duration": [0.10, 0.50],
        "flash_text_opacity": [0.010, 0.025],
        "flash_text_period": [5.0, 12.0],
        "flash_text_fontsize": [18, 34],
        "hflip_probability": 0.10,
    },
    "medium": {
        "zoom": [1.10, 1.22],
        "rotate": [-6.0, 6.0],
        "crop_shift_x": [-0.55, 0.55],
        "crop_shift_y": [-0.45, 0.45],
        "brightness": [-0.07, 0.07],
        "contrast": [0.93, 1.12],
        "saturation": [0.68, 1.50],
        "gamma": [0.80, 1.22],
        "hue": [-10.0, 10.0],
        "noise": [3, 6],
        "speed": [0.93, 1.08],
        "volume": [0.84, 1.18],
        "audio_noise": [0.00035, 0.0015],
        "audio_volume_pulse": [0.012, 0.030],
        "audio_volume_period": [1.8, 5.2],
        "trim_start": [0, 1.2],
        "crf": [23, 26],
        "maxrate": "14M",
        "edge_frame_probability": 0.65,
        "edge_frame_opacity": [0.010, 0.020],
        "edge_frame_size": [0.012, 0.026],
        "soft_blur": [0.18, 0.38],
        "flash_text_probability": 1.0,
        "flash_text_duration": [0.12, 0.75],
        "flash_text_opacity": [0.012, 0.032],
        "flash_text_period": [4.5, 10.0],
        "flash_text_fontsize": [20, 40],
        "hflip_probability": 0.22,
    },
    "strong": {
        "zoom": [1.16, 1.34],
        "rotate": [-9.0, 9.0],
        "crop_shift_x": [-0.70, 0.70],
        "crop_shift_y": [-0.60, 0.60],
        "brightness": [-0.10, 0.10],
        "contrast": [0.90, 1.15],
        "saturation": [0.50, 1.75],
        "gamma": [0.72, 1.34],
        "hue": [-16.0, 16.0],
        "noise": [4, 8],
        "speed": [0.88, 1.14],
        "volume": [0.78, 1.24],
        "audio_noise": [0.00045, 0.0022],
        "audio_volume_pulse": [0.016, 0.040],
        "audio_volume_period": [1.4, 4.8],
        "trim_start": [0, 1.8],
        "crf": [24, 28],
        "maxrate": "18M",
        "edge_frame_probability": 0.80,
        "edge_frame_opacity": [0.012, 0.020],
        "edge_frame_size": [0.014, 0.030],
        "soft_blur": [0.22, 0.50],
        "flash_text_probability": 1.0,
        "flash_text_duration": [0.15, 1.00],
        "flash_text_opacity": [0.014, 0.040],
        "flash_text_period": [4.0, 9.0],
        "flash_text_fontsize": [22, 46],
        "hflip_probability": 0.35,
    },
}


def positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if number <= 0:
        raise argparse.ArgumentTypeError("must be greater than 0")
    return number


def non_negative_float(value: str) -> float:
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a number") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("must be 0 or greater")
    return number


def crf_value(value: str) -> int:
    number = positive_int(value)
    if number > 51:
        raise argparse.ArgumentTypeError("must be between 1 and 51")
    return number


def bitrate_value(value: str) -> str:
    normalized = value.strip().upper()
    if not re.fullmatch(r"\d+(K|M)?", normalized):
        raise argparse.ArgumentTypeError("use a bitrate like 9000K, 12M, or 18M")
    return normalized


def bitrate_buffer_size(maxrate: str) -> str:
    match = re.fullmatch(r"(\d+)(K|M)?", maxrate.upper())
    if not match:
        return "36M"
    value = int(match.group(1))
    suffix = match.group(2) or ""
    return f"{value * 2}{suffix}"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Batch-generate local FFmpeg video variations from files in input/."
        )
    )
    parser.add_argument(
        "--count",
        type=positive_int,
        default=None,
        help=f"variants per input video; default: {DEFAULT_COUNT}",
    )
    parser.add_argument(
        "--preset",
        choices=("light", "medium", "strong"),
        default=DEFAULT_PRESET_NAME,
        help=f"variation intensity; default: {DEFAULT_PRESET_NAME}",
    )
    parser.add_argument(
        "--blur-bg",
        action="store_true",
        help="place the video on a 1080x1920 blurred background layout",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=SCRIPT_DIR / "input",
        help="input folder; default: ./input next to this script",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=SCRIPT_DIR / "output",
        help="output folder; default: ./output next to this script",
    )
    parser.add_argument(
        "--trim-start-max",
        type=non_negative_float,
        default=None,
        help="override preset maximum random trim from the beginning, in seconds",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="base random seed for repeatable parameter generation",
    )
    parser.add_argument(
        "--crf",
        type=crf_value,
        default=None,
        help="override random CRF from the preset",
    )
    parser.add_argument(
        "--maxrate",
        type=bitrate_value,
        default=None,
        help="override preset video bitrate cap, for example 12M or 18000K",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print parameters and FFmpeg commands without running FFmpeg",
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="search input videos recursively",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="overwrite existing output files instead of adding a suffix",
    )
    parser.add_argument(
        "--ext",
        default="mp4",
        help="output extension; currently only mp4 is supported",
    )
    parser.add_argument(
        "--overlay",
        action="store_true",
        help="add a tiny low-opacity service text overlay",
    )
    parser.add_argument(
        "--overlay-text",
        default=None,
        help="custom text for --overlay; unsafe characters are removed",
    )
    return parser.parse_args()


def load_presets(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        print(f"presets.json not found, using built-in defaults: {path}")
        return deepcopy(DEFAULT_PRESETS)

    try:
        with path.open("r", encoding="utf-8") as file:
            loaded = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Could not read presets.json, using built-in defaults: {exc}")
        return deepcopy(DEFAULT_PRESETS)

    presets = deepcopy(DEFAULT_PRESETS)
    for name, defaults in DEFAULT_PRESETS.items():
        user_values = loaded.get(name)
        if not isinstance(user_values, dict):
            continue
        merged = defaults.copy()
        merged.update(user_values)
        presets[name] = merged

    return presets


def prompt_count(default: int = DEFAULT_COUNT) -> int:
    while True:
        raw = input(f"How many variants per video? [{default}]: ").strip()
        if not raw:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a whole number.")
            continue
        if value <= 0:
            print("Please enter a number greater than 0.")
            continue
        return value


def ensure_directories(input_dir: Path, output_dir: Path) -> None:
    input_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)


def find_videos(input_dir: Path, recursive: bool) -> list[Path]:
    if not input_dir.exists():
        return []

    iterator = input_dir.rglob("*") if recursive else input_dir.iterdir()
    videos = [
        path
        for path in iterator
        if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS
    ]
    return sorted(videos, key=lambda path: str(path).lower())


def check_required_tools() -> bool:
    missing = []
    if shutil.which("ffmpeg") is None:
        missing.append(
            "FFmpeg not found. Install FFmpeg and make sure ffmpeg is available in PATH."
        )
    if shutil.which("ffprobe") is None:
        missing.append(
            "ffprobe not found. Install FFmpeg and make sure ffprobe is available in PATH."
        )

    for message in missing:
        print(message)
    return not missing


def has_audio(input_path: Path) -> bool:
    command = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=codec_type",
        "-of",
        "csv=p=0",
        str(input_path),
    ]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.returncode == 0 and bool(result.stdout.strip())


def sample_float(
    rng: random.Random, preset: dict[str, Any], key: str, digits: int = 4
) -> float:
    low, high = preset[key]
    return round(rng.uniform(float(low), float(high)), digits)


def sample_int(rng: random.Random, preset: dict[str, Any], key: str) -> int:
    low, high = preset[key]
    return rng.randint(int(low), int(high))


def sample_probability(rng: random.Random, preset: dict[str, Any], key: str) -> bool:
    return rng.random() < float(preset.get(key, 0.0))


def random_flash_text(rng: random.Random) -> str:
    length = rng.randint(4, 10)
    return "".join(rng.choice(FLASH_TEXT_ALPHABET) for _ in range(length))


def random_hex_color(rng: random.Random) -> str:
    return f"0x{rng.randrange(0, 0xFFFFFF + 1):06X}"


def safe_zoom(sampled_zoom: float, rotate_degrees: float) -> float:
    # Tall 9:16 videos need meaningful zoom reserve when rotation is strong.
    needed_for_rotation = 1.0 + abs(rotate_degrees) * 0.047 + 0.015
    return round(max(sampled_zoom, needed_for_rotation), 4)


def generate_parameters(
    preset_name: str,
    preset: dict[str, Any],
    rng: random.Random,
    variant_seed: int,
    trim_start_max: float | None,
    crf_override: int | None,
    maxrate_override: str | None,
    blur_bg: bool,
    overlay: bool,
    overlay_text: str | None,
) -> dict[str, Any]:
    rotate = sample_float(rng, preset, "rotate", 4)
    sampled_zoom = sample_float(rng, preset, "zoom", 4)

    if trim_start_max is None:
        trim_start = sample_float(rng, preset, "trim_start", 3)
    else:
        trim_start = round(rng.uniform(0.0, trim_start_max), 3)

    edge_frame_probability = float(
        preset.get("edge_frame_probability", preset.get("vignette_probability", 0.0))
    )
    edge_frame = rng.random() < edge_frame_probability
    flash_text = sample_probability(rng, preset, "flash_text_probability")
    flash_text_period = sample_float(rng, preset, "flash_text_period", 3)

    params: dict[str, Any] = {
        "preset": preset_name,
        "blur_bg": blur_bg,
        "zoom": safe_zoom(sampled_zoom, rotate),
        "sampled_zoom": sampled_zoom,
        "rotate": rotate,
        "crop_shift_x": sample_float(rng, preset, "crop_shift_x", 4),
        "crop_shift_y": sample_float(rng, preset, "crop_shift_y", 4),
        "brightness": sample_float(rng, preset, "brightness", 4),
        "contrast": sample_float(rng, preset, "contrast", 4),
        "saturation": sample_float(rng, preset, "saturation", 4),
        "gamma": sample_float(rng, preset, "gamma", 4),
        "hue": sample_float(rng, preset, "hue", 4),
        "noise": sample_int(rng, preset, "noise"),
        "speed": sample_float(rng, preset, "speed", 4),
        "volume": sample_float(rng, preset, "volume", 4),
        "audio_noise": sample_float(rng, preset, "audio_noise", 6),
        "audio_noise_color": rng.choice(("white", "pink", "brown")),
        "audio_volume_pulse": sample_float(rng, preset, "audio_volume_pulse", 4),
        "audio_volume_period": sample_float(rng, preset, "audio_volume_period", 3),
        "audio_volume_phase": round(rng.uniform(0.0, 6.283185), 4),
        "trim_start": trim_start,
        "crf": (
            crf_override if crf_override is not None else sample_int(rng, preset, "crf")
        ),
        "maxrate": maxrate_override or str(preset.get("maxrate", "18M")).upper(),
        "seed": variant_seed,
        "edge_frame": edge_frame,
        "edge_frame_opacity": (
            sample_float(rng, preset, "edge_frame_opacity", 4) if edge_frame else 0.0
        ),
        "edge_frame_size": (
            sample_float(rng, preset, "edge_frame_size", 4) if edge_frame else 0.0
        ),
        "flash_text": flash_text,
        "flash_text_value": random_flash_text(rng) if flash_text else None,
        "flash_text_color": random_hex_color(rng) if flash_text else "0xFFFFFF",
        "flash_text_opacity": (
            sample_float(rng, preset, "flash_text_opacity", 4) if flash_text else 0.0
        ),
        "flash_text_duration": (
            sample_float(rng, preset, "flash_text_duration", 3) if flash_text else 0.0
        ),
        "flash_text_period": flash_text_period,
        "flash_text_offset": (
            round(rng.uniform(0.0, flash_text_period), 3) if flash_text else 0.0
        ),
        "flash_text_x": round(rng.uniform(0.06, 0.88), 4) if flash_text else 0.0,
        "flash_text_y": round(rng.uniform(0.08, 0.88), 4) if flash_text else 0.0,
        "flash_text_fontsize": (
            sample_int(rng, preset, "flash_text_fontsize") if flash_text else 0
        ),
        "unsharp": 0.0,
        "blur": 0.0,
        "overlay": overlay,
        "overlay_text": normalize_overlay_text(overlay_text) if overlay else None,
        "hflip": rng.random() < float(preset.get("hflip_probability", 0.0)),
    }

    if preset_name == "light":
        if rng.random() < 0.60:
            params["unsharp"] = round(rng.uniform(0.25, 0.50), 3)
    elif preset_name == "medium":
        if rng.random() < 0.75:
            params["unsharp"] = round(rng.uniform(0.35, 0.75), 3)
        else:
            params["blur"] = sample_float(rng, preset, "soft_blur", 3)
    else:
        if rng.random() < 0.70:
            params["unsharp"] = round(rng.uniform(0.50, 1.00), 3)
        else:
            params["blur"] = sample_float(rng, preset, "soft_blur", 3)

    return params


def ff(value: float) -> str:
    return f"{value:.6f}".rstrip("0").rstrip(".")


def drawtext_font_option() -> str:
    candidates = [
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/segoeui.ttf"),
        Path("C:/Windows/Fonts/calibri.ttf"),
    ]
    for path in candidates:
        if path.exists():
            font_path = str(path).replace("\\", "/").replace(":", "\\\\:")
            return f"fontfile={font_path}:"
    return ""


def build_video_filter(params: dict[str, Any]) -> str:
    z = ff(float(params["zoom"]))
    angle = ff(float(params["rotate"]))
    speed = ff(float(params["speed"]))
    crop_shift_x = ff(float(params["crop_shift_x"]))
    crop_shift_y = ff(float(params["crop_shift_y"]))
    noise_seed = int(params["seed"]) % 2147483647
    font = drawtext_font_option()

    if params["blur_bg"]:
        prefix = (
            "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,boxblur=20:1,setsar=1[bg];"
            "[0:v]scale=1080:1920:force_original_aspect_ratio=decrease,"
            "setsar=1[fg];"
            "[bg][fg]overlay=(W-w)/2:(H-h)/2"
        )
        separator = ","
    else:
        prefix = "[0:v]"
        separator = ""

    filters = [
        f"scale=iw*{z}:ih*{z}:flags=lanczos",
        f"rotate={angle}*PI/180:ow=iw:oh=ih:c=black@0",
        (
            f"crop=trunc(iw/{z}/2)*2:trunc(ih/{z}/2)*2:"
            f"trunc((iw-ow)*(0.5+({crop_shift_x})/2)/2)*2:"
            f"trunc((ih-oh)*(0.5+({crop_shift_y})/2)/2)*2"
        ),
        (
            "eq="
            f"brightness={ff(float(params['brightness']))}:"
            f"contrast={ff(float(params['contrast']))}:"
            f"saturation={ff(float(params['saturation']))}:"
            f"gamma={ff(float(params['gamma']))}"
        ),
        f"hue=h={ff(float(params['hue']))}:s=1",
        f"noise=alls={int(params['noise'])}:allf=p+u:all_seed={noise_seed}",
    ]

    if params["hflip"]:
        filters.append("hflip")

    if float(params["unsharp"]) > 0:
        amount = ff(float(params["unsharp"]))
        filters.append(f"unsharp=3:3:{amount}:3:3:0.0")
    elif float(params["blur"]) > 0:
        filters.append(f"gblur=sigma={ff(float(params['blur']))}")

    if params["edge_frame"]:
        edge = ff(float(params["edge_frame_size"]))
        opacity = ff(float(params["edge_frame_opacity"]))
        filters.extend(
            [
                f"drawbox=x=0:y=0:w=iw:h=ih*{edge}:color=black@{opacity}:t=fill",
                (
                    f"drawbox=x=0:y=ih-ih*{edge}:w=iw:h=ih*{edge}:"
                    f"color=black@{opacity}:t=fill"
                ),
                f"drawbox=x=0:y=0:w=iw*{edge}:h=ih:color=black@{opacity}:t=fill",
                (
                    f"drawbox=x=iw-iw*{edge}:y=0:w=iw*{edge}:h=ih:"
                    f"color=black@{opacity}:t=fill"
                ),
            ]
        )

    if params["overlay"]:
        text = escape_drawtext_text(params["overlay_text"] or "UNIQUIZE")
        filters.append(
            "drawtext="
            f"{font}"
            f"text={text}:"
            "x=w-tw-24:y=h-th-24:"
            "fontsize=24:"
            "fontcolor=white@0.22:"
            "box=1:boxcolor=black@0.12:boxborderw=8"
        )

    if params["flash_text"]:
        text = escape_drawtext_text(str(params["flash_text_value"]))
        x = ff(float(params["flash_text_x"]))
        y = ff(float(params["flash_text_y"]))
        opacity = ff(float(params["flash_text_opacity"]))
        offset = ff(float(params["flash_text_offset"]))
        period = ff(float(params["flash_text_period"]))
        duration = ff(float(params["flash_text_duration"]))
        filters.append(
            "drawtext="
            f"{font}"
            f"text={text}:"
            f"x=trunc((w-tw)*{x}):"
            f"y=trunc((h-th)*{y}):"
            f"fontsize={int(params['flash_text_fontsize'])}:"
            f"fontcolor={params['flash_text_color']}@{opacity}:"
            f"enable='lte(mod(t+{offset},{period}),{duration})'"
        )

    filters.extend(
        [
            f"setpts=(1/{speed})*PTS",
            "format=yuv420p",
        ]
    )

    return f"{prefix}{separator}{','.join(filters)}[v]"


def build_audio_filter(params: dict[str, Any]) -> str:
    speed = ff(float(params["speed"]))
    base_volume = ff(float(params["volume"]))
    pulse = ff(float(params["audio_volume_pulse"]))
    period = ff(float(params["audio_volume_period"]))
    phase = ff(float(params["audio_volume_phase"]))
    noise_seed = (int(params["seed"]) + 7919) % 2147483647
    noise = ff(float(params["audio_noise"]))
    noise_color = str(params["audio_noise_color"])
    return (
        "[0:a:0]"
        f"atempo={speed},"
        f"volume=volume='{base_volume}*(1+{pulse}*sin(2*PI*t/{period}+{phase}))':"
        "eval=frame[a0];"
        f"anoisesrc=color={noise_color}:amplitude={noise}:"
        f"sample_rate=48000:seed={noise_seed}[n];"
        "[a0][n]amix=inputs=2:duration=first:dropout_transition=0:"
        "normalize=0,alimiter=limit=0.98[a]"
    )


def build_filter_complex(params: dict[str, Any], audio_present: bool) -> str:
    filters = [build_video_filter(params)]
    if audio_present:
        filters.append(build_audio_filter(params))
    return ";".join(filters)


def escape_drawtext_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def normalize_overlay_text(text: str | None) -> str:
    if not text:
        return "UNIQUIZE"
    normalized = re.sub(r"[^A-Za-z0-9_. -]+", "", text).strip()
    return normalized[:40] or "UNIQUIZE"


def first_output_index(output_dir: Path, extension: str, overwrite: bool) -> int:
    if overwrite:
        return 1

    highest = 0
    for path in output_dir.glob(f"*.{extension}"):
        if path.stem.isdigit():
            highest = max(highest, int(path.stem))
    return highest + 1


def numbered_output_path(
    output_dir: Path, index: int, extension: str, overwrite: bool
) -> tuple[Path, int]:
    current = index
    while True:
        path = output_dir / f"{current:03d}.{extension}"
        if overwrite or not path.exists():
            return path, current
        current += 1


def build_ffmpeg_command(
    input_path: Path,
    output_path: Path,
    params: dict[str, Any],
    audio_present: bool,
    overwrite: bool,
) -> list[str]:
    command = ["ffmpeg", "-hide_banner", "-bitexact", "-y" if overwrite else "-n"]

    if float(params["trim_start"]) > 0:
        command.extend(["-ss", ff(float(params["trim_start"]))])

    command.extend(
        [
            "-i",
            str(input_path),
            "-filter_complex",
            build_filter_complex(params, audio_present),
            "-map",
            "[v]",
        ]
    )

    if audio_present:
        command.extend(["-map", "[a]"])
    else:
        command.append("-an")

    command.extend(
        [
            "-map_metadata",
            "-1",
            "-map_chapters",
            "-1",
            "-metadata",
            "title=",
            "-metadata",
            "artist=",
            "-metadata",
            "comment=",
            "-metadata",
            "description=",
            "-metadata",
            "creation_time=",
            "-metadata",
            "encoder=",
            "-metadata:s:v:0",
            "title=",
            "-metadata:s:v:0",
            "handler_name=",
            "-metadata:s:v:0",
            "vendor_id=",
        ]
    )

    if audio_present:
        command.extend(
            [
                "-metadata:s:a:0",
                "title=",
                "-metadata:s:a:0",
                "handler_name=",
                "-metadata:s:a:0",
                "vendor_id=",
            ]
        )

    command.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            str(int(params["crf"])),
            "-maxrate",
            str(params["maxrate"]),
            "-bufsize",
            bitrate_buffer_size(str(params["maxrate"])),
            "-pix_fmt",
            "yuv420p",
        ]
    )

    if audio_present:
        command.extend(["-c:a", "aac", "-b:a", "160k"])

    command.extend(["-movflags", "+faststart", str(output_path)])
    return command


def command_to_string(command: list[str]) -> str:
    if sys.platform.startswith("win"):
        return subprocess.list2cmdline(command)
    return " ".join(command)


def summarize_params(params: dict[str, Any]) -> str:
    effects = []
    if params["edge_frame"]:
        effects.append(
            f"edge-frame={params['edge_frame_opacity']}@{params['edge_frame_size']}"
        )
    if float(params["unsharp"]) > 0:
        effects.append(f"unsharp={params['unsharp']}")
    if float(params["blur"]) > 0:
        effects.append(f"blur={params['blur']}")
    if params["flash_text"]:
        effects.append(
            f"flash-text={params['flash_text_duration']}s/"
            f"{params['flash_text_opacity']}"
        )
    if params["overlay"]:
        effects.append("overlay")
    if params["blur_bg"]:
        effects.append("blur-bg")
    if params["hflip"]:
        effects.append("hflip")

    effect_text = ", ".join(effects) if effects else "base filters"
    return (
        f"zoom={params['zoom']} rotate={params['rotate']} "
        f"crop_shift=({params['crop_shift_x']}, {params['crop_shift_y']}) "
        f"eq=({params['brightness']}, {params['contrast']}, "
        f"{params['saturation']}, {params['gamma']}) hue={params['hue']} "
        f"noise={params['noise']} "
        f"speed={params['speed']} volume={params['volume']} "
        f"audio_noise={params['audio_noise']} "
        f"audio_pulse={params['audio_volume_pulse']} "
        f"trim={params['trim_start']}s crf={params['crf']} "
        f"maxrate={params['maxrate']} {effect_text}"
    )


def print_process_error(stderr: str) -> None:
    lines = stderr.strip().splitlines()
    if not lines:
        print("  FFmpeg failed without stderr output.")
        return

    print("  FFmpeg error:")
    for line in lines[-25:]:
        print(f"    {line}")


def run_variant(command: list[str]) -> tuple[bool, str]:
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.returncode == 0, result.stderr


def process_videos(
    videos: list[Path],
    output_dir: Path,
    presets: dict[str, dict[str, Any]],
    args: argparse.Namespace,
) -> None:
    preset = presets[args.preset]
    count = args.count if args.count is not None else DEFAULT_COUNT
    base_seed = args.seed if args.seed is not None else secrets.randbits(32)
    seed_rng = random.Random(base_seed)

    print(f"Using preset: {args.preset}")
    print(f"Base seed: {base_seed}")
    if args.dry_run:
        print("Dry run enabled. Commands will not be executed.")

    output_index = first_output_index(output_dir, args.ext, args.overwrite)

    for input_path in videos:
        print(f"\nProcessing: {input_path}")
        audio_present = has_audio(input_path)
        print(f"Audio stream: {'yes' if audio_present else 'no'}")

        for variant_number in range(1, count + 1):
            variant_seed = seed_rng.randrange(0, 2**32)
            rng = random.Random(variant_seed)
            params = generate_parameters(
                args.preset,
                preset,
                rng,
                variant_seed,
                args.trim_start_max,
                args.crf,
                args.maxrate,
                args.blur_bg,
                args.overlay,
                args.overlay_text,
            )

            output_path, used_index = numbered_output_path(
                output_dir,
                output_index,
                args.ext,
                args.overwrite,
            )
            output_index = used_index + 1
            command = build_ffmpeg_command(
                input_path,
                output_path,
                params,
                audio_present,
                args.overwrite,
            )

            print(f"  Variant {variant_number:03d}: {output_path.name}")
            print(f"  Params: {summarize_params(params)}")

            if args.dry_run:
                print(f"  Command: {command_to_string(command)}")
                continue

            ok, stderr = run_variant(command)
            if ok:
                print(f"  Done: {output_path}")
            else:
                print_process_error(stderr)
                print("  Skipping this variant and continuing.")


def main() -> int:
    args = parse_args()

    args.ext = args.ext.lower().lstrip(".")
    if args.ext not in SUPPORTED_OUTPUT_EXTENSIONS:
        print("Only mp4 output is currently supported. Use --ext mp4.")
        return 2

    input_dir = args.input.resolve()
    output_dir = args.output.resolve()
    ensure_directories(input_dir, output_dir)

    videos = find_videos(input_dir, args.recursive)
    if not videos:
        print(f"No videos found in: {input_dir}")
        print("Put .mp4, .mov, .mkv, or .webm files into input/ and run again.")
        return 0

    if len(sys.argv) == 1:
        args.count = prompt_count(DEFAULT_COUNT)
    elif args.count is None:
        args.count = DEFAULT_COUNT

    if not check_required_tools():
        return 1

    presets = load_presets(SCRIPT_DIR / "presets.json")
    if args.preset not in presets:
        print(f"Preset not found: {args.preset}")
        return 2

    process_videos(videos, output_dir, presets, args)
    print("\nFinished.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
