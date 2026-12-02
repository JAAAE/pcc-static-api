from __future__ import annotations

from .base import ProcurementSource
from .openfun import OpenFunSource
from .pcc_direct import PccDirectSource


def create_source(
    name: str,
    openfun_base_url: str = "https://pcc-api.openfun.app",
    delay_min: float = 0.3,
    delay_max: float = 0.8,
) -> ProcurementSource:
    normalized = name.strip().lower()
    if normalized == "openfun":
        return OpenFunSource(
            base_url=openfun_base_url,
            delay_min=delay_min,
            delay_max=delay_max,
        )
    if normalized == "pcc_direct":
        return PccDirectSource()
    raise ValueError(f"不支援的資料源 DATA_SOURCE={name!r}，可用值：openfun, pcc_direct")


def get_sources_chain(
    primary: str = "openfun",
    fallback: str = "",
    openfun_base_url: str = "https://pcc-api.openfun.app",
    delay_min: float = 0.3,
    delay_max: float = 0.8,
) -> list[ProcurementSource]:
    chain: list[ProcurementSource] = [
        create_source(primary, openfun_base_url=openfun_base_url, delay_min=delay_min, delay_max=delay_max)
    ]
    fb = fallback.strip().lower()
    if fb and fb != primary.strip().lower():
        chain.append(
            create_source(fb, openfun_base_url=openfun_base_url, delay_min=delay_min, delay_max=delay_max)
        )
    return chain
