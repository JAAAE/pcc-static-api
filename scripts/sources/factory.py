from __future__ import annotations

from .base import ProcurementSource
from .pcc_direct import PccDirectSource


def create_source(
    name: str = "pcc_direct",
    delay_min: float = 1.0,
    delay_max: float = 2.0,
) -> ProcurementSource:
    normalized = name.strip().lower()
    if normalized in {"pcc_direct", "pcc"}:
        return PccDirectSource(delay_min=delay_min, delay_max=delay_max)
    raise ValueError(f"不支援的資料源 DATA_SOURCE={name!r}，可用值：pcc_direct")


def get_sources_chain(
    primary: str = "pcc_direct",
    fallback: str = "",
    delay_min: float = 1.0,
    delay_max: float = 2.0,
) -> list[ProcurementSource]:
    chain: list[ProcurementSource] = [
        create_source(primary, delay_min=delay_min, delay_max=delay_max)
    ]
    fb = fallback.strip().lower()
    if fb and fb != primary.strip().lower():
        chain.append(create_source(fb, delay_min=delay_min, delay_max=delay_max))
    return chain
