from __future__ import annotations

import math
import unittest

from nlabsim.plots import (
    bar_plot,
    heatmap_plot,
    line_plot,
    network_plot,
    scatter_plot,
    validate_plots,
)


class PlotTests(unittest.TestCase):
    def test_all_five_plot_kinds_validate_and_are_copied(self) -> None:
        plots = [
            line_plot("line", "x", "y", "V", [{"name": "s", "points": [[0, 1]]}], "analysis"),
            scatter_plot("scatter", "x", "y", "V", [{"name": "s", "points": [[0, 1]]}], "analysis"),
            bar_plot("bar", "x", "y", "%", ["a"], [{"name": "s", "values": [1]}], "analysis"),
            heatmap_plot("map", "x", "y", "z", "r", ["c"], ["r"], [[0.5]], "analysis"),
            network_plot(
                "net",
                "node",
                "edge",
                "r",
                [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
                [{"source": "a", "target": "b", "weight": 0.5}],
                "analysis",
            ),
        ]
        copied = validate_plots(plots)
        self.assertEqual(
            {plot["kind"] for plot in copied},
            {"line", "scatter", "bar", "heatmap", "network"},
        )
        copied[0]["title"] = "changed"
        self.assertEqual(plots[0]["title"], "line")

    def test_plot_limits_and_nonfinite_values_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            line_plot(
                "too long",
                "x",
                "y",
                "V",
                [{"name": "s", "points": [[index, index] for index in range(513)]}],
                "analysis",
            )
        with self.assertRaises(ValueError):
            heatmap_plot("bad", "x", "y", "z", "r", ["c"], ["r"], [[math.nan]], "analysis")
        with self.assertRaises(ValueError):
            network_plot(
                "bad",
                "node",
                "edge",
                "r",
                [{"id": "a", "label": "A"}],
                [{"source": "a", "target": "missing", "weight": 1}],
                "analysis",
            )

    def test_plot_requires_nonblank_academic_analysis(self) -> None:
        with self.assertRaises(ValueError):
            line_plot(
                "line",
                "x",
                "y",
                "V",
                [{"name": "s", "points": [[0, 1]]}],
                "   ",
            )

    def test_heatmap_scale_semantics_and_bounds_are_validated(self) -> None:
        sequential = heatmap_plot(
            "counts",
            "predicted",
            "true",
            "count",
            "trials",
            ["a", "b"],
            ["a", "b"],
            [[3, 0], [1, 2]],
            "Confusion counts use a sequential scale because zero is a lower bound, not a midpoint.",
            scale="sequential",
            vmin=0,
            vmax=3,
        )
        self.assertEqual(sequential["scale"], "sequential")
        with self.assertRaisesRegex(ValueError, "跨越零点"):
            heatmap_plot(
                "invalid diverging",
                "x",
                "y",
                "value",
                "a.u.",
                ["x"],
                ["y"],
                [[1]],
                "A diverging scale requires negative and positive limits.",
                scale="diverging",
                vmin=0,
                vmax=1,
            )
        with self.assertRaisesRegex(ValueError, "同时提供"):
            heatmap_plot(
                "half bounded",
                "x",
                "y",
                "value",
                "a.u.",
                ["x"],
                ["y"],
                [[1]],
                "Explicit limits must be paired.",
                scale="sequential",
                vmin=0,
            )


if __name__ == "__main__":
    unittest.main()
