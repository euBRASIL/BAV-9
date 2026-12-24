import unittest
from itertools import islice

from blockchain_sim import (
    BlockchainSimulation,
    classify_magnitude,
    decode_iangular_nonce,
    evaluate_iangular_choices,
    iter_iangular_nonces,
    iter_iangular_nonces_below_quarter,
    scalar_multiply_secp256k1,
    vedic_multiply_4digit,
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
    def test_vedic_four_digit_multiplication_matches_integer_product(self) -> None:
        operands = ((11, 11), (39, 9846), (9999, 9999), (0, 9088))
        for left, right in operands:
            with self.subTest(left=left, right=right):
                self.assertEqual(vedic_multiply_4digit(left, right), left * right)

        with self.assertRaises(ValueError):
            vedic_multiply_4digit(10_000, 1)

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

    def test_iangular_base40_choices_round_trip_and_apply_marked_weights(self) -> None:
        choices = [0] * 20
        choices[0] = 11
        choices[9] = 10
        candidate = evaluate_iangular_choices(choices)
        selections = candidate["selections"]

        self.assertEqual(len(candidate["nonce_decimal80"]), 80)
        self.assertEqual(
            decode_iangular_nonce(candidate["nonce_decimal80"]), tuple(choices)
        )
        self.assertEqual(selections[0]["active"], False)
        self.assertEqual(selections[0]["contribution_scaled"], "0")
        self.assertEqual(selections[0]["base40_block_decimal"], "0011")
        self.assertEqual(
            selections[0]["vedic_subweight_product_decimal8"], "00000121"
        )
        self.assertEqual(selections[9]["active"], True)
        self.assertEqual(selections[13]["active"], False)
        self.assertEqual(selections[14]["active"], False)
        self.assertGreater(int(candidate["total_contribution_scaled"]), 0)

    def test_iangular_rejects_out_of_range_and_invalid_nonce_blocks(self) -> None:
        with self.assertRaises(ValueError):
            evaluate_iangular_choices([0] * 19 + [40])
        with self.assertRaises(ValueError):
            decode_iangular_nonce("0040" + "0000" * 19)


class BlockchainSimulationTests(unittest.TestCase):
    def test_secp256k1_scalar_multiplication_handles_zero_and_generator(self) -> None:
        infinity = scalar_multiply_secp256k1(0)
        generator = scalar_multiply_secp256k1(1)

        self.assertEqual(infinity, (0, 1, 0))
        self.assertEqual(generator[2], 1)
        self.assertEqual(
            generator[:2],
            (
                0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
                0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8,
            ),
        )

    def test_secp256k1_scalar_multiplication_respects_group_order(self) -> None:
        field_prime = 2**256 - 2**32 - 977
        group_order = (
            0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
        )
        point = scalar_multiply_secp256k1(group_order - 1)
        z_inverse = pow(point[2], field_prime - 2, field_prime)
        affine_x = point[0] * z_inverse**2 % field_prime
        affine_y = point[1] * z_inverse**3 % field_prime

        self.assertEqual(
            affine_x,
            0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
        )
        self.assertEqual(
            affine_y,
            field_prime
            - 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8,
        )
        with self.assertRaises(ValueError):
            scalar_multiply_secp256k1(group_order)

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

    def test_iangular_candidate_is_recorded_in_hash_linked_block(self) -> None:
        simulation = BlockchainSimulation()
        block = simulation.launch_iangular([0] * 20)

        self.assertEqual(block.payload["kind"], "iangular_candidate")
        self.assertEqual(len(block.payload["iangular"]["nonce_decimal80"]), 80)
        self.assertTrue(simulation.validate_chain())

    def test_iangular_scalar_multiplication_is_recorded_in_block(self) -> None:
        simulation = BlockchainSimulation()
        block = simulation.launch_iangular_scalar_point([11] + [0] * 19)
        point = block.payload["curve_point"]
        x, y, z = (int(point[key], 16) for key in ("x", "y", "z"))
        field_prime = 2**256 - 2**32 - 977

        self.assertEqual(block.payload["kind"], "iangular_scalar_point")
        self.assertEqual(point["coordinates"], "jacobian")
        self.assertNotEqual(z, 0)
        self.assertEqual((y * y - x * x * x - 7 * pow(z, 6, field_prime)) % field_prime, 0)
        self.assertTrue(simulation.validate_chain())

    def test_iangular_miner_records_a_valid_jacobian_secp256k1_point(self) -> None:
        field_prime = 2**256 - 2**32 - 977
        simulation = BlockchainSimulation()
        block = simulation.mine_iangular_curve_point(max_attempts=100)
        point = block.payload["curve_point"]
        x = int(point["x"], 16)
        y = int(point["y"], 16)
        z = int(point["z"], 16)

        self.assertEqual(block.payload["kind"], "iangular_curve_point")
        self.assertEqual(point["coordinates"], "jacobian")
        self.assertEqual(z, 1)
        self.assertEqual(block.payload["mining"]["fixed_prefix_decimal"], "0011")
        self.assertTrue(block.payload["iangular"]["nonce_decimal80"].startswith("0011"))
        self.assertFalse(block.payload["iangular"]["selections"][0]["active"])
        self.assertEqual(
            block.payload["iangular"]["selections"][0]["contribution_scaled"], "0"
        )
        self.assertEqual(
            block.payload["mining"]["search_space_size"],
            str(30**4 * 40**15),
        )
        self.assertLess(x, field_prime)
        self.assertEqual((y * y - x * x * x - 7) % field_prime, 0)
        self.assertGreaterEqual(block.payload["mining"]["attempts"], 1)
        self.assertTrue(simulation.validate_chain())

    def test_iangular_miner_rejects_nonpositive_attempt_limit(self) -> None:
        simulation = BlockchainSimulation()
        with self.assertRaises(ValueError):
            simulation.mine_iangular_curve_point(max_attempts=0)


if __name__ == "__main__":
    unittest.main()
