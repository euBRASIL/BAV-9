import unittest

from blockchain_sim import BlockchainSimulation, classify_magnitude, weight_geometry


def magnitude(value: int) -> str:
    return f"{value:080d}"


class MagnitudeClassificationTests(unittest.TestCase):
    def test_logarithmic_geometry_boundaries(self) -> None:
        zero = classify_magnitude("0" * 80)
        self.assertEqual((zero.bin_index, zero.track, zero.sector), (0, 1, 1))

        first_of_second_track = classify_magnitude(magnitude(10**4))
        self.assertEqual(
            (
                first_of_second_track.bin_index,
                first_of_second_track.track,
                first_of_second_track.sector,
            ),
            (40, 2, 1),
        )

        maximum = classify_magnitude("9" * 80)
        self.assertEqual(
            (maximum.bin_index, maximum.track, maximum.sector),
            (799, 20, 40),
        )
        self.assertEqual(maximum.angle_tenths_degree, 0)

    def test_rejects_non_80_digit_or_non_ascii_input(self) -> None:
        with self.assertRaises(ValueError):
            classify_magnitude("1")
        with self.assertRaises(ValueError):
            classify_magnitude("0" * 79 + "x")
        with self.assertRaises(ValueError):
            classify_magnitude("0" * 79 + "１")


class WeightGeometryTests(unittest.TestCase):
    def test_group_subtotals_partition_the_ramp(self) -> None:
        geometry = weight_geometry()
        total = int(geometry["total_scaled"])
        quadrants = [int(value) for value in geometry["quadrant_subtotals_scaled"]]
        tracks = [int(value) for value in geometry["track_subtotals_scaled"]]

        self.assertEqual(len(quadrants), 80)
        self.assertEqual(len(tracks), 20)
        self.assertEqual(sum(quadrants), total)
        self.assertEqual(sum(tracks), total)
        self.assertTrue(all(left < right for left, right in zip(quadrants, quadrants[1:])))
        self.assertTrue(all(left < right for left, right in zip(tracks, tracks[1:])))


class BlockchainSimulationTests(unittest.TestCase):
    def test_each_launch_trains_model_and_extends_chain(self) -> None:
        simulation = BlockchainSimulation()
        first = simulation.launch(magnitude(1))
        second = simulation.launch(magnitude(1))

        self.assertEqual(len(simulation.blocks), 3)
        self.assertEqual(first.index, 1)
        self.assertEqual(second.index, 2)
        self.assertNotEqual(first.block_hash, second.block_hash)
        self.assertEqual(first.payload["magnitude_id_hex"], second.payload["magnitude_id_hex"])
        self.assertIsNone(first.payload["ai_update"]["prediction_before_training"])
        self.assertTrue(second.payload["ai_update"]["prediction_correct"])
        self.assertEqual(second.payload["ai_update"]["samples_seen"], 2)
        self.assertTrue(simulation.validate_chain())

    def test_detects_tampering(self) -> None:
        simulation = BlockchainSimulation()
        block = simulation.launch(magnitude(123))
        block.payload["magnitude_bcd"] = magnitude(124)
        self.assertFalse(simulation.validate_chain())


if __name__ == "__main__":
    unittest.main()
