from dataclasses import dataclass
from datetime import date
from math import exp, log
from pathlib import Path
from typing import List, Sequence, Tuple

import numpy as np
import openpyxl

WORKBOOK_PATH = Path(__file__).with_name("MS_Index_Max_Quartiles.xlsx")


@dataclass(frozen=True)
class MSIndexPoint:
    date: date
    raw: float
    scaled: float


def running_geometric_mean(values: Sequence[float]) -> List[float]:
    """Expanding geometric mean, including the current observation."""
    means = []
    log_sum = 0.0
    for count, value in enumerate(values, start=1):
        if value <= 0:
            raise ValueError("MS index values must be positive")
        log_sum += log(value)
        means.append(exp(log_sum / count))
    return means


def scale_ms_index(values: Sequence[float]) -> List[float]:
    """Divide each raw MS index value by its as-of geometric mean."""
    return [
        value / benchmark
        for value, benchmark in zip(values, running_geometric_mean(values))
    ]


def quartile_levels(values: Sequence[float]) -> Tuple[float, float, float]:
    if not values:
        raise ValueError("at least one value is required")
    q25, q50, q75 = np.percentile(values, [25, 50, 75], method="linear")
    return float(q25), float(q50), float(q75)


def load_ms_index(workbook_path: Path = WORKBOOK_PATH) -> List[MSIndexPoint]:
    workbook = openpyxl.load_workbook(workbook_path, read_only=True, data_only=True)
    try:
        sheet = workbook["MS Index"]
        rows = sheet.iter_rows(values_only=True)
        headers = [str(header) if header is not None else "" for header in next(rows)]
        date_col = headers.index("Date")
        raw_col = headers.index("MS Index")
        scaled_col = headers.index("Scaled MS Index")
        points = []
        for row in rows:
            if row[date_col] is not None:
                points.append(
                    MSIndexPoint(
                        date.fromisoformat(str(row[date_col])[:10]),
                        float(row[raw_col]),
                        float(row[scaled_col]),
                    )
                )
        return points
    finally:
        workbook.close()
