import json
from importlib import resources

import pytest

from localmate.core.config import Settings
from localmate.demo import dataset
from localmate.demo.cleanup import DELETE_ORDER, OWNED_REGISTERED_CHILDREN
from localmate.demo.seed import DemoSeeder, DemoSeedError, demo_id


def settings(environment: str) -> Settings:
    # model_construct skips the "external secrets" validation so only the guard is tested.
    return Settings.model_construct(environment=environment)


def test_seeding_is_refused_in_production_and_needs_flag_in_staging() -> None:
    with pytest.raises(DemoSeedError, match="never seeded in production"):
        DemoSeeder(None, settings("production")).guard()  # type: ignore[arg-type]
    with pytest.raises(DemoSeedError, match="--allow-staging"):
        DemoSeeder(None, settings("staging")).guard()  # type: ignore[arg-type]
    DemoSeeder(None, settings("staging")).guard(allow_staging=True)  # type: ignore[arg-type]
    DemoSeeder(None, settings("development")).guard()  # type: ignore[arg-type]


def test_demo_ids_are_stable_and_distinct() -> None:
    assert demo_id("place", "kempty-falls") == demo_id("place", "kempty-falls")
    assert demo_id("place", "kempty-falls") != demo_id("guide", "kempty-falls")


def test_dataset_keys_are_unique_and_references_resolve() -> None:
    for group in (
        dataset.DESTINATIONS,
        dataset.CITIES,
        dataset.ATTRACTIONS,
        dataset.GUIDES,
        dataset.STAYS,
        dataset.EXPERIENCES,
    ):
        keys = [item.key for item in group]
        assert len(keys) == len(set(keys))
    destinations = {d.key for d in dataset.DESTINATIONS}
    cities = {c.key for c in dataset.CITIES}
    attractions = {a.key for a in dataset.ATTRACTIONS}
    categories = {c.slug for c in dataset.CATEGORIES}
    guides = {g.key for g in dataset.GUIDES}
    assert all(
        a.destination in destinations and a.category in categories for a in dataset.ATTRACTIONS
    )
    assert all(g.destination in destinations and g.city in cities for g in dataset.GUIDES)
    assert all(s.city in cities and s.illustrative_image_from in attractions for s in dataset.STAYS)
    assert all(e.guide in guides and e.destination in destinations for e in dataset.EXPERIENCES)
    assert all(set(d.cover_attractions) <= attractions for d in dataset.DESTINATIONS)


def test_fictional_records_are_labelled_and_real_places_are_sourced() -> None:
    assert all(g.bio.startswith("Fictional demo guide") for g in dataset.GUIDES)
    assert all("(demo)" in s.name and s.description.startswith("Fictional") for s in dataset.STAYS)
    assert all("(demo)" in e.title for e in dataset.EXPERIENCES)
    media = json.loads(
        resources.files("localmate.demo").joinpath("data/wikimedia.json").read_text("utf-8")
    )
    for title in [a.wikipedia_title for a in dataset.ATTRACTIONS] + [
        c.wikipedia_title for c in dataset.CITIES
    ]:
        entry = media[title]
        assert entry["latitude"] is not None and entry["longitude"] is not None, title
        assert entry["image"]["license"] and entry["image"]["file_page"], title


def test_gallery_photos_and_videos_are_free_attributed_and_playable() -> None:
    media = json.loads(
        resources.files("localmate.demo").joinpath("data/wikimedia.json").read_text("utf-8")
    )
    free = ("CC BY", "CC0", "Public domain", "PD", "GFDL", "Attribution")
    photos = videos = 0
    for title, entry in media.items():
        for photo in entry.get("gallery", []):
            photos += 1
            assert photo["license"].upper().startswith(tuple(f.upper() for f in free)), title
            assert photo["file_page"] and photo["image_url"], title
        for video in entry.get("videos", []):
            videos += 1
            assert video["license"].upper().startswith(tuple(f.upper() for f in free)), title
            assert video["file_page"] and video["poster_url"], title
            assert 0 < video["duration_seconds"] <= 300, title
            types = {source["type"] for source in video["sources"]}
            # One format Android/web can play and one iOS can play.
            assert "video/webm" in types and "video/quicktime" in types, title
    assert photos > 0 and videos > 0


def test_cleanup_order_deletes_children_before_parents() -> None:
    position = {table: index for index, table in enumerate(DELETE_ORDER)}
    for child, (_, parent) in OWNED_REGISTERED_CHILDREN.items():
        assert position[child] < position[parent]
    assert position["experiences"] < position["guide_profiles"] < position["users"]
    assert position["places"] < position["destinations"]
    assert position["properties"] < position["property_owner_profiles"] < position["users"]
