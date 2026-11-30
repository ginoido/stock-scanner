"""Maps SEC SIC codes to a sector and a sub-industry.

The sub-industry decides which valuation model stage 2 uses
(a bank is valued differently from a software company or an oil producer).
Rules are checked top to bottom; the first match wins, so specific
codes come before broad ranges.
"""
from __future__ import annotations

from typing import NamedTuple


class Classification(NamedTuple):
    sector: str
    sub_industry: str


# (first SIC, last SIC, sector, sub_industry)
RULES: list[tuple[int, int, str, str]] = [
    # --- Energy ---
    (1311, 1311, "Energy", "oil_gas_exploration_production"),
    (2911, 2911, "Energy", "oil_integrated_or_refining"),  # split in stage 2 by reserves data
    (1381, 1389, "Energy", "oil_gas_services"),
    (4610, 4619, "Energy", "oil_gas_midstream"),
    (4922, 4922, "Energy", "oil_gas_midstream"),
    (5171, 5172, "Energy", "oil_gas_midstream"),
    (2990, 2999, "Energy", "oil_integrated_or_refining"),
    (1220, 1229, "Energy", "coal"),
    # --- Financials ---
    (6020, 6029, "Financials", "bank"),
    (6035, 6036, "Financials", "bank"),
    (6311, 6311, "Financials", "insurance_life"),
    (6321, 6321, "Financials", "insurance_life"),
    (6324, 6324, "Health Care", "managed_care"),
    (6330, 6399, "Financials", "insurance_property_casualty"),
    (6411, 6411, "Financials", "insurance_broker"),
    (6798, 6798, "Real Estate", "reit"),
    (6500, 6599, "Real Estate", "real_estate_operator"),
    (6200, 6299, "Financials", "asset_manager_broker"),
    (6100, 6199, "Financials", "consumer_finance"),
    (6000, 6799, "Financials", "financial_other"),
    # --- Utilities ---
    (4953, 4955, "Industrials", "waste_management"),
    (4900, 4999, "Utilities", "utility"),
    # --- Communication ---
    (4800, 4899, "Communication Services", "telecom_media"),
    (2710, 2741, "Communication Services", "publishing"),
    (7810, 7829, "Communication Services", "entertainment"),
    # --- Technology ---
    (7370, 7370, "Communication Services", "internet"),
    (7371, 7372, "Information Technology", "software"),
    (7373, 7379, "Information Technology", "it_services"),
    (3674, 3674, "Information Technology", "semiconductors"),
    (3559, 3559, "Information Technology", "semiconductor_equipment"),
    (3570, 3579, "Information Technology", "tech_hardware"),
    (3600, 3699, "Information Technology", "tech_hardware"),
    # --- Health Care ---
    (2834, 2836, "Health Care", "pharma_biotech"),  # split in stage 2 by revenue
    (8731, 8731, "Health Care", "pharma_biotech"),
    (3841, 3851, "Health Care", "medtech"),
    (3826, 3826, "Health Care", "life_science_tools"),
    (5122, 5122, "Health Care", "healthcare_distribution"),
    (8000, 8099, "Health Care", "healthcare_services"),
    # --- Consumer Staples ---
    (5912, 5912, "Consumer Staples", "drug_retail"),
    (5331, 5331, "Consumer Staples", "staples_retail"),
    (5400, 5499, "Consumer Staples", "staples_retail"),
    (5140, 5149, "Consumer Staples", "food_distribution"),
    (2000, 2199, "Consumer Staples", "food_beverage_tobacco"),
    (2840, 2844, "Consumer Staples", "household_personal"),
    (100, 999, "Consumer Staples", "agriculture"),
    # --- Consumer Discretionary ---
    (1531, 1531, "Consumer Discretionary", "homebuilder"),
    # Vehicle makers apart from parts suppliers: their peer multiples mean
    # little (Tesla / Ferrari / EV start-ups next to Toyota / GM)
    (3711, 3711, "Consumer Discretionary", "auto_manufacturers"),
    (3713, 3716, "Consumer Discretionary", "automotive"),
    (3751, 3751, "Consumer Discretionary", "automotive"),
    (5500, 5599, "Consumer Discretionary", "automotive_retail"),
    (5812, 5813, "Consumer Discretionary", "restaurants"),
    (7000, 7099, "Consumer Discretionary", "hotels_leisure"),
    (7900, 7999, "Consumer Discretionary", "hotels_leisure"),
    (4400, 4499, "Industrials", "marine_transport"),
    (2300, 2399, "Consumer Discretionary", "apparel"),
    (3140, 3149, "Consumer Discretionary", "apparel"),
    (2500, 2599, "Consumer Discretionary", "household_durables"),
    (3630, 3639, "Consumer Discretionary", "household_durables"),
    (3940, 3949, "Consumer Discretionary", "leisure_products"),
    (5200, 5999, "Consumer Discretionary", "retail"),
    # --- Materials ---
    (1000, 1099, "Materials", "metals_mining"),
    (1400, 1499, "Materials", "metals_mining"),
    (2600, 2679, "Materials", "paper_packaging"),
    (2800, 2899, "Materials", "chemicals"),
    (3220, 3299, "Materials", "construction_materials"),
    (3310, 3399, "Materials", "metals_mining"),
    (3410, 3412, "Materials", "paper_packaging"),
    # --- Industrials ---
    (3720, 3729, "Industrials", "aerospace_defense"),
    (3760, 3769, "Industrials", "aerospace_defense"),
    (3812, 3812, "Industrials", "aerospace_defense"),
    (4000, 4799, "Industrials", "transportation"),
    (1500, 1799, "Industrials", "construction_engineering"),
    (8711, 8711, "Industrials", "construction_engineering"),
    (7300, 7369, "Industrials", "business_services"),
    (7380, 7389, "Industrials", "business_services"),
    (8700, 8799, "Industrials", "business_services"),
    (5000, 5199, "Industrials", "distribution"),
    (3400, 3999, "Industrials", "machinery_equipment"),
    (2200, 2299, "Consumer Discretionary", "textiles"),
    (2400, 2499, "Materials", "forest_products"),
    (3000, 3099, "Materials", "rubber_plastics"),
    (2000, 3999, "Industrials", "manufacturing_other"),
    (7000, 8999, "Industrials", "services_other"),
]


def classify(sic: str | int | None) -> Classification:
    if sic == "BDC":  # business development company: valued on NAV, like a fund
        return Classification("Financials", "bdc")
    try:
        code = int(sic)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return Classification("Unknown", "unknown")
    for lo, hi, sector, sub in RULES:
        if lo <= code <= hi:
            return Classification(sector, sub)
    return Classification("Unknown", "unknown")
