"""Save a single YouTube track. The Mac app reads the final path from stdout."""

import argparse
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

import imageio_ffmpeg
import yt_dlp

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
FORMATS = ("mp3", "m4a")


@dataclass(frozen=True)
class Track:
    source: Path
    title: str
    artist: str
    url: str
    duration: float | None = None


def video_url(link: str) -> str:
    """Discard playlist and tracking parameters before contacting YouTube."""
    parsed = urlsplit(link.strip())
    parts = parsed.path.strip("/").split("/")
    video_id = ""
    if parsed.hostname == "youtu.be":
        video_id = parts[0]
    elif parsed.hostname in YOUTUBE_HOSTS:
        match parts:
            case ["watch"]:
                video_id = parse_qs(parsed.query).get("v", [""])[0]
            case ["shorts" | "embed" | "live", key]:
                video_id = key

    if parsed.scheme not in {"http", "https"} or not re.fullmatch(
        r"[\w-]{11}", video_id, re.ASCII
    ):
        raise ValueError("Paste a YouTube video or YouTube Music track link.")
    return f"https://www.youtube.com/watch?v={video_id}"


def reject_live(info: dict, **_kwargs) -> str | None:
    if info.get("is_live"):
        return "Live streams cannot be saved."
    return None


def download(url: str, workspace: Path) -> Track:
    bundled_node = Path(__file__).with_name("node")
    node = (
        str(bundled_node)
        if bundled_node.exists()
        else (
            shutil.which("node") or "/Applications/ChatGPT.app/Contents/Resources/node"
        )
    )
    options = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
        "js_runtimes": {"node": {"path": node}},
        "format": "bestaudio/best",
        "outtmpl": str(workspace).replace("%", "%%") + "/source.%(ext)s",
        "socket_timeout": 15,
        "retries": 2,
        "match_filter": reject_live,
    }
    with yt_dlp.YoutubeDL(options) as downloader:
        info = downloader.extract_info(url)
        if info and info.get("is_live"):
            raise ValueError("Live streams cannot be saved.")
        if not info:
            raise ValueError(
                "Unable to download this track. Live streams are unsupported."
            )
        return Track(
            source=Path(downloader.prepare_filename(info)),
            title=info.get("track") or info["title"],
            artist=info.get("artist") or info.get("uploader") or "",
            url=url,
            duration=info.get("duration"),
        )


def codec_options(source: Path, audio_format: str) -> list[str]:
    if audio_format == "mp3":
        return ["-c:a", "libmp3lame", "-q:a", "0"]
    if source.suffix == ".m4a":
        return ["-c:a", "copy"]
    return ["-c:a", "aac", "-b:a", "256k"]


def convert_with_progress(command: list[str], duration: float | None) -> None:
    """Stream FFmpeg timestamps to the app. A dash means unknown duration."""
    known = duration is not None and duration > 0
    print("CONVERT 0" if known else "CONVERT -", flush=True)
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True) as process:
        assert process.stdout is not None
        last = 0
        for line in process.stdout:
            key, _, value = line.strip().partition("=")
            if (
                key != "out_time_us"
                or not value.isdecimal()
                or not duration
                or duration <= 0
            ):
                continue
            percent = min(99, int(int(value) / 10000 / duration))
            if percent > last:
                print(f"CONVERT {percent}", flush=True)
                last = percent
        if process.wait():
            raise subprocess.CalledProcessError(process.returncode, command)
    print("CONVERT 100", flush=True)


def encode(track: Track, audio_format: str, progress: bool = False) -> Path:
    output = track.source.with_name(f"track.{audio_format}")
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-v",
        "error",
        "-i",
        str(track.source),
        "-vn",
    ]
    command.extend(codec_options(track.source, audio_format))
    tags = {"title": track.title, "artist": track.artist, "comment": track.url}
    for key, value in tags.items():
        command.extend(["-metadata", f"{key}={value}"])
    if progress:
        command.extend(["-nostdin", "-stats_period", "0.15", "-progress", "pipe:1"])
        convert_with_progress([*command, str(output)], track.duration)
    else:
        subprocess.run([*command, str(output)], check=True)
    return output


def publish(encoded: Path, folder: Path, title: str) -> Path:
    """Reserve a unique name before moving the completed file into place."""
    stem = re.sub(r"[/\x00-\x1f:]", "-", title).strip(" .") or "Track"
    # Leave space for duplicate numbers and the extension on byte-limited disks.
    stem = stem.encode()[:190].decode(errors="ignore")
    for number in range(1, 10000):
        suffix = "" if number == 1 else f" ({number})"
        destination = folder / f"{stem}{suffix}{encoded.suffix}"
        try:
            destination.touch(exist_ok=False)
        except FileExistsError:
            continue
        try:
            return encoded.replace(destination)
        except OSError:
            destination.unlink(missing_ok=True)
            raise
    raise ValueError("Too many copies in this folder.")


def save(link: str, audio_format: str, folder: Path, progress: bool = False) -> Path:
    url = video_url(link)
    if audio_format not in FORMATS:
        raise ValueError("Choose MP3 or M4A.")
    folder = folder.expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder, prefix=".needle-") as workspace:
        track = download(url, Path(workspace))
        encoded = encode(track, audio_format, progress)
        return publish(encoded, folder, track.title)


def main() -> int:
    parser = argparse.ArgumentParser(description="Save a single YouTube track.")
    parser.add_argument("--progress", action="store_true")
    parser.add_argument("link")
    parser.add_argument("format", choices=FORMATS)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        print(save(args.link, args.format, args.folder, args.progress))
    except subprocess.CalledProcessError:
        print("FFmpeg could not convert this track.")
        return 1
    except (ValueError, OSError, yt_dlp.utils.YoutubeDLError) as error:
        message = re.sub(r"\x1b\[[0-9;]*m", "", str(error))
        print(message.split("Please report")[0][:420])
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
