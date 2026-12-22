"""The `new_logo` switch in webcams.yaml: both settings, on every camera."""

from datetime import datetime

import pytest
import yaml
from PIL import Image

from config import (
    AirQualityConfig,
    LogoConfig,
    create_allsky_video_from_config,
    create_webcam_from_config,
    load_config,
    with_new_logo,
)
from HttpWebcam import HttpWebcam
from paths import resolve_path
from Webcam import MOUNTAIN_TIME


def config_with(tmp_path, new_logo, now=None):
    with open(resolve_path("webcams.yaml")) as f:
        data = yaml.safe_load(f)
    data["new_logo"] = new_logo
    path = tmp_path / "webcams.yaml"
    path.write_text(yaml.safe_dump(data))
    return load_config(str(path), now=now)


def logos(config):
    return [
        overlay
        for cam in config.webcams
        for placement in cam.logo_placements
        for overlay in (placement if isinstance(placement, list) else [placement])
        if isinstance(overlay, LogoConfig)
    ]


def test_the_switch_changes_every_logo_and_keeps_its_corner(tmp_path):
    old = logos(config_with(tmp_path, False))
    new = logos(config_with(tmp_path, True))

    assert len(old) == len(new) > 0
    assert {logo.img for logo in old} == {"overlays/logo-shaded.png"}
    assert {logo.img for logo in new} == {"overlays/logo-2027-shaded.png"}
    for before, after in zip(old, new):
        assert after.place[0] == before.place[0]
        assert after.place[1] + after.size[1] == before.place[1] + before.size[1]
        assert after.subname == before.subname
        assert after.cover_date == before.cover_date


def test_the_new_logo_is_not_distorted(tmp_path):
    with Image.open(resolve_path("overlays/logo-2027-shaded.png")) as img:
        width, height = img.size
    for logo in logos(config_with(tmp_path, True)):
        assert logo.size[1] == pytest.approx(logo.size[0] * height / width, abs=1)


@pytest.mark.parametrize("new_logo", [False, True])
def test_the_video_logo_matches_its_image_and_corner(tmp_path, new_logo):
    (video_config,) = config_with(tmp_path, new_logo).allsky_videos
    video = create_allsky_video_from_config(video_config)

    with Image.open(resolve_path(video.logo_img)) as img:
        assert tuple(video.logo_size) == img.size
    assert ("2027" in video.logo_img) is new_logo
    assert video.logo_place[1] + video.logo_size[1] == 687


@pytest.mark.parametrize("new_logo", [False, True])
def test_http_cameras_know_which_logo_they_publish(tmp_path, new_logo):
    cams = [
        create_webcam_from_config(w) for w in config_with(tmp_path, new_logo).webcams
    ]
    http_cams = [cam for cam in cams if isinstance(cam, HttpWebcam)]
    assert http_cams
    assert all(cam.new_logo is new_logo for cam in http_cams)


def test_other_overlays_are_left_alone():
    badge = AirQualityConfig(sensor_index=1)
    other_image = LogoConfig((0, 0), (10, 10), img="overlays/logo.png")
    assert with_new_logo(badge) is badge
    assert with_new_logo(other_image) is other_image


@pytest.mark.parametrize("bad", ["false", "yes please", "2027-13-04", 1, None])
def test_the_switch_rejects_anything_else(tmp_path, bad):
    with pytest.raises(ValueError, match="new_logo"):
        config_with(tmp_path, bad)


@pytest.mark.parametrize("hour, minute, expected", [(7, 59, False), (8, 0, True)])
@pytest.mark.parametrize(
    "scheduled", [datetime(2027, 1, 4, 8), "2027-01-04 08:00", "2027-01-04T15:00Z"]
)
def test_a_scheduled_switch_happens_at_its_mountain_time(
    tmp_path, scheduled, hour, minute, expected
):
    now = datetime(2027, 1, 4, hour, minute, tzinfo=MOUNTAIN_TIME)
    config = config_with(tmp_path, scheduled, now)
    cams = [*config.webcams, *config.allsky_videos]
    assert {cam.new_logo for cam in cams} == {expected}


def test_a_date_alone_switches_at_midnight(tmp_path):
    scheduled = datetime(2027, 1, 4).date()
    before = datetime(2027, 1, 3, 23, 59, tzinfo=MOUNTAIN_TIME)
    after = datetime(2027, 1, 4, tzinfo=MOUNTAIN_TIME)
    assert not config_with(tmp_path, scheduled, before).webcams[0].new_logo
    assert config_with(tmp_path, scheduled, after).webcams[0].new_logo
