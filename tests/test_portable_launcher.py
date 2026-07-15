import unittest
from pathlib import Path

import portable_launcher


class PortableLauncherTests(unittest.TestCase):
    def test_streamlit_args_disable_development_mode(self):
        args = portable_launcher.build_streamlit_args(Path("app.py"))

        self.assertIn("--global.developmentMode=false", args)
        self.assertIn("--server.port=8501", args)
        self.assertIn("--browser.serverPort=8501", args)


if __name__ == "__main__":
    unittest.main()
