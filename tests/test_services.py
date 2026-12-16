"""Exercise service inventory drift with isolated source and contract copies."""

import json
import tempfile
import unittest
from pathlib import Path

from tools.check_services import PACKAGE, ROOT, check, inspect_module


class ServiceContracts(unittest.TestCase):
    def test_current_package_contracts(self):
        check()

    def test_static_trace_without_importing(self):
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "example.py"
            source.write_text(
                "from . import demo\n"
                "from agentic_portfolio.catalog import report\n"
                "import agentic_portfolio.live_monitor as ui\n"
                "import subprocess\n"
                "def main():\n    subprocess.run(['git','status'])\n"
                "if __name__ == '__main__': main()\n"
                "raise RuntimeError('must never run')\n"
            )
            actual = inspect_module(source)
            self.assertEqual(actual["imports"], ["catalog", "demo", "live_monitor"])
            self.assertEqual(actual["external"], ["git"])
            self.assertTrue(actual["cli"])
            self.assertEqual(actual["surface"], ["main"])
            source.write_text("import subprocess\nsubprocess.run(['new-tool'])")
            with self.assertRaisesRegex(ValueError, "unclassified subprocess"):
                inspect_module(source)

    def test_reject_contract_source_and_dependency_drift(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            base = root / "src" / PACKAGE
            base.mkdir(parents=True)
            (root / "tests").mkdir()
            test = root / "tests" / "test_services.py"
            test.write_text("import unittest")
            (root / "contracts").mkdir()
            manifest = root / "contracts/services.json"
            source = base / "__init__.py"
            source.write_text('"""Package boundary."""')
            contract = json.loads((ROOT / "contracts/services.json").read_text())[
                "modules"
            ]["__init__"]

            def save(row):
                manifest.write_text(
                    json.dumps({"modules": {"__init__": row}, "external": {}})
                )

            save(contract)
            check(root)
            for key, value in (
                ("owner", "other"),
                ("entry", "unknown"),
                ("exit", ""),
                ("mutation", False),
                ("tests", []),
                ("external", ["model_http"]),
                ("cli", True),
                ("imports", ["missing"]),
                ("surface", ["main"]),
            ):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    save({**contract, key: value})
                    check(root)
            save(contract)
            for code, expected in (
                ("import json", "libraries"),
                ("def start(): return 0", "surface"),
                ("from .demo import endpoint", "imports"),
            ):
                source.write_text(code)
                with self.assertRaisesRegex(ValueError, expected):
                    check(root)
            (base / "unexpected.py").write_text("")
            with self.assertRaisesRegex(ValueError, "inventory mismatch"):
                check(root)
            manifest.write_text('{"modules": {}, "modules": {}, "external": {}}')
            with self.assertRaisesRegex(ValueError, "duplicate key"):
                check(root)
