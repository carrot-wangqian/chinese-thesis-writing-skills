"""从公开命令入口运行测试，所有输入和产物仅存在于测试临时目录。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
INIT = "init_chapter_workspace.py"
SCAN = "scan_bracket_annotations.py"
STYLE = "check_thesis_style_and_dedup.py"
FIX = "fix_docx_ooxml_proofing.py"


class CliCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def file(self, name, content):
        path = self.folder / name
        path.write_bytes(content.encode("utf-8"))
        return path

    def cli(self, name, *args, code=0, gbk=False):
        env = os.environ.copy()
        if gbk:
            env.pop("PYTHONUTF8", None)
            env["PYTHONIOENCODING"] = "gbk"
            # -I would ignore PYTHONIOENCODING; force the legacy pipe in this branch.
            flags = ["-S", "-B", "-X", "utf8=0"]
        else:
            flags = ["-I", "-S", "-B", "-X", "utf8"]
        result = subprocess.run(
            [sys.executable, *flags, str(ROOT / "scripts" / name), *map(str, args)],
            cwd=self.folder, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=45, check=False,
        )
        codec = "gbk" if gbk else "utf-8"
        stdout, stderr = (part.decode(codec) for part in (result.stdout, result.stderr))
        self.assertEqual(result.returncode, code, f"{name}\n{stdout}\n{stderr}")
        self.assertNotIn("Traceback", stderr)
        return stdout, stderr

    def report(self, name, *args, **options):
        return json.loads(self.cli(name, *args, **options)[0])
