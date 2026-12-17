import subprocess
from pathlib import Path

import imageio_ffmpeg
import mutagen
import pytest

from save import Track, encode, publish, reject_live, video_url

VIDEO = "DzYp5uqixz0"


@pytest.mark.parametrize(
    "path",
    [
        f"www.youtube.com/watch?v={VIDEO}&list=abc",
        f"music.youtube.com/watch?v={VIDEO}",
        f"youtu.be/{VIDEO}",
        f"youtube.com/shorts/{VIDEO}",
    ],
)
def test_single_track(path):
    assert video_url("https://" + path) == f"https://www.youtube.com/watch?v={VIDEO}"


@pytest.mark.parametrize(
    "link",
    ["", "https://youtube.com/watch?v=short", f"https://example.com/watch?v={VIDEO}"],
)
def test_invalid_link(link):
    with pytest.raises(ValueError):
        video_url(link)


def test_live_filter():
    assert reject_live({"is_live": True})
    assert reject_live({"is_live": False}) is None


def test_duplicate(tmp_path: Path):
    original = tmp_path / "A-B.mp3"
    original.write_bytes(b"first")
    source = tmp_path / "track.mp3"
    source.write_bytes(b"second")
    result = publish(source, tmp_path, "A/B")
    assert result.name == "A-B (2).mp3"
    assert original.read_bytes() == b"first"
    assert result.read_bytes() == b"second"


@pytest.mark.parametrize("fmt", ["mp3", "m4a"])
def test_audio_export(tmp_path: Path, fmt):
    source = tmp_path / "tone.wav"
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=duration=1",
            str(source),
        ],
        check=True,
    )
    output = encode(Track(source, "Tone", "Needle", "test"), fmt)
    audio = mutagen.File(output)
    assert audio.info.length == pytest.approx(1, abs=0.1)
    assert "Tone" in str(audio.tags)


@pytest.mark.parametrize("duration,initial", [(60, "0"), (None, "-")])
def test_conversion_progress(tmp_path, capsys, duration, initial):
    source = tmp_path / "tone.wav"
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=duration=60",
            str(source),
        ],
        check=True,
    )
    encode(Track(source, "Tone", "Needle", "test", duration), "mp3", progress=True)
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == f"CONVERT {initial}"
    assert lines[-1] == "CONVERT 100"
    if duration:
        values = [int(line.split()[1]) for line in lines]
        assert values == sorted(set(values))
        assert len(values) >= 3


def test_failed_conversion(tmp_path, capsys):
    with pytest.raises(subprocess.CalledProcessError):
        encode(
            Track(tmp_path / "missing.wav", "Tone", "Needle", "test", 60),
            "mp3",
            progress=True,
        )
    assert "CONVERT 100" not in capsys.readouterr().out


def test_filtered_live_metadata(tmp_path, monkeypatch):
    import save

    monkeypatch.setattr(
        save.yt_dlp.YoutubeDL, "extract_info", lambda self, url: {"is_live": True}
    )
    with pytest.raises(ValueError, match="Live streams"):
        save.download("https://youtu.be/DzYp5uqixz0", tmp_path)
