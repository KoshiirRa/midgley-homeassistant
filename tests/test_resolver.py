"""Hub, locale and ZIP resolution tests."""
from __future__ import annotations

import pytest

from custom_components.midgley.const import SUPPORTED_LOCALES
from custom_components.midgley.resolver import (
    CALIBRATION_HUBS,
    ZIP_METRO_PREFIX_MAP,
    normalize_locale,
    resolve_coordinates,
    resolve_zip,
)

NEW_HUBS = ["chicago", "houston", "los_angeles", "denver", "new_york"]

# A ZIP code and a point inside the radius (not the centroid) for every hub added in 0.3.0.
NEW_HUB_SAMPLES = {
    "chicago": ("60601", (41.95, -87.75)),  # Chicago Loop ZIP; north-west side
    "houston": ("77002", (29.70, -95.50)),  # Downtown Houston ZIP; south-west Houston
    "los_angeles": ("90012", (34.15, -118.15)),  # Downtown LA ZIP; Pasadena
    "denver": ("80202", (39.68, -105.08)),  # Downtown Denver ZIP; Lakewood
    "new_york": ("10001", (40.85, -73.90)),  # Midtown ZIP; the Bronx
}


@pytest.mark.parametrize("locale", NEW_HUBS)
def test_new_hubs_registered(locale):
    assert locale in SUPPORTED_LOCALES
    assert locale in CALIBRATION_HUBS
    assert locale in ZIP_METRO_PREFIX_MAP.values()


@pytest.mark.parametrize("locale", sorted(NEW_HUB_SAMPLES))
def test_new_hub_zip_resolves(locale):
    zip_code, _ = NEW_HUB_SAMPLES[locale]
    res = resolve_zip(zip_code)
    assert res["locale_code"] == locale
    assert res["is_metro_cluster_hit"] is True
    assert res["region_id"] == CALIBRATION_HUBS[locale]["region_id"]


@pytest.mark.parametrize("locale", sorted(NEW_HUB_SAMPLES))
def test_new_hub_coordinates_inside_radius_resolve(locale):
    _, (lat, lon) = NEW_HUB_SAMPLES[locale]
    res = resolve_coordinates(lat, lon)
    assert res["locale_code"] == locale
    assert res["is_metro_cluster_hit"] is True
    assert res["distance_miles"] <= CALIBRATION_HUBS[locale]["max_radius_miles"]


@pytest.mark.parametrize("locale", sorted(CALIBRATION_HUBS))
def test_every_hub_centroid_resolves_to_itself(locale):
    hub = CALIBRATION_HUBS[locale]
    res = resolve_coordinates(hub["lat"], hub["lon"])
    assert res["locale_code"] == locale
    assert res["distance_miles"] == 0.0


def test_locale_tables_agree():
    hub_locales = set(CALIBRATION_HUBS)
    assert hub_locales == set(SUPPORTED_LOCALES) - {"national"}
    assert set(ZIP_METRO_PREFIX_MAP.values()) <= hub_locales


def test_greenville_removed():
    assert "greenville" not in SUPPORTED_LOCALES
    assert "greenville" not in CALIBRATION_HUBS
    assert "greenville" not in ZIP_METRO_PREFIX_MAP.values()


@pytest.mark.parametrize("zip_code", ["27858", "27834", "27909", "27932"])
def test_former_greenville_zips_resolve_to_charlotte(zip_code):
    res = resolve_zip(zip_code)
    assert res["locale_code"] == "charlotte"
    assert res["is_metro_cluster_hit"] is True


@pytest.mark.parametrize(
    "lat,lon",
    [
        (35.6127, -77.3664),  # old Greenville hub centroid
        (35.7796, -78.6382),  # Raleigh, used to resolve to Greenville
        (35.9, -77.0),
    ],
)
def test_former_greenville_coordinates_resolve_to_charlotte(lat, lon):
    res = resolve_coordinates(lat, lon)
    assert res["locale_code"] == "charlotte"
    assert res["is_metro_cluster_hit"] is True
    assert res["legacy_hub"] == "greenville"
    assert res["region_id"] == "Charlotte_NC"


def test_unmapped_zip_falls_back_to_national():
    res = resolve_zip("59001")
    assert res["locale_code"] == "national"
    assert res["is_metro_cluster_hit"] is False


def test_invalid_coordinates_fall_back_to_national():
    assert resolve_coordinates("x", None)["locale_code"] == "national"


@pytest.mark.parametrize(
    "value,expected",
    [("greenville", "charlotte"), ("GreenVille ", "charlotte"), ("tulsa", "tulsa"), (None, "national"), ("", "national")],
)
def test_normalize_locale(value, expected):
    assert normalize_locale(value) == expected
