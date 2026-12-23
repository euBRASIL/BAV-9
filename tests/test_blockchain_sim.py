import unittest
from itertools import islice

from blockchain_sim import (
    BlockchainSimulation,
    classify_magnitude,
    iter_iangular_nonces,
    iter_iangular_nonces_below_quarter,
    weight_geometry,
)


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

    def test_iangular_nonce_patterns_convert_to_exact_80_digit_values(self) -> None:
        nonces = iter_iangular_nonces()
        first_candidates = list(islice(nonces, 11))

        self.assertEqual(first_candidates[0].value, int("1" * 80))
        self.assertEqual(first_candidates[8].value, int("9" * 80))
        self.assertEqual(first_candidates[9].value, int("12" * 40))
        self.assertEqual(first_candidates[10].value, int("13" * 40))

        quartet_candidates = list(islice(iter_iangular_nonces(), 45, 47))
        self.assertEqual(quartet_candidates[0].value, int("1222" * 20))
        self.assertEqual(quartet_candidates[1].value, int("1333" * 20))

    def test_iangular_quarter_limit_stays_below_half_and_maps_quadrants(self) -> None:
        candidates = list(iter_iangular_nonces_below_quarter())
        maximum = 10**80 - 1

        self.assertEqual(len(candidates), 80)
        self.assertTrue(all(nonce.value <= maximum // 4 for nonce in candidates))
        self.assertTrue(all(2 * nonce.value < maximum for nonce in candidates))
        self.assertEqual([nonce.quadrant for nonce in candidates], list(range(1, 81)))
        self.assertTrue(all(len(nonce.magnitude_bcd) == 80 for nonce in candidates))
        self.assertTrue(
            all(int(nonce.magnitude_bcd) == nonce.value for nonce in candidates)
        )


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
        self.assertEqual(first.payload["weight_nonce"]["subweights"], [1] * 20)
        self.assertEqual(second.payload["weight_nonce"]["subweights"], [2] * 20)
        self.assertTrue(simulation.validate_chain())

    def test_launch_records_reversible_20_by_4_weight_nonce_matrix(self) -> None:
        magnitude_bcd = magnitude(123)
        simulation = BlockchainSimulation()
        block = simulation.launch(magnitude_bcd)
        weight_nonce = block.payload["weight_nonce"]
        matrix = weight_nonce["matrix"]

        self.assertEqual(weight_nonce["quadrants_per_subweight"], 4)
        self.assertEqual(weight_nonce["digit_order"], "Q1_most_significant")
        self.assertEqual(len(matrix), 20)
        self.assertTrue(all(len(row) == 4 for row in matrix))
        recovered_digits = "".join(
            str(value // subweight)
            for row, subweight in zip(matrix, weight_nonce["subweights"])
            for value in row
        )
        self.assertEqual(recovered_digits, magnitude_bcd)
        self.assertTrue(
            all(
                value % subweight == 0
                for row, subweight in zip(matrix, weight_nonce["subweights"])
                for value in row
            )
        )

    def test_detects_tampering(self) -> None:
        simulation = BlockchainSimulation()
        block = simulation.launch(magnitude(123))
        block.payload["magnitude_bcd"] = magnitude(124)
        self.assertFalse(simulation.validate_chain())


if __name__ == "__main__":
    unittest.main()
