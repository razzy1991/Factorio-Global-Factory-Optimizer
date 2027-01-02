import unittest

from .extract import LAYERS
from .preview_map import masks, normalize


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.data = {layer: {} for layer in LAYERS}
        self.data.update(
            format_version=2, exporter_version="0.5.0",
            bounds=dict(left_top=dict(x=-32, y=0), right_bottom=dict(x=32, y=32)),
            generated_chunks=[dict(x=-1, y=0)], chunks_scanned=1, chunks_missing=1,
            enemy_spawners={}, water_runs=[dict(x=-32, y=0, n=2)],
            resources=[dict(x=-3.5, y=2.5, name="iron-ore", amount=42)],
            structures=[dict(name="furnace", box=[-14, 5, -12, 7])],
            rails=[dict(name="straight-rail", box=[-24, 20, -22, 22])])

    def test_world_coordinates_and_protection(self):
        world = normalize(self.data)
        self.assertEqual(world["resources"][0], dict(x=-4, y=2, name="iron-ore", amount=42))
        free, _ = masks(world, {})
        for x, y in ((0, 0), (-32, 0), (-4, 2), (-13, 6), (-23, 21)):
            self.assertFalse(free.rows[y] & (1 << (x + 32)))
        self.assertTrue(free.rows[0] & (1 << 2))

    def test_invalid_export(self):
        for key, value in (("chunks_scanned", 0), ("chunks_missing", 2),
                           ("generated_chunks", [dict(x=2, y=0)]),
                           ("generated_chunks", [dict(x=-1, y=0)] * 2)):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                normalize(dict(self.data, **{key: value}))
        for key in ("water_runs", "structures", "rails", "generated_chunks"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                normalize({k: v for k, v in self.data.items() if k != key})

    def test_older_coarse_export(self):
        world = normalize(dict(bounds=self.data["bounds"], generated_chunks=self.data["generated_chunks"],
                               water_cells={}, cell_size=8))
        free, _ = masks(world, {})
        self.assertEqual(free.rows[0], (1 << 32) - 1)
