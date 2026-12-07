"""Documentation regression checks. Never execute documented operations.

Check packaged local Markdown links and heading anchors, POSIX shell syntax,
and argparse contracts of directly documented repository Python commands.
PowerShell/device/HA execution and external links are not qualified here.
"""
import argparse
import json
from pathlib import Path
import re
import runpy
import shlex
import subprocess
import sys
import unittest
from unittest.mock import patch
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
FENCE = re.compile(r"^(\x60{3,}|~{3,})([^\n]*)\n(.*?)^\1[ \t]*$", re.M | re.S)
LINK = re.compile(r"\]\(([^)\n]+)\)")
HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$", re.M)
INSTALLED = {
    "/config/viomi-map-manager/no-dock-experiment.py":
        "tools/no_dock_experiment.py",
}
# Explicitly substitute the documented example values for the manual's
# shell variables. This is not shell expansion and reads no environment.
EXAMPLE_VALUES = {
    "HOST": "192.0.2.10", "PORT": "22", "MAC": "02:00:00:00:00:01",
    "CFG": "/config", "KEY": "/config/.viomi-ssh/id_rsa",
    "KNOWN": "/config/.viomi-ssh/known_hosts",
    "DATA": "/config/viomi-private", "VAC": "vacuum.your_viomi",
}

def example_arg(value):
    def replace(match):
        name = match.group(1)
        if name not in EXAMPLE_VALUES:
            raise AssertionError("Undocumented example variable: " + name)
        return EXAMPLE_VALUES[name]
    return re.sub(r"\$([A-Z][A-Z0-9_]*)", replace, value)

class ParsedArguments(BaseException):
    """Stop immediately after a successful parse, before main can do I/O."""

def documents():
    manifest = json.loads((ROOT / "candidate-manifest.json").read_text())
    return [ROOT / name for name in sorted(manifest["files"]) if name.endswith(".md")]

def prose(text):
    return FENCE.sub("", text)

def anchors(text):
    used = set()
    for title in HEADING.findall(prose(text)):
        base = re.sub(r"[^\w -]", "", title.lower()).strip().replace(" ", "-")
        slug = base
        n = 1
        while slug in used:
            slug = f"{base}-{n}"
            n += 1
        used.add(slug)
    return used

def shell_blocks(text):
    return [m[3] for m in FENCE.finditer(text)
            if m[2].strip().lower() in ("sh", "bash", "shell")]

def python_examples(block):
    # Continued shell lines are combined; only standalone python3 script
    # invocations are parsed. No expansion, evaluation or shell execution.
    for line in block.replace("\\\n", " ").splitlines():
        if not re.match(r"^\s*python3\s+", line):
            continue
        argv = shlex.split(line, comments=True, posix=True)
        if len(argv) < 2 or argv[1].startswith("-"):
            continue  # Python's own -m commands, not repository CLIs
        script = INSTALLED.get(argv[1], argv[1])
        if script.endswith(".py"):
            yield script, [example_arg(value) for value in argv[2:]]

class DocumentationTests(unittest.TestCase):
    def test_internal_links_and_heading_anchors(self):
        manifest = json.loads((ROOT / "candidate-manifest.json").read_text())
        packaged = set(manifest["files"]) | {"candidate-manifest.json"}
        count = 0
        for path in documents():
            for raw in LINK.findall(prose(path.read_text(encoding="utf-8"))):
                if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", raw):
                    continue
                target, sep, fragment = raw.partition("#")
                resolved = (path.parent / unquote(target)).resolve() if target else path
                with self.subTest(document=path.name, link=raw):
                    self.assertTrue(resolved.is_file(), f"Missing local target: {resolved}")
                    rel = resolved.relative_to(ROOT).as_posix()
                    self.assertIn(rel, packaged)
                    if sep and fragment:
                        self.assertIn(unquote(fragment), anchors(resolved.read_text(encoding="utf-8")))
                count += 1
        self.assertGreaterEqual(count, 50)

    def test_shell_blocks_parse_without_execution(self):
        count = 0
        for path in documents():
            for i, block in enumerate(shell_blocks(path.read_text(encoding="utf-8")), 1):
                with self.subTest(document=path.name, block=i):
                    result = subprocess.run(["sh", "-n"], input=block, text=True,
                                            capture_output=True, timeout=5)
                    self.assertEqual(result.returncode, 0, result.stderr)
                count += 1
        self.assertGreaterEqual(count, 25)

    def test_documented_python_cli_arguments_only(self):
        original_parse = argparse.ArgumentParser.parse_args
        seen = set()
        count = 0
        for path in documents():
            for block in shell_blocks(path.read_text(encoding="utf-8")):
                for script, argv in python_examples(block):
                    source = (ROOT / script).resolve()
                    with self.subTest(document=path.name, script=script, arguments=argv):
                        self.assertTrue(source.is_file(), f"Missing CLI: {script}")
                        source.relative_to(ROOT)
                        # All current command entry points parse before their
                        # operational work. BaseException cannot be swallowed
                        # by ordinary application exception handlers.
                        def parse_and_stop(parser, args=None, namespace=None):
                            original_parse(parser, argv, namespace)
                            raise ParsedArguments()
                        with patch.object(argparse.ArgumentParser, "parse_args", parse_and_stop), \
                             patch.object(sys, "path", [str(source.parent), str(ROOT), *sys.path]), \
                             self.assertRaises(ParsedArguments):
                            runpy.run_path(str(source), run_name="__main__")
                    seen.add(script)
                    count += 1
        self.assertGreaterEqual(count, 25)
        self.assertIn("tools/native_transfer_session.py", seen)
        self.assertIn("tools/no_dock_experiment.py", seen)
        self.assertIn("tools/native_capture.py", seen)
        self.assertIn("tools/check-ha-access.py", seen)

if __name__ == "__main__":
    unittest.main()
