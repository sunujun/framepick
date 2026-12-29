import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

try:
    from . import verify_fold_qa as audit
except ImportError:
    import verify_fold_qa as audit


class FoldAudit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "report.json"
        cases = []
        # The third project pair is a healthy control and the first model abstains.
        for i, values in enumerate([
            (True, False, True, None), (False, False, False, True),
            (True, True, False, False), (False, False, False, False),
            (False, False, False, False), (False, False, False, False),
        ]):
            truth, common, special, ai = values
            sid = f"{i+1:03d}"
            images = {}
            for step in ("before", "after"):
                content = (sid + step).encode()
                self.path.with_name(f"{sid}-{step}.jpg").write_bytes(content)
                images[step] = hashlib.sha256(content).hexdigest()
            cases.append(dict(
                id=sid, scenario=f"step-{i//2}", version=("c9a4620", "4142daa")[i%2],
                truth=truth, images=images,
                checks=[dict(label="layout", source="common", passed=not common, detail=""),
                        dict(label="task", source="scenario", passed=not special, detail="")],
                ai=dict(defect=ai, reason="visual", ms=20), generic=dict(defect=common, ms=10),
                playwright=dict(defect=common or special, ms=10),
                assisted=dict(defect=common or bool(ai), ms=30),
                hybrid=dict(defect=common or special or bool(ai), ms=30),
            ))
        summary = dict(
            playwright=dict(tp=2, fp=0, tn=4, fn=0, recall=100, fpr=0),
            hybrid=dict(tp=2, fp=1, tn=3, fn=0, recall=100, fpr=25),
            generic=dict(tp=1, fp=0, tn=4, fn=1, recall=50, fpr=0),
            assisted=dict(tp=1, fp=1, tn=3, fn=1, recall=50, fpr=25),
            ai=dict(tp=0, fp=1, tn=3, fn=2, recall=0, fpr=25),
        )
        self.data = dict(mode="fold", status="complete", cases=cases, summary=summary)
        self.save(self.data)

    def save(self, data):
        self.path.write_text(json.dumps(data), encoding="utf-8")

    def test_recompute_cli_and_warn_on_control(self):
        proc = subprocess.run([sys.executable, "-BS", audit.__file__, str(self.path)],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result["summary"], self.data["summary"])
        self.assertIn("step-2", proc.stderr)

    def test_reject_inconsistent_values(self):
        for field, value in [
            ("version", "4142daa"), ("scenario", "unmatched"), ("id", "../001"),
            ("truth", 1), ("checks", []), ("ai", {"defect": "false", "ms": 1}),
        ]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                bad = deepcopy(self.data)
                bad["cases"][0][field] = value
                self.save(bad)
                audit.verify(self.path)
        for name in self.data["summary"]:
            with self.subTest(method=name), self.assertRaises(ValueError):
                bad = deepcopy(self.data)
                bad["summary"][name]["recall"] += 1
                self.save(bad)
                audit.verify(self.path)
            with self.subTest(method=name, check="decision"), self.assertRaises(ValueError):
                bad = deepcopy(self.data)
                bad["cases"][0][name]["defect"] = not bad["cases"][0][name]["defect"]
                self.save(bad)
                audit.verify(self.path)

    def test_empty_denominator_and_rounding(self):
        bad = self.data
        for row in bad["cases"]:
            row["truth"] = False
        for value in bad["summary"].values():
            value.update(tp=0, fp=value["fp"]+value["tp"], tn=value["tn"]+value["fn"],
                         fn=0, recall=None)
            value["fpr"] = round(value["fp"] * 100 / 6, 2)
        self.save(bad)
        result = audit.verify(self.path)
        self.assertEqual(result["summary"]["playwright"]["fpr"], 33.33)
        self.assertIsNone(result["summary"]["hybrid"]["recall"])

    def test_reject_tampered_screenshot(self):
        self.path.with_name("001-after.jpg").write_bytes(b"wrong")
        with self.assertRaisesRegex(ValueError, "001-after.jpg"):
            audit.verify(self.path)

    def test_dom_proof_and_timing(self):
        data=self.data
        for i,r in enumerate(data['cases']):
            r["probe"]=dict(defect=i==0,kind="scroll",plan_ms=5,ms=2)
            r["explored"]=dict(defect=r["truth"],ms=17)
            r["verified"]=dict(defect=r["truth"],ms=17)
        data["summary"].update(load_ms=4,browser_ms=2)
        for k in ("explored","verified"):
            data["summary"][k]=dict(data["summary"]["playwright"],total_ms=108)
        content=b"example"
        self.path.with_name("regression.mjs").write_bytes(content)
        data["regression"]=dict(sha256=hashlib.sha256(content).hexdigest(),generated=1,results=[
            dict(scenario="step-0",kind="scroll",before="fail",after="pass")])
        self.save(data)
        self.assertEqual(audit.verify(self.path)["summary"]["explored"]["tp"],2)
        for key in ("defect","ms"):
            bad=deepcopy(data)
            bad["cases"][0]["explored"][key]=False if key=="defect" else 100
            self.save(bad)
            with self.assertRaises(ValueError):
                audit.verify(self.path)
        self.save(data)
        self.path.with_name("regression.mjs").write_bytes(b"tamper")
        with self.assertRaises(ValueError):
            audit.verify(self.path)
