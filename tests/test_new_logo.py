"""The `new_logo` switch in webcams.yaml: both settings, on every camera."""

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


def config_with(tmp_path, new_logo):
    with open(resolve_path("webcams.yaml")) as f:
        data = yaml.safe_load(f)
    data["new_logo"] = new_logo
    path = tmp_path / "webcams.yaml"
    path.write_text(yaml.safe_dump(data))
    return load_config(str(path))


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


@pytest.mark.parametrize("bad", ["false", "yes please", 1, None])
def test_the_switch_must_be_a_boolean(tmp_path, bad):
    with pytest.raises(ValueError, match="new_logo"):
        config_with(tmp_path, bad)
