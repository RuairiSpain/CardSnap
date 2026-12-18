from app.domain import regions
from app.domain.regions import Region


def test_region_of_known_and_unknown_codes() -> None:
    assert regions.region_of("gb") is Region.UK_IRELAND
    assert regions.region_of(" IE ") is Region.UK_IRELAND
    assert regions.region_of("ES") is Region.EUROPE
    assert regions.region_of("US") is Region.NORTH_AMERICA
    assert regions.region_of("MX") is Region.LATIN_AMERICA
    assert regions.region_of("AU") is Region.ASIA_PACIFIC
    assert regions.region_of("ZA") is Region.MIDDLE_EAST_AFRICA
    assert regions.region_of("AE") is Region.MIDDLE_EAST_AFRICA
    assert regions.region_of("XK") is Region.OTHER
    assert regions.region_of(None) is Region.OTHER


def test_countries_in_and_helpers() -> None:
    uk = regions.countries_in(Region.UK_IRELAND)
    assert uk == tuple(sorted(uk)) and "GB" in uk and "IE" in uk
    assert regions.countries_in(Region.OTHER) == ()
    assert regions.normalize_country(" se") == "SE"
    assert regions.parse_region(" Europe ") is Region.EUROPE
    assert regions.parse_region("mars") is None
    assert regions.is_known_country("pt") and not regions.is_known_country("ZZ")
    assert regions.REGION_ORDER[-1] is Region.OTHER


def test_every_mapped_code_is_unique_and_two_letters() -> None:
    codes = [c for r in Region for c in regions.countries_in(r)]
    assert len(codes) == len(set(codes)) == len(regions.COUNTRY_REGION)
    assert all(len(c) == 2 and c.isalpha() and c.isupper() for c in codes)
