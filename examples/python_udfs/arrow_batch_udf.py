"""
Example: Python Arrow Batch UDF

Demonstrates a Python UDF that processes PyArrow arrays directly
for higher throughput. Arrow UDFs operate on columnar batches
rather than individual values.

Usage in SQL:
    SELECT normalize_score(raw_score) FROM predictions;

Source pattern: arroyo-udf-python/python/arroyo_udf.py (arrow_udf)
"""

import pyarrow as pa
import pyarrow.compute as pc
from arroyo_udf import arrow_udf


@arrow_udf
def normalize_score(scores: pa.Array) -> pa.Array:
    """Normalize scores to the 0-1 range using min-max scaling.

    Operates on full PyArrow arrays for vectorized performance.
    Falls back to returning zeros if the input is empty or
    all values are identical.

    Args:
        scores: PyArrow array of float64 scores.

    Returns:
        PyArrow array of normalized float64 scores.
    """
    if len(scores) == 0:
        return scores

    min_val = pc.min(scores).as_py()
    max_val = pc.max(scores).as_py()

    if min_val == max_val:
        return pa.array([0.0] * len(scores), type=pa.float64())

    range_val = max_val - min_val
    shifted = pc.subtract(scores, min_val)
    normalized = pc.divide(shifted, range_val)

    return normalized
