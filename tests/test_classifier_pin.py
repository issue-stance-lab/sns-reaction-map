"""分類モデルの固定が、想定外モデルで止まり、正しいモデルで通ることを確かめる。"""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import classifier_pin as pin_mod  # noqa: E402
import verify_classifier_pin as verifier  # noqa: E402
import verify_update_provenance as provenance_verifier  # noqa: E402
from tests.test_update_provenance import full_report  # noqa: E402

PIN_YAML = """pin:
  provider: opencode-go
  model: deepseek-v4.1-flash
  pinned_at: "2026-12-10"
  reason: test
history:
  - {date: "2026-12-10", provider: opencode-go, model: deepseek-v4.1-flash}
"""
GOOD = {"name": "deepseek-v4.1-flash", "provider": "opencode-go"}


class PinFixture(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.root = Path(self._dir.name)
        self.pin = self.root / "pin.yaml"
        self.pin.write_text(PIN_YAML, encoding="utf-8")


class EnforcePin(PinFixture):
    def run_enforce(self, model):
        with redirect_stdout(io.StringIO()) as out:
            try:
                pin_mod.enforce_pin(self.root, "t", "2026-12-13", model, stage="before-collect", pin_path=self.pin)
            except pin_mod.ModelPinError:
                return out.getvalue(), True
        return out.getvalue(), False

    def test_matching_model_passes_and_writes_nothing(self):
        _, stopped = self.run_enforce(GOOD)
        self.assertFalse(stopped)
        self.assertFalse((self.root / pin_mod.ALERTS_RELATIVE).exists())

    def test_other_model_stops_and_appends_one_alert_line(self):
        for _ in range(2):
            output, stopped = self.run_enforce({"name": "kimi-k2.7-code", "provider": "opencode-go"})
            self.assertTrue(stopped)
            self.assertIn("想定外の分類モデル", output)
        lines = (self.root / pin_mod.ALERTS_RELATIVE).read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 2)  # 追記専用
        entry = json.loads(lines[0])
        self.assertEqual(entry["expected"]["model"], "deepseek-v4.1-flash")
        self.assertEqual(entry["actual"]["model"], "kimi-k2.7-code")

    def test_other_provider_stops(self):
        self.assertTrue(self.run_enforce({"name": "deepseek-v4.1-flash", "provider": "openrouter"})[1])

    def test_none_and_mixed_stop(self):
        for model in (None, {"name": None}, {"name": "mixed", "provider": "opencode-go"}):
            self.assertTrue(self.run_enforce(model)[1], model)

    def test_missing_pin_file_stops(self):
        self.pin.unlink()
        with self.assertRaises(pin_mod.ModelPinError):
            pin_mod.load_pin(self.pin)

    def test_real_pin_file_is_valid(self):
        self.assertEqual(pin_mod.load_pin()["model"], "deepseek-v4.1-flash")


class NamedModelRequired(unittest.TestCase):
    def report(self, name, date="2026-12-13"):
        value = full_report(5)
        value["date"] = date
        value["provenance"]["model"] = {"name": name, "provider": "opencode-go"}
        return value

    def test_mixed_and_none_fail_from_cutoff(self):
        for name in ("mixed", "None", "unknown"):
            problems = provenance_verifier._missing_provenance(self.report(name), date="2026-12-13")
            self.assertTrue(any("mixed・None は不可" in p for p in problems), name)
        value = self.report(None)
        self.assertTrue(provenance_verifier._missing_provenance(value, date="2026-12-13"))

    def test_real_name_passes(self):
        self.assertEqual(provenance_verifier._missing_provenance(self.report("deepseek-v4.1-flash"), date="2026-12-13"), [])

    def test_existing_mixed_waves_before_cutoff_are_left_alone(self):
        self.assertEqual(provenance_verifier._missing_provenance(self.report("mixed", "2026-12-02"), date="2026-12-02"), [])


class VerifyPinAgainstReports(PinFixture):
    def write(self, topic, date, name, new=5):
        path = self.root / "pub" / topic / date
        path.mkdir(parents=True)
        (path / "report.json").write_text(json.dumps(
            {"new": new, "provenance": {"model": {"name": name}}}), encoding="utf-8")

    def test_repository_is_consistent(self):
        self.assertEqual(verifier.check(), [])

    def test_wrong_model_after_pin_is_reported_and_right_one_passes(self):
        self.write("t", "2026-12-10", "deepseek-v4.1-flash")
        self.write("t", "2026-12-11", "kimi-k2.7-code")
        self.write("t", "2026-12-12", "deepseek-v4.1-flash", new=0)
        failures = verifier.check(self.pin, self.root / "pub", {})
        self.assertEqual(len(failures), 1)
        self.assertIn("2026-12-11", failures[0])

    def test_pin_change_requires_model_break_record(self):
        self.pin.write_text(PIN_YAML.replace("pinned_at: \"2026-12-10\"", "pinned_at: \"2026-12-20\"").replace(
            "history:\n", "history:\n  - {date: \"2026-12-01\", provider: opencode-go, model: old-model}\n").replace(
            '{date: "2026-12-10"', '{date: "2026-12-20"'), encoding="utf-8")
        self.write("t", "2026-12-05", "old-model")
        self.write("t", "2026-12-21", "deepseek-v4.1-flash")
        themes = {"t": {"model_breaks": {"stance": ["2026-12-21"], "issue": []}}}
        failures = verifier.check(self.pin, self.root / "pub", themes)
        self.assertEqual(len(failures), 1)
        self.assertIn("issue", failures[0])
        themes["t"]["model_breaks"]["issue"] = ["2026-12-21"]
        self.assertEqual(verifier.check(self.pin, self.root / "pub", themes), [])

    def test_pin_and_history_tail_must_agree(self):
        self.pin.write_text(PIN_YAML.replace("model: deepseek-v4.1-flash\n  pinned_at", "model: other\n  pinned_at"), encoding="utf-8")
        self.assertTrue(any("末尾が一致しません" in f for f in verifier.check(self.pin, self.root / "pub", {})))


if __name__ == "__main__":
    unittest.main()
