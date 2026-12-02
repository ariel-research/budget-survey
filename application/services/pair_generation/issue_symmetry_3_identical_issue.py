"""Direct, consistency-based test of Issue Symmetry with three identical issues."""

import logging
from itertools import product
from typing import Dict, List, Set, Tuple

import numpy as np

from application.exceptions import UnsuitableForStrategyError
from application.services.pair_generation.base import PairGenerationStrategy
from application.translations import get_translation

logger = logging.getLogger(__name__)


class DirectIssueSymmetryStrategy(PairGenerationStrategy):
    """Generate paired comparisons whose rankings should survive issue rotations.

    The ideal allocation must contain exactly three equal components and one
    different component (e.g. ``[40, 20, 20, 20]``). The issue with the unique
    ideal amount is held fixed. Two deviation patterns are generated over the
    three equal issues; each pattern is then cyclically rotated over those
    issues, producing three comparisons per group. Four groups yield 12 pairs.

    A participant is consistent within a group when they choose the same
    underlying alternative (A or B) in all three rotations.
    """

    GROUP_COUNT = 4
    ROTATION_COUNT = 3
    EXPECTED_PAIRS = GROUP_COUNT * ROTATION_COUNT
    STEP = 5
    MIN_ALLOCATION = 5
    MAX_ALLOCATION = 95
    MAX_PAIR_ATTEMPTS = 10000

    def generate_pairs(
        self, user_vector: tuple, n: int = EXPECTED_PAIRS, vector_size: int = 4
    ) -> List[Dict]:
        """Generate 12 comparisons in four groups of three cyclic rotations."""
        if vector_size != 4 or len(user_vector) != 4:
            raise UnsuitableForStrategyError(
                get_translation("three_equal_issues_required_error", "messages")
            )
        self._validate_vector(user_vector, vector_size)
        if any(
            int(value) != value or int(value) % self.STEP != 0
            for value in user_vector
        ):
            raise UnsuitableForStrategyError(
                get_translation("three_equal_issues_required_error", "messages")
            )
        if n != self.EXPECTED_PAIRS:
            raise ValueError(
                f"{self.__class__.__name__} requires n={self.EXPECTED_PAIRS}; got {n}"
            )

        fixed_idx, equal_indices, equal_value = self._find_three_equal_issues(
            user_vector
        )
        if equal_value < 15:
            raise UnsuitableForStrategyError(
                get_translation("three_equal_issues_required_error", "messages")
            )

        pairs: List[Dict] = []
        used_group_patterns: Set[Tuple] = set()

        for group_number in range(1, self.GROUP_COUNT + 1):
            diff_a, diff_b = self._generate_base_difference_pair(
                user_vector=user_vector,
                equal_indices=equal_indices,
                equal_value=equal_value,
                used_group_patterns=used_group_patterns,
            )

            for rotation in range(self.ROTATION_COUNT):
                rotated_a = self._rotate_equal_issue_deviations(
                    diff_a, equal_indices, rotation
                )
                rotated_b = self._rotate_equal_issue_deviations(
                    diff_b, equal_indices, rotation
                )

                option_a = tuple(
                    int(value)
                    for value in (np.asarray(user_vector, dtype=int) + rotated_a)
                )
                option_b = tuple(
                    int(value)
                    for value in (np.asarray(user_vector, dtype=int) + rotated_b)
                )

                metadata = {
                    "strategy": self.get_strategy_name(),
                    "pair_type": "direct_issue_symmetry",
                    "group_number": group_number,
                    "rotation": rotation,
                    "fixed_issue_idx": fixed_idx,
                    "equal_issue_indices": list(equal_indices),
                    "option_a_differences": rotated_a.tolist(),
                    "option_b_differences": rotated_b.tolist(),
                }

                pairs.append(
                    {
                        f"Issue Symmetry A (group {group_number}, rotation {rotation})": option_a,
                        f"Issue Symmetry B (group {group_number}, rotation {rotation})": option_b,
                        "option1_differences": rotated_a.tolist(),
                        "option2_differences": rotated_b.tolist(),
                        "__metadata__": metadata,
                    }
                )

        if len(pairs) != self.EXPECTED_PAIRS:
            raise RuntimeError(
                f"Expected {self.EXPECTED_PAIRS} comparisons, generated {len(pairs)}"
            )

        self._log_pairs(pairs)
        return pairs

    def _find_three_equal_issues(
        self, user_vector: tuple
    ) -> Tuple[int, Tuple[int, int, int], int]:
        """Return the unique issue and the three indices sharing another value.

        This design intentionally requires exactly three equal components and
        one component with a different value. An all-equal four-vector belongs
        to a different experimental design and is rejected here.
        """
        values_to_indices: Dict[int, List[int]] = {}
        for index, value in enumerate(user_vector):
            values_to_indices.setdefault(int(value), []).append(index)

        triples = [
            indices for indices in values_to_indices.values() if len(indices) == 3
        ]
        singletons = [
            indices[0] for indices in values_to_indices.values() if len(indices) == 1
        ]

        if len(triples) != 1 or len(singletons) != 1:
            raise UnsuitableForStrategyError(
                get_translation("three_equal_issues_required_error", "messages")
            )

        equal_indices = tuple(sorted(triples[0]))
        fixed_idx = singletons[0]
        equal_value = int(user_vector[equal_indices[0]])
        return fixed_idx, equal_indices, equal_value

    def _candidate_deviation_triples(self, equal_value: int) -> List[Tuple[int, int, int]]:
        """Enumerate feasible 5-point deviation triples over equal issues."""
        min_delta = self.MIN_ALLOCATION - equal_value
        max_delta = self.MAX_ALLOCATION - equal_value
        allowed = list(range(min_delta, max_delta + 1, self.STEP))
        allowed_set = set(allowed)

        candidates = []
        for first, second in product(allowed, repeat=2):
            third = -(first + second)
            triple = (first, second, third)
            if (
                third in allowed_set
                and len(set(triple)) == 3
                and sum(triple) == 0
            ):
                candidates.append(triple)
        return candidates

    @staticmethod
    def _is_componentwise_closer(
        candidate: Tuple[int, ...], reference: Tuple[int, ...]
    ) -> bool:
        """Whether candidate is MDSP-closer to the peak than reference."""
        same_direction = all(a * b >= 0 for a, b in zip(candidate, reference))
        no_larger_deviation = all(
            abs(a) <= abs(b) for a, b in zip(candidate, reference)
        )
        strictly_closer_somewhere = any(
            abs(a) < abs(b) for a, b in zip(candidate, reference)
        )
        return same_direction and no_larger_deviation and strictly_closer_somewhere

    @classmethod
    def _is_mdsp_comparable(
        cls, diff_a: Tuple[int, ...], diff_b: Tuple[int, ...]
    ) -> bool:
        """Return True if either alternative is component-wise closer."""
        return cls._is_componentwise_closer(
            diff_a, diff_b
        ) or cls._is_componentwise_closer(diff_b, diff_a)

    @staticmethod
    def _absolute_canonical_form(diff: Tuple[int, ...]) -> Tuple[int, ...]:
        return tuple(sorted(abs(value) for value in diff))

    @staticmethod
    def _rotation_orbit_key(diff: Tuple[int, ...]) -> Tuple[int, ...]:
        rotations = (
            diff,
            (diff[2], diff[0], diff[1]),
            (diff[1], diff[2], diff[0]),
        )
        return min(rotations)

    def _generate_base_difference_pair(
        self,
        user_vector: tuple,
        equal_indices: Tuple[int, int, int],
        equal_value: int,
        used_group_patterns: Set[Tuple],
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Generate two distinct, feasible and MDSP-incomparable patterns."""
        candidates = self._candidate_deviation_triples(equal_value)
        if len(candidates) < 2:
            raise UnsuitableForStrategyError(
                get_translation("three_equal_issues_required_error", "messages")
            )

        user_array = np.asarray(user_vector, dtype=int)
        candidate_array = np.asarray(candidates, dtype=int)

        for _ in range(self.MAX_PAIR_ATTEMPTS):
            # Randomly sample two candidate triples. Requiring different
            # absolute canonical forms avoids pairs that are tied under
            # ordinary unweighted L_p distance models.
            indices = np.random.choice(len(candidates), size=2, replace=False)
            triple_a = tuple(int(v) for v in candidate_array[indices[0]])
            triple_b = tuple(int(v) for v in candidate_array[indices[1]])

            if self._absolute_canonical_form(triple_a) == self._absolute_canonical_form(
                triple_b
            ):
                continue
            if self._is_mdsp_comparable(triple_a, triple_b):
                continue

            diff_a = np.zeros(4, dtype=int)
            diff_b = np.zeros(4, dtype=int)
            diff_a[list(equal_indices)] = triple_a
            diff_b[list(equal_indices)] = triple_b

            if not self._verify_all_rotations(
                user_array, diff_a, diff_b, equal_indices
            ):
                continue

            # Treat a pair and its swapped version / cyclic rotations as the
            # same base design, so the four groups do not repeat one another.
            orbit_a = self._rotation_orbit_key(triple_a)
            orbit_b = self._rotation_orbit_key(triple_b)
            group_key = tuple(sorted((orbit_a, orbit_b)))
            if group_key in used_group_patterns:
                continue

            used_group_patterns.add(group_key)
            return diff_a, diff_b

        raise UnsuitableForStrategyError(
            get_translation("three_equal_issues_required_error", "messages")
        )

    def _rotate_equal_issue_deviations(
        self,
        differences: np.ndarray,
        equal_indices: Tuple[int, int, int],
        rotation: int,
    ) -> np.ndarray:
        """Cyclically rotate only the three equal-ideal issue components."""
        rotated = np.asarray(differences, dtype=int).copy()
        values = np.asarray(differences, dtype=int)[list(equal_indices)]
        rotated_values = np.roll(values, rotation)
        rotated[list(equal_indices)] = rotated_values
        return rotated

    def _verify_all_rotations(
        self,
        user_array: np.ndarray,
        diff_a: np.ndarray,
        diff_b: np.ndarray,
        equal_indices: Tuple[int, int, int],
    ) -> bool:
        """Check feasibility and structural constraints for all three rotations."""
        for rotation in range(self.ROTATION_COUNT):
            rotated_a = self._rotate_equal_issue_deviations(
                diff_a, equal_indices, rotation
            )
            rotated_b = self._rotate_equal_issue_deviations(
                diff_b, equal_indices, rotation
            )
            option_a = user_array + rotated_a
            option_b = user_array + rotated_b

            for option in (option_a, option_b):
                if (
                    np.any(option < self.MIN_ALLOCATION)
                    or np.any(option > self.MAX_ALLOCATION)
                    or int(np.sum(option)) != 100
                ):
                    return False

            if np.array_equal(option_a, option_b):
                return False

        return True

    def get_strategy_name(self) -> str:
        return "direct_issue_symmetry_test"

    def get_option_labels(self) -> Tuple[str, str]:
        return ("Alternative A", "Alternative B")

    def _get_metric_name(self, metric_type: str) -> str:
        return f"Direct Issue Symmetry {metric_type}"

    def get_table_columns(self) -> Dict[str, Dict]:
        return {
            "group_consistency": {
                "name": get_translation("group_consistency", "answers"),
                "type": "percentage",
                "highlight": True,
            }
        }
