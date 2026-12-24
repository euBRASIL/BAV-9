from __future__ import annotations

import hashlib
import json
from bisect import bisect_right
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING, localcontext
from functools import lru_cache
from itertools import islice, product
from math import prod

DIGIT_COUNT = 80
MAX_NONCE_VALUE = 10**DIGIT_COUNT - 1
QUARTER_SPACE_BOUNDARY = MAX_NONCE_VALUE // 4
TRACK_COUNT = 20
SECTORS_PER_TRACK = 40
BIN_COUNT = TRACK_COUNT * SECTORS_PER_TRACK
WEIGHT_STEP_SCALED = 9_000_000
WEIGHT_SCALE = 10_000_000_000
ZERO_HASH = "0" * 64
SECP256K1_FIELD_P = 2**256 - 2**32 - 977
SECP256K1_GROUP_N = (
    0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
)
SECP256K1_GENERATOR = (
    0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
    0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8,
)
IANGULAR_FIXED_PREFIX = 11
IANGULAR_SUBWEIGHTS = (
    11, 5792, 892, 3731, 6195, 4235, 7098, 5008, 6879, 785,
    3269, 9846, 6564, 564, 394, 5758, 4007, 9088, 3467, 1663,
)
IANGULAR_INACTIVE_LEADING_QUADRANTS = (
    2, 0, 1, 0, 0, 0, 0, 0, 0, 1,
    0, 0, 0, 1, 1, 0, 0, 0, 0, 0,
)


@dataclass(frozen=True)
class MagnitudeClass:
    magnitude_bcd: str
    value: int
    bin_index: int
    track: int
    sector: int
    quadrant: int
    angle_tenths_degree: int
    log_feature: float


@dataclass
class Block:
    index: int
    previous_hash: str
    payload: dict[str, object]
    block_hash: str

    def as_dict(self) -> dict[str, object]:
        return {
            "index": self.index,
            "previous_hash": self.previous_hash,
            "payload": self.payload,
            "hash": self.block_hash,
        }


@lru_cache(maxsize=1)
def _log_bin_thresholds() -> tuple[int, ...]:
    thresholds = []
    with localcontext() as context:
        context.prec = 120
        for bin_index in range(BIN_COUNT + 1):
            if bin_index % 10 == 0:
                threshold = 10 ** (bin_index // 10)
            else:
                exponent = Decimal(bin_index) / Decimal(10)
                exact_threshold = Decimal(10) ** exponent
                threshold = int(
                    exact_threshold.to_integral_value(rounding=ROUND_CEILING)
                )
            thresholds.append(threshold)
    return tuple(thresholds)


def _parse_magnitude(magnitude_bcd: str) -> int:
    if len(magnitude_bcd) != DIGIT_COUNT:
        raise ValueError(f"magnitude must contain exactly {DIGIT_COUNT} digits")
    if any(character < "0" or character > "9" for character in magnitude_bcd):
        raise ValueError("magnitude must contain ASCII decimal digits only")
    return int(magnitude_bcd)


def classify_magnitude(magnitude_bcd: str) -> MagnitudeClass:
    value = _parse_magnitude(magnitude_bcd)
    if value == 0:
        bin_index = 0
        log_feature = 0.0
    else:
        bin_index = bisect_right(_log_bin_thresholds(), value) - 1
        with localcontext() as context:
            context.prec = 120
            log10_value = Decimal(value).ln() / Decimal(10).ln()
            log_feature = float(log10_value / Decimal(80))

    return MagnitudeClass(
        magnitude_bcd=magnitude_bcd,
        value=value,
        bin_index=bin_index,
        track=bin_index // SECTORS_PER_TRACK + 1,
        sector=bin_index % SECTORS_PER_TRACK + 1,
        quadrant=bin_index // 10 + 1,
        angle_tenths_degree=((bin_index + 1) * 9) % 7200,
        log_feature=log_feature,
    )


def iter_iangular_nonces() -> Iterator[MagnitudeClass]:
    for digit in range(1, 10):
        yield classify_magnitude(str(digit) * DIGIT_COUNT)

    for repeated_digits in (1, 3):
        for first in range(1, 9):
            for second in range(first + 1, 10):
                pattern = str(first) + str(second) * repeated_digits
                magnitude_bcd = pattern * (DIGIT_COUNT // len(pattern))
                yield classify_magnitude(magnitude_bcd)


def iter_iangular_nonces_below_quarter() -> Iterator[MagnitudeClass]:
    thresholds = _log_bin_thresholds()
    for quadrant in range(1, 81):
        first_bin = (quadrant - 1) * 10
        lower = 0 if quadrant == 1 else thresholds[first_bin]
        upper = min(
            thresholds[quadrant * 10] - 1,
            QUARTER_SPACE_BOUNDARY,
        )
        if lower > upper:
            raise ArithmeticError(f"no nonce available for quadrant Q{quadrant}")

        value = (lower + upper) // 2
        nonce = classify_magnitude(f"{value:0{DIGIT_COUNT}d}")
        if nonce.quadrant != quadrant:
            raise ArithmeticError(f"generated nonce did not map to Q{quadrant}")
        if 2 * nonce.value >= MAX_NONCE_VALUE:
            raise ArithmeticError("quarter-space nonce exceeded half-space bound")
        yield nonce


def _build_weight_nonce_matrix(
    magnitude_bcd: str, subweights: list[int]
) -> list[list[int]]:
    _parse_magnitude(magnitude_bcd)
    if len(subweights) != TRACK_COUNT:
        raise ValueError(f"exactly {TRACK_COUNT} subweights are required")
    if any(
        not isinstance(weight, int) or isinstance(weight, bool) or weight <= 0
        for weight in subweights
    ):
        raise ValueError("subweights must be positive integers")

    return [
        [
            int(magnitude_bcd[track * 4 + quadrant]) * subweights[track]
            for quadrant in range(4)
        ]
        for track in range(TRACK_COUNT)
    ]


def decode_iangular_nonce(nonce_decimal80: str) -> tuple[int, ...]:
    _parse_magnitude(nonce_decimal80)
    choices = tuple(
        int(nonce_decimal80[offset : offset + 4])
        for offset in range(0, DIGIT_COUNT, 4)
    )
    if any(choice >= SECTORS_PER_TRACK for choice in choices):
        raise ValueError("each four-digit IAngular block must encode 0000..0039")
    return choices


def vedic_multiply_4digit(left: int, right: int) -> int:
    for operand in (left, right):
        if (
            not isinstance(operand, int)
            or isinstance(operand, bool)
            or not 0 <= operand <= 9999
        ):
            raise ValueError(
                "Vedic multiplication operands must be integers from 0 to 9999"
            )

    left_digits = tuple(int(digit) for digit in f"{left:04d}"[::-1])
    right_digits = tuple(int(digit) for digit in f"{right:04d}"[::-1])
    result_digits: list[int] = []
    carry = 0
    for diagonal in range(8):
        partial_sum = carry + sum(
            left_digits[left_index] * right_digits[diagonal - left_index]
            for left_index in range(4)
            if 0 <= diagonal - left_index < 4
        )
        result_digits.append(partial_sum % 10)
        carry = partial_sum // 10
    if carry:
        raise ArithmeticError("four-digit Vedic product exceeded eight digits")
    return int("".join(str(digit) for digit in reversed(result_digits)))


def evaluate_iangular_choices(choices: Sequence[int]) -> dict[str, object]:
    if len(choices) != TRACK_COUNT:
        raise ValueError(f"exactly {TRACK_COUNT} base-40 choices are required")
    if any(
        not isinstance(choice, int)
        or isinstance(choice, bool)
        or not 0 <= choice < SECTORS_PER_TRACK
        for choice in choices
    ):
        raise ValueError("each base-40 choice must be an integer from 0 to 39")

    nonce_decimal80 = "".join(f"{choice:04d}" for choice in choices)
    selections: list[dict[str, object]] = []
    total_contribution = 0
    for track_index, choice in enumerate(choices):
        quadrant_in_track = choice // 10
        quadrant = track_index * 4 + quadrant_in_track + 1
        active = (
            quadrant_in_track
            >= IANGULAR_INACTIVE_LEADING_QUADRANTS[track_index]
        )
        base_weight_scaled = (
            track_index * SECTORS_PER_TRACK + choice + 1
        ) * WEIGHT_STEP_SCALED
        contribution = (
            IANGULAR_SUBWEIGHTS[track_index] * base_weight_scaled
            if active
            else 0
        )
        total_contribution += contribution
        selections.append(
            {
                "angular_house": track_index + 1,
                "choice_base40": choice,
                "quadrant": quadrant,
                "sector": choice + 1,
                "active": active,
                "subweight": IANGULAR_SUBWEIGHTS[track_index],
                "base40_block_decimal": f"{choice:04d}",
                "vedic_subweight_product_decimal8": (
                    f"{vedic_multiply_4digit(choice, IANGULAR_SUBWEIGHTS[track_index]):08d}"
                ),
                "base_weight_scaled": str(base_weight_scaled),
                "contribution_scaled": str(contribution),
            }
        )

    return {
        "algorithm": "iangular-base40-v1",
        "nonce_decimal80": nonce_decimal80,
        "choices_base40": list(choices),
        "subweights": list(IANGULAR_SUBWEIGHTS),
        "inactive_leading_quadrants": list(
            IANGULAR_INACTIVE_LEADING_QUADRANTS
        ),
        "scale": str(WEIGHT_SCALE),
        "selections": selections,
        "total_contribution_scaled": str(total_contribution),
    }


def _secp256k1_y_for_x(x: int) -> int | None:
    if not 0 <= x < SECP256K1_FIELD_P:
        raise ValueError("x must be a canonical secp256k1 field element")
    rhs = (pow(x, 3, SECP256K1_FIELD_P) + 7) % SECP256K1_FIELD_P
    if rhs == 0:
        return 0
    if pow(rhs, (SECP256K1_FIELD_P - 1) // 2, SECP256K1_FIELD_P) != 1:
        return None

    y = pow(rhs, (SECP256K1_FIELD_P + 1) // 4, SECP256K1_FIELD_P)
    if pow(y, 2, SECP256K1_FIELD_P) != rhs:
        raise ArithmeticError("secp256k1 square-root verification failed")
    return min(y, SECP256K1_FIELD_P - y)


def _jacobian_double(
    point: tuple[int, int, int],
) -> tuple[int, int, int]:
    x, y, z = point
    if z == 0 or y == 0:
        return (0, 1, 0)

    p = SECP256K1_FIELD_P
    yy = y * y % p
    yyyy = yy * yy % p
    s = 4 * x * yy % p
    m = 3 * x * x % p
    x3 = (m * m - 2 * s) % p
    y3 = (m * (s - x3) - 8 * yyyy) % p
    z3 = 2 * y * z % p
    return x3, y3, z3


def _jacobian_add(
    left: tuple[int, int, int], right: tuple[int, int, int]
) -> tuple[int, int, int]:
    x1, y1, z1 = left
    x2, y2, z2 = right
    if z1 == 0:
        return right
    if z2 == 0:
        return left

    p = SECP256K1_FIELD_P
    z1z1 = z1 * z1 % p
    z2z2 = z2 * z2 % p
    u1 = x1 * z2z2 % p
    u2 = x2 * z1z1 % p
    s1 = y1 * z2 * z2z2 % p
    s2 = y2 * z1 * z1z1 % p
    if u1 == u2:
        return _jacobian_double(left) if s1 == s2 else (0, 1, 0)

    h = (u2 - u1) % p
    i = (2 * h) ** 2 % p
    j = h * i % p
    r = 2 * (s2 - s1) % p
    v = u1 * i % p
    x3 = (r * r - j - 2 * v) % p
    y3 = (r * (v - x3) - 2 * s1 * j) % p
    z3 = ((z1 + z2) ** 2 - z1z1 - z2z2) * h % p
    return x3, y3, z3


def scalar_multiply_secp256k1(scalar: int) -> tuple[int, int, int]:
    """Variable-time reference multiplication; do not use with secret scalars."""
    if (
        not isinstance(scalar, int)
        or isinstance(scalar, bool)
        or not 0 <= scalar < SECP256K1_GROUP_N
    ):
        raise ValueError("scalar must be an integer in the range 0..n-1")
    if scalar == 0:
        return (0, 1, 0)

    result = (0, 1, 0)
    addend = (*SECP256K1_GENERATOR, 1)
    remaining = scalar
    while remaining:
        if remaining & 1:
            result = _jacobian_add(result, addend)
        addend = _jacobian_double(addend)
        remaining >>= 1
    return result


def weight_geometry() -> dict[str, object]:
    quadrant_weights = []
    for quadrant in range(1, 81):
        first = (quadrant - 1) * 10 + 1
        last = quadrant * 10
        weight_units = sum(range(first, last + 1)) * WEIGHT_STEP_SCALED
        quadrant_weights.append(str(weight_units))

    track_weights = []
    for track in range(1, TRACK_COUNT + 1):
        first = (track - 1) * SECTORS_PER_TRACK + 1
        last = track * SECTORS_PER_TRACK
        weight_units = sum(range(first, last + 1)) * WEIGHT_STEP_SCALED
        track_weights.append(str(weight_units))

    total_weight = sum(range(1, BIN_COUNT + 1)) * WEIGHT_STEP_SCALED
    return {
        "weight_count": BIN_COUNT,
        "step_scaled": str(WEIGHT_STEP_SCALED),
        "scale": str(WEIGHT_SCALE),
        "total_scaled": str(total_weight),
        "quadrant_subtotals_scaled": quadrant_weights,
        "track_subtotals_scaled": track_weights,
    }


class OnlineCentroidClassifier:
    """Small online baseline that learns one centroid per observed log bin."""

    def __init__(self) -> None:
        self._centroids: dict[int, tuple[int, float]] = {}
        self.samples_seen = 0

    def predict(self, feature: float) -> int | None:
        if not self._centroids:
            return None
        return min(
            self._centroids,
            key=lambda label: (abs(feature - self._centroids[label][1]), label),
        )

    def update(self, feature: float, label: int) -> int:
        count, mean = self._centroids.get(label, (0, 0.0))
        count += 1
        mean += (feature - mean) / count
        self._centroids[label] = (count, mean)
        self.samples_seen += 1
        return count


def _block_hash(index: int, previous_hash: str, payload: dict[str, object]) -> str:
    contents = json.dumps(
        {
            "index": index,
            "previous_hash": previous_hash,
            "payload": payload,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("ascii")
    return hashlib.sha256(contents).hexdigest()


class BlockchainSimulation:
    """In-memory, hash-linked ledger with one online model update per launch."""

    def __init__(self) -> None:
        self.blocks: list[Block] = []
        self.model = OnlineCentroidClassifier()
        self.geometry = weight_geometry()
        self._append_block({"kind": "genesis", "version": "BAV9-SIM-1"})

    def _append_block(self, payload: dict[str, object]) -> Block:
        index = len(self.blocks)
        previous_hash = self.blocks[-1].block_hash if self.blocks else ZERO_HASH
        block = Block(
            index=index,
            previous_hash=previous_hash,
            payload=payload,
            block_hash=_block_hash(index, previous_hash, payload),
        )
        self.blocks.append(block)
        return block

    def launch(self, magnitude_bcd: str) -> Block:
        magnitude = classify_magnitude(magnitude_bcd)
        weight_round = self.model.samples_seen + 1
        subweights = [weight_round] * TRACK_COUNT
        weight_nonce_matrix = _build_weight_nonce_matrix(
            magnitude_bcd, subweights
        )
        predicted_before_training = self.model.predict(magnitude.log_feature)
        samples_for_class = self.model.update(
            magnitude.log_feature, magnitude.bin_index
        )

        payload: dict[str, object] = {
            "kind": "launch",
            "magnitude_bcd": magnitude_bcd,
            "magnitude_id_hex": format(magnitude.value, "067x"),
            "classification": {
                "bin": magnitude.bin_index,
                "track": magnitude.track,
                "sector": magnitude.sector,
                "quadrant": magnitude.quadrant,
                "angle_tenths_degree": magnitude.angle_tenths_degree,
            },
            "weight_geometry": self.geometry,
            "weight_nonce": {
                "round": weight_round,
                "subweights": subweights,
                "quadrants_per_subweight": 4,
                "digit_order": "Q1_most_significant",
                "matrix": weight_nonce_matrix,
            },
            "ai_update": {
                "algorithm": "online-nearest-centroid-v1",
                "feature_log10_normalized": format(magnitude.log_feature, ".17g"),
                "prediction_before_training": predicted_before_training,
                "target_bin": magnitude.bin_index,
                "prediction_correct": (
                    None
                    if predicted_before_training is None
                    else predicted_before_training == magnitude.bin_index
                ),
                "samples_seen": self.model.samples_seen,
                "samples_for_target_bin": samples_for_class,
            },
        }
        return self._append_block(payload)

    def launch_iangular(self, choices: Sequence[int]) -> Block:
        candidate = evaluate_iangular_choices(choices)
        return self._append_block(
            {
                "kind": "iangular_candidate",
                "iangular": candidate,
            }
        )

    def launch_iangular_scalar_point(self, choices: Sequence[int]) -> Block:
        candidate = evaluate_iangular_choices(choices)
        scalar = int(candidate["nonce_decimal80"])
        point = scalar_multiply_secp256k1(scalar)
        return self._append_block(
            {
                "kind": "iangular_scalar_point",
                "iangular": candidate,
                "scalar_hex": format(scalar, "064x"),
                "curve_point": {
                    "curve": "secp256k1",
                    "coordinates": "jacobian",
                    "x": format(point[0], "064x"),
                    "y": format(point[1], "064x"),
                    "z": format(point[2], "064x"),
                },
            }
        )

    def mine_iangular_curve_point(self, max_attempts: int = 1_000_000) -> Block:
        if (
            not isinstance(max_attempts, int)
            or isinstance(max_attempts, bool)
            or max_attempts <= 0
        ):
            raise ValueError("max_attempts must be a positive integer")

        choices_by_house = (
            (IANGULAR_FIXED_PREFIX,),
            *tuple(
                range(10 * inactive_quadrants, SECTORS_PER_TRACK)
                for inactive_quadrants in IANGULAR_INACTIVE_LEADING_QUADRANTS[1:]
            ),
        )
        search_space_size = prod(len(choices) for choices in choices_by_house)
        for attempts, choices in enumerate(
            islice(product(*choices_by_house), max_attempts),
            start=1,
        ):
            nonce_decimal80 = "".join(f"{choice:04d}" for choice in choices)
            x = int(nonce_decimal80)
            y = _secp256k1_y_for_x(x)
            if y is None:
                continue

            candidate = evaluate_iangular_choices(choices)
            return self._append_block(
                {
                    "kind": "iangular_curve_point",
                    "mining": {
                        "attempts": attempts,
                        "max_attempts": max_attempts,
                        "search_space_size": str(search_space_size),
                        "search": "lexicographic-valid-base40-choices-prefix-0011",
                        "fixed_prefix_decimal": "0011",
                        "criterion": "x^3 + 7 is a quadratic residue modulo secp256k1 p",
                    },
                    "iangular": candidate,
                    "curve_point": {
                        "curve": "secp256k1",
                        "coordinates": "jacobian",
                        "x": format(x, "064x"),
                        "y": format(y, "064x"),
                        "z": format(1, "064x"),
                    },
                }
            )

        raise ValueError(
            f"no valid secp256k1 x-coordinate found in {max_attempts} attempts"
        )

    def validate_chain(self) -> bool:
        previous_hash = ZERO_HASH
        for expected_index, block in enumerate(self.blocks):
            if block.index != expected_index or block.previous_hash != previous_hash:
                return False
            if block.block_hash != _block_hash(
                block.index, block.previous_hash, block.payload
            ):
                return False
            previous_hash = block.block_hash
        return bool(self.blocks)
