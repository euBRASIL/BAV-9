from __future__ import annotations

import hashlib
import json
from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING, localcontext
from functools import lru_cache

DIGIT_COUNT = 80
MAX_NONCE_VALUE = 10**DIGIT_COUNT - 1
QUARTER_SPACE_BOUNDARY = MAX_NONCE_VALUE // 4
TRACK_COUNT = 20
SECTORS_PER_TRACK = 40
BIN_COUNT = TRACK_COUNT * SECTORS_PER_TRACK
WEIGHT_STEP_SCALED = 9_000_000
WEIGHT_SCALE = 10_000_000_000
ZERO_HASH = "0" * 64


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
