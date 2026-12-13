import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import imageio_ffmpeg
from PIL import Image

from converter.media import AUDIO, VIDEO, merge, metadata, transcode


class MediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.source = cls.root / "sample.mp4"
        subprocess.run([
            imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi",
            "-i", "testsrc2=size=96x64:rate=20", "-f", "lavfi", "-i", "sine",
            "-t", "2", "-c:v", "libx264", "-c:a", "aac", str(cls.source),
        ], check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def test_extract_mono_wav_and_reencode_mp3(self):
        import wave
        wav = self.root / "voice.wav"
        transcode(self.source, wav, {"channels": 1, "sample_rate": 22050})
        with wave.open(str(wav)) as file:
            self.assertEqual((file.getnchannels(), file.getframerate()), (1, 22050))
        mp3 = self.root / "voice.mp3"
        transcode(wav, mp3, {"bitrate": 128})
        self.assertTrue(metadata(mp3)["has_audio"])
        from converter.media import waveform
        wave_file = self.root / "wave.png"
        waveform(mp3, wave_file, 0, None)
        with Image.open(wave_file) as preview:
            self.assertEqual(preview.size, (960, 200))

    def test_formats(self):
        for target in sorted(AUDIO | VIDEO):
            with self.subTest(target=target):
                path = self.root / f"export.{target}"
                transcode(self.source, path, {"duration": 0.8})
                info = metadata(path)
                self.assertEqual(info["has_audio"], target != "gif")
                self.assertEqual(info["width"], 96 if target in VIDEO else 0)
                if target == "gif":
                    transcode(path, self.root / "animation.mp4", {})

    def test_frame_and_trim(self):
        frame = self.root / "frame.png"
        transcode(self.source, frame, {"start": 1, "rotate": 90, "height": 48})
        with Image.open(frame) as image:
            self.assertEqual(image.size, (32, 48))
        video = self.root / "clip.mp4"
        transcode(self.source, video, {"start": 0.3, "duration": 1, "speed": 2,
                                       "mute": True, "fps": 10})
        info = metadata(video)
        self.assertFalse(info["has_audio"])
        self.assertAlmostEqual(info["duration"], 0.5, delta=0.11)

    def test_limit_and_cancel(self):
        audio = self.root / "sound.mp3"
        with self.assertRaisesRegex(ValueError, "cancelled"):
            transcode(self.source, audio, {"cancelled": lambda: True})
        with self.assertRaises(ValueError):
            transcode(self.source, audio, {"target_bytes": 100})
        self.assertFalse(audio.exists())
        transcode(self.source, audio, {"target_bytes": 24000, "normalize": True, "volume": 75})
        self.assertLessEqual(audio.stat().st_size, 24000)

    def test_reject_playlist(self):
        path = self.root / "playlist.mp4"
        path.write_text("ffconcat version 1.0\nfile sample.mp4\n")
        with self.assertRaises(ValueError):
            metadata(path)

    def test_merge_mixed_video(self):
        silent = self.root / "portrait.mp4"
        transcode(self.source, silent, {"mute": True, "rotate": 90, "duration": 0.5})
        output = self.root / "joined.mp4"
        merge([silent, self.source, silent], output)
        info = metadata(output)
        self.assertTrue(info["has_audio"])
        self.assertEqual((info["width"], info["height"]), (64, 96))
        self.assertAlmostEqual(info["duration"], 3, delta=0.12)
        with self.assertRaisesRegex(ValueError, "contain audio"):
            merge([silent, self.source], self.root / "silent.mp3")

    def test_merge_audio(self):
        wav = self.root / "segment.wav"
        transcode(self.source, wav, {"duration": 0.5})
        output = self.root / "joined.mp3"
        merge([self.source, wav], output)
        self.assertAlmostEqual(metadata(output)["duration"], 2.5, delta=0.12)
