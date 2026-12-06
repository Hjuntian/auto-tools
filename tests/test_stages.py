import tempfile
import unittest
from pathlib import Path

from app.core.pipeline import Pipeline
from app.core.stages import Stage, StageGraph
from tests.helpers import product, profile
from tests.test_full_pipeline import source_file


class StageTests(unittest.TestCase):
    def test_topological_order_and_plugin_insertion(self):
        calls = []
        graph = StageGraph([Stage("b", lambda p, c: calls.append("b"), ("a",)), Stage("a", lambda p, c: calls.append("a"))])
        graph = graph.insert(Stage("custom", lambda p, c: calls.append("custom"), ("a",)), before="b")
        graph.run(product(), {}, lambda: None, lambda s, p: None)
        self.assertEqual(calls, ["a", "custom", "b"])

    def test_cycle_duplicate_and_missing_dependency_are_rejected(self):
        for stages in [[Stage("a", lambda p, c: None, ("b",)), Stage("b", lambda p, c: None, ("a",))],
                       [Stage("a", lambda p, c: None), Stage("a", lambda p, c: None)],
                       [Stage("a", lambda p, c: None, ("missing",))]]:
            with self.subTest(stages=stages):
                with self.assertRaises(ValueError): StageGraph(stages)

    def test_disabled_stage_is_recorded_and_reject_stops_graph(self):
        calls = []
        def reject(p, c): p.status = "rejected"
        graph = StageGraph([Stage("off", lambda p, c: calls.append("off"), enabled=False),
                            Stage("reject", reject, ("off",)), Stage("costly", lambda p, c: calls.append("costly"), ("reject",))])
        p = product(); graph.run(p, {}, lambda: None, lambda s, p: None)
        self.assertEqual(calls, [])
        self.assertIn("stage_disabled：off", p.warnings)

    def test_pipeline_custom_rule_runs_before_cloud(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = source_file(root)
            pipeline = Pipeline(profile(), root, demo=True)
            def custom(p, context): p.status = "rejected"; p.reasons.append("自定义供应商规则")
            pipeline.insert_stage(Stage("supplier", custom, ("pricing",)), before="enrich")
            result = pipeline.run(source, root / "out")
            self.assertEqual(result[0].status, "rejected")
            self.assertEqual(result[0].images, {})

    def test_profile_can_disable_a_stage_without_auto_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = source_file(root)
            config = profile(); config.pipeline_switches.disabled_stages = ["images"]
            result = Pipeline(config, root, demo=True).run(source, root / "out", "fast")
            self.assertEqual(result[0].status, "review")
            self.assertEqual(result[0].images, {})
            self.assertIn("stage_disabled：images", result[0].warnings)
