import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import audio_downloader_mini


class AudioDownloaderMiniTests(unittest.TestCase):
    def test_build_ydl_options_downloads_audio_without_conversion(self):
        options = audio_downloader_mini.build_ydl_options(Path("D:/Music"))

        self.assertEqual(options["format"], "bestaudio/best")
        self.assertNotIn("postprocessors", options)
        self.assertNotIn("ffmpeg_location", options)
        self.assertIn("%(title)s.%(ext)s", options["outtmpl"])

    def test_url_validation_accepts_only_http_urls(self):
        self.assertTrue(audio_downloader_mini.is_valid_url("https://example.com/video"))
        self.assertTrue(audio_downloader_mini.is_valid_url("http://example.com/video"))
        self.assertFalse(audio_downloader_mini.is_valid_url(""))
        self.assertFalse(audio_downloader_mini.is_valid_url("example.com/video"))

    def test_paste_shortcut_supports_english_and_russian_layouts(self):
        self.assertTrue(audio_downloader_mini.is_paste_shortcut("v", 86, 0x4))
        self.assertTrue(audio_downloader_mini.is_paste_shortcut("м", 86, 0x4))
        self.assertFalse(audio_downloader_mini.is_paste_shortcut("v", 86, 0))
        self.assertFalse(audio_downloader_mini.is_paste_shortcut("c", 67, 0x4))

    def test_build_ydl_options_uses_local_cookies_file_when_present(self):
        with TemporaryDirectory() as temp_dir:
            cookies_path = Path(temp_dir) / "cookies.txt"
            cookies_path.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")

            options = audio_downloader_mini.build_ydl_options(Path("D:/Music"), cookies_path=cookies_path)

        self.assertEqual(options["cookiefile"], str(cookies_path))

    def test_select_audio_format_prefers_best_real_audio_only_stream(self):
        formats = [
            {"format_id": "18", "acodec": "mp4a.40.2", "vcodec": "avc1.42001E", "abr": 96},
            {"format_id": "140", "acodec": "mp4a.40.2", "vcodec": "none", "abr": 128, "ext": "m4a"},
            {"format_id": "251", "acodec": "opus", "vcodec": "none", "abr": 160, "ext": "webm"},
            {"format_id": "160", "acodec": "none", "vcodec": "avc1.4d401e", "abr": 0},
        ]

        selected = audio_downloader_mini.select_audio_format(formats, quality="best")

        self.assertEqual(selected["format_id"], "251")

    def test_select_audio_format_can_prefer_smaller_original_stream(self):
        formats = [
            {"format_id": "139", "acodec": "mp4a.40.5", "vcodec": "none", "abr": 48, "ext": "m4a"},
            {"format_id": "140", "acodec": "mp4a.40.2", "vcodec": "none", "abr": 128, "ext": "m4a"},
            {"format_id": "251", "acodec": "opus", "vcodec": "none", "abr": 160, "ext": "webm"},
        ]

        selected = audio_downloader_mini.select_audio_format(formats, quality="small")

        self.assertEqual(selected["format_id"], "139")

    def test_build_audio_format_choices_lists_real_audio_only_formats(self):
        formats = [
            {"format_id": "18", "acodec": "mp4a.40.2", "vcodec": "avc1.42001E", "abr": 96},
            {
                "format_id": "140",
                "acodec": "mp4a.40.2",
                "vcodec": "none",
                "abr": 128,
                "ext": "m4a",
                "filesize": 5 * 1024 * 1024,
            },
            {
                "format_id": "251",
                "acodec": "opus",
                "vcodec": "none",
                "abr": 160,
                "ext": "webm",
                "filesize": 6 * 1024 * 1024,
            },
            {"format_id": "160", "acodec": "none", "vcodec": "avc1.4d401e", "abr": 0},
        ]

        choices = audio_downloader_mini.build_audio_format_choices(
            formats,
            profile_options={"extractor_args": {"youtube": {"player_client": ["web_creator", "web"]}}},
        )

        self.assertEqual([choice["selector"] for choice in choices], ["251", "140"])
        self.assertIn("id=251", choices[0]["label"])
        self.assertIn("webm", choices[0]["label"])
        self.assertIn("opus", choices[0]["label"])
        self.assertIn("160", choices[0]["label"])
        self.assertEqual(
            choices[0]["profile_options"],
            {"extractor_args": {"youtube": {"player_client": ["web_creator", "web"]}}},
        )

    def test_build_audio_format_choices_returns_empty_when_audio_only_is_absent(self):
        formats = [
            {"format_id": "18", "acodec": "mp4a.40.2", "vcodec": "avc1.42001E", "abr": 96},
            {"format_id": "160", "acodec": "none", "vcodec": "avc1.4d401e", "abr": 0},
        ]

        choices = audio_downloader_mini.build_audio_format_choices(formats)

        self.assertEqual(choices, [])

    def test_build_ydl_options_uses_resolved_format_and_youtube_profile(self):
        options = audio_downloader_mini.build_ydl_options(
            Path("D:/Music"),
            format_selector="251",
            profile_options={"extractor_args": {"youtube": {"player_client": ["web_creator", "web"]}}},
        )

        self.assertEqual(options["format"], "251")
        self.assertEqual(
            options["extractor_args"],
            {"youtube": {"player_client": ["web_creator", "web"]}},
        )
        self.assertNotIn("postprocessors", options)
        self.assertNotIn("ffmpeg_location", options)

    def test_build_ydl_options_omits_cookies_for_no_cookie_profile(self):
        with TemporaryDirectory() as temp_dir:
            cookies_path = Path(temp_dir) / "cookies.txt"
            cookies_path.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")

            options = audio_downloader_mini.build_ydl_options(
                Path("D:/Music"),
                cookies_path=cookies_path,
                profile_options={"_no_cookies": True, "extractor_args": {"youtube": {"player_client": ["android"]}}},
            )

        self.assertNotIn("cookiefile", options)
        self.assertNotIn("_no_cookies", options)
        self.assertEqual(options["extractor_args"], {"youtube": {"player_client": ["android"]}})

    def test_user_facing_error_explains_cookie_requirement(self):
        message = audio_downloader_mini.user_facing_error(
            "Sign in to confirm you're not a bot. Use --cookies-from-browser or --cookies"
        )

        self.assertIn("YouTube просит cookies", message)
        self.assertIn("cookies.txt", message)

    def test_user_facing_error_explains_unavailable_audio_format(self):
        message = audio_downloader_mini.user_facing_error("Requested format is not available")

        self.assertIn("не нашлось доступного аудиоформата", message)
        self.assertIn("cookies.txt", message)


if __name__ == "__main__":
    unittest.main()
