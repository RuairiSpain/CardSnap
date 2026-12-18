"""Sales regions for the platform dashboard drill-down (ADR-0027): ISO 3166-1 alpha-2 country -> region.

Every officially assigned code is mapped; anything else (typos, user-assigned codes such as "XK") falls into OTHER so
that no club ever disappears from the totals.
"""

from __future__ import annotations

from enum import StrEnum


class Region(StrEnum):
    UK_IRELAND = "uk_ireland"
    EUROPE = "europe"
    NORTH_AMERICA = "north_america"
    LATIN_AMERICA = "latin_america"
    ASIA_PACIFIC = "asia_pacific"
    MIDDLE_EAST_AFRICA = "middle_east_africa"
    OTHER = "other"


# Display order of the dashboard (OTHER last).
REGION_ORDER: tuple[Region, ...] = tuple(Region)

_CODES: dict[Region, str] = {
    Region.UK_IRELAND: "GB IE IM JE GG",
    Region.EUROPE: (
        "AD AL AT AX BA BE BG BY CH CY CZ DE DK EE ES FI FO FR GI GR HR HU IS IT LI LT LU LV MC MD ME MK MT NL NO PL "
        "PT RO RS RU SE SI SJ SK SM TR UA VA"
    ),
    Region.NORTH_AMERICA: "US CA BM GL PM UM",
    Region.LATIN_AMERICA: (
        "MX GT BZ SV HN NI CR PA CU DO HT JM BS BB TT AG DM GD KN LC VC AI AW BQ CW SX KY MS PR TC VG VI BL MF GP MQ "
        "AR BO BR CL CO EC GY PY PE SR UY VE FK GF GS BV"
    ),
    Region.ASIA_PACIFIC: (
        "CN HK MO TW JP KR KP MN IN PK BD LK NP BT MV AF KZ KG TJ TM UZ ID MY SG TH VN PH KH LA MM BN TL "
        "AU NZ PG FJ SB VU NC PF WS TO KI TV NR FM MH PW CK NU TK WF AS GU MP PN NF CX CC HM IO"
    ),
    Region.MIDDLE_EAST_AFRICA: (
        "AE SA QA BH KW OM YE IL PS JO LB SY IQ IR AM AZ GE "
        "EG LY TN DZ MA EH SD SS ET ER DJ SO KE UG TZ RW BI CD CG CF CM GA GQ ST TD NE NG BJ TG GH CI BF ML SN GM GW "
        "GN SL LR CV MR AO ZM ZW MW MZ NA BW ZA LS SZ MG MU SC KM YT RE SH TF"
    ),
}

COUNTRY_REGION: dict[str, Region] = {code: region for region, codes in _CODES.items() for code in codes.split()}


def normalize_country(code: str | None) -> str:
    return (code or "").strip().upper()[:2]


def region_of(country: str | None) -> Region:
    return COUNTRY_REGION.get(normalize_country(country), Region.OTHER)


def countries_in(region: Region) -> tuple[str, ...]:
    """Sorted ISO codes of a region; OTHER has no fixed list (it is "everything unmapped")."""
    return tuple(sorted(code for code, r in COUNTRY_REGION.items() if r is region))


def parse_region(value: str) -> Region | None:
    try:
        return Region(value.strip().lower())
    except ValueError:
        return None


def is_known_country(code: str | None) -> bool:
    return normalize_country(code) in COUNTRY_REGION
