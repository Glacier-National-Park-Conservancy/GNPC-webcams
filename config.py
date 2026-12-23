"""
Configuration dataclasses and YAML loading for GNPC webcams.
"""

import json
import logging
import os
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple, Union

import yaml

from AllskyVideo import AllskyVideo
from HttpWebcam import HttpWebcam
from Overlays import AirQuality, Logo
from paths import resolve_path
from Webcam import MOUNTAIN_TIME, Webcam

logger = logging.getLogger(__name__)


@dataclass
class LogoConfig:
    """Configuration for a Logo overlay."""

    place: Tuple[int, int]
    size: Tuple[int, int]
    img: str = "overlays/logo-shaded.png"
    subname: Optional[str] = None
    cover_date: bool = False
    cover_date_img: str = "overlays/corner-rectangle.png"
    cover_date_bg_color: Optional[Tuple[int, int, int, int]] = None
    cover_date_size: Optional[Tuple[int, int]] = None
    cover_date_position: Tuple[int, int] = (0, 0)
    cover_date_font_path: str = "fonts/OpenSans-Bold.ttf"
    cover_date_font_size: int = 16
    cover_date_text_position: Tuple[int, int] = (4, 3)
    cover_date_text_color: Tuple[int, int, int] = (255, 255, 255)
    cover_date_text_scale: float = 1.0


@dataclass
class AirQualityConfig:
    """Configuration for an AirQuality overlay."""

    # Every default here must match AirQuality.__init__ — the factory splats
    # this dataclass, so a stale value here silently overrides the class.
    # test_air_quality_config_defaults_match_the_overlay guards the pairing.
    sensor_index: int
    # Sensors to fall back on, nearest first, when the one above is offline.
    fallback_sensors: Tuple[int, ...] = ()
    place: Optional[Tuple[int, int]] = None
    size: Optional[Tuple[int, int]] = None
    subname: Optional[str] = None
    metric: str = "aqi"
    conversion: str = "epa"
    api_key_env: str = "PURPLE_KEY"
    anchor: str = "bottom-right"
    margin: Tuple[int, int] = (20, 20)
    show_temperature: bool = True
    temperature_source: str = "purpleair"
    temperature_offset: float = -8.0
    temperature_endpoint: str = "https://glacier.org/scripts/post_temp.cgi"
    temperature_label: str = "°F"
    font_path: str = "fonts/SourceSansVariable-Bold.ttf"
    font_size: int = 44
    label: str = "AQI"
    label_font_size: int = 21
    show_category: bool = True
    category_font_size: int = 20
    category_tracking: float = 1.2
    line_gap: int = 3
    divider_color: Optional[Tuple[int, int, int, int]] = (255, 255, 255, 160)
    bg_color: Tuple[int, int, int, int] = (0, 0, 0, 175)
    text_color: Tuple[int, int, int] = (255, 255, 255)
    dot_radius: int = 15
    dot_outline_color: Optional[Tuple[int, int, int, int]] = (255, 255, 255, 90)
    padding: Tuple[int, int] = (16, 12)
    gap: int = 11
    corner_radius: int = 12
    # Ratio of this camera's frame width to 1920, so the badge stays the same
    # fraction of the picture on a smaller frame.
    scale: float = 1.0
    cache_seconds: int = 600
    miss_cache_seconds: int = 300
    max_reading_age: int = 3600
    timeout: int = 10


# The January 2027 logo, switched on by `new_logo` in webcams.yaml. It is taller
# and narrower than the current one, so each placement gets a box of its shape.
CURRENT_LOGO_IMG = "overlays/logo-shaded.png"
CURRENT_LOGO_WIDTH = 612  # on a 1920x1080 frame
NEW_LOGO_IMG = "overlays/logo-2027-shaded.png"
NEW_LOGO_SIZE = (492, 172)  # on a 1920x1080 frame


def with_new_logo(overlay):
    """The overlay config with the new logo in place of the current one.

    The new box keeps the left and bottom edges of the old one and scales with
    it. Anything that isn't the current logo is returned as is.
    """
    if not isinstance(overlay, LogoConfig) or overlay.img != CURRENT_LOGO_IMG:
        return overlay
    x, y = overlay.place
    width, height = overlay.size
    scale = width / CURRENT_LOGO_WIDTH
    new_width, new_height = (round(side * scale) for side in NEW_LOGO_SIZE)
    return replace(
        overlay,
        img=NEW_LOGO_IMG,
        place=(x, y + height - new_height),
        size=(new_width, new_height),
    )


OverlayConfig = Union[LogoConfig, AirQualityConfig]


def _as_date(value) -> date:
    """A YAML date field as a date.

    YAML reads an unquoted 2026-10-26 as a date; a quoted one, a typo or a date
    with a time arrives as something else, and has to fail here rather than
    never match.
    """
    return value if type(value) is date else date.fromisoformat(value)


@dataclass
class WebcamConfig:
    """Configuration for a webcam.

    The source is either a file on the glacier.org FTP server
    (`file_name_on_server`) or a URL (`url`) — exactly one of the two.
    """

    name: str
    logo_placements: List[Union[OverlayConfig, List[OverlayConfig]]]
    # Display only: the heading glacier.org shows and the valley it's grouped in.
    title: Optional[str] = None
    valley: Optional[str] = None
    file_name_on_server: Optional[str] = None
    url: Optional[str] = None
    blackout: bool = False
    # Mountain Time days to black the feed out, midnight to midnight.
    blackout_dates: List[date] = field(default_factory=list)
    # A known issue with this camera, appended to its warnings and errors.
    status_note: Optional[str] = None
    # Last Mountain Time day the note applies; None keeps it until removed.
    status_note_until: Optional[date] = None
    # Set for every camera from the top-level `new_logo` switch.
    new_logo: bool = False

    def __post_init__(self):
        if bool(self.file_name_on_server) == bool(self.url):
            raise ValueError(
                f"Webcam {self.name!r} needs exactly one source: "
                "file_name_on_server (FTP) or url (HTTP)"
            )
        self.blackout_dates = [_as_date(d) for d in self.blackout_dates]
        if self.status_note_until is not None:
            self.status_note_until = _as_date(self.status_note_until)


@dataclass
class AllskyVideoConfig:
    """Configuration for an AllskyVideo."""

    name: str
    file_name_on_server: str
    logo_place: Tuple[int, int]
    logo_size: Tuple[int, int]
    title: Optional[str] = None
    valley: Optional[str] = None
    status_note: Optional[str] = None
    status_note_until: Optional[date] = None
    # Set from the top-level `new_logo` switch.
    new_logo: bool = False

    def __post_init__(self):
        if self.status_note_until is not None:
            self.status_note_until = _as_date(self.status_note_until)


@dataclass
class AppConfig:
    """Main application configuration."""

    webcams: List[WebcamConfig] = field(default_factory=list)
    allsky_videos: List[AllskyVideoConfig] = field(default_factory=list)

    def active_status_notes(self, today: date) -> Dict[str, str]:
        """Each camera's status note that still applies on `today`, by name."""
        return {
            cam.name: cam.status_note
            for cam in [*self.webcams, *self.allsky_videos]
            if cam.status_note
            and (cam.status_note_until is None or today <= cam.status_note_until)
        }


OVERLAY_CONFIG_TYPES = {
    "logo": LogoConfig,
    "air_quality": AirQualityConfig,
}


def parse_overlay(overlay_data: dict) -> OverlayConfig:
    """Build an overlay config dataclass from one YAML overlay entry."""
    overlay_type = overlay_data.get("type")
    config_class = OVERLAY_CONFIG_TYPES.get(overlay_type)
    if config_class is None:
        raise ValueError(f"Unknown overlay type: {overlay_type!r}")
    return config_class(**{k: v for k, v in overlay_data.items() if k != "type"})


def new_logo_active(value, now: datetime) -> bool:
    """Whether the `new_logo` switch is on at `now`.

    It is true, false, or the Mountain Time date and time to switch at (a date
    alone means midnight). YAML yields a datetime, a date or, without seconds,
    a string.
    """
    if type(value) is bool:
        return value
    if isinstance(value, (date, str)):
        try:
            start = datetime.fromisoformat(str(value))
        except ValueError:
            pass
        else:
            if start.tzinfo is None:
                start = start.replace(tzinfo=MOUNTAIN_TIME)
            return now >= start
    raise ValueError(f"new_logo must be true, false or a date and time, not {value!r}")


def load_config(
    config_file: str = "webcams.yaml", now: Optional[datetime] = None
) -> AppConfig:
    """Load configuration from YAML file (relative paths resolve to the repo dir).

    `now` decides whether a scheduled logo switch has happened; it is injectable
    for tests.
    """
    config_file = resolve_path(config_file)
    logger.info(f"Loading configuration from {config_file}")

    try:
        with open(config_file, "r") as f:
            data = yaml.safe_load(f)
    except FileNotFoundError:
        logger.error(f"Configuration file {config_file} not found")
        raise
    except yaml.YAMLError as e:
        logger.error(f"Error parsing YAML configuration: {e}")
        raise

    new_logo = new_logo_active(
        data.get("new_logo", False), now or datetime.now(MOUNTAIN_TIME)
    )

    # Parse webcams
    webcams = []
    for webcam_data in data.get("webcams", []):
        # Parse logo_placements
        logo_placements = []
        for placement in webcam_data.get("logo_placements", []):
            if isinstance(placement, list):
                # Group of overlays composited into one output image
                logo_placements.append(
                    [parse_overlay(overlay) for overlay in placement]
                )
            else:
                logo_placements.append(parse_overlay(placement))
        if new_logo:
            logo_placements = [
                [with_new_logo(overlay) for overlay in placement]
                if isinstance(placement, list)
                else with_new_logo(placement)
                for placement in logo_placements
            ]

        webcam = WebcamConfig(
            name=webcam_data["name"],
            title=webcam_data.get("title"),
            valley=webcam_data.get("valley"),
            file_name_on_server=webcam_data.get("file_name_on_server"),
            url=webcam_data.get("url"),
            logo_placements=logo_placements,
            blackout=webcam_data.get("blackout", False),
            blackout_dates=webcam_data.get("blackout_dates", []),
            status_note=webcam_data.get("status_note"),
            status_note_until=webcam_data.get("status_note_until"),
            new_logo=new_logo,
        )
        webcams.append(webcam)

    # Parse allsky videos
    allsky_videos = []
    for video_data in data.get("allsky_videos", []):
        video = AllskyVideoConfig(**video_data, new_logo=new_logo)
        allsky_videos.append(video)

    config = AppConfig(webcams=webcams, allsky_videos=allsky_videos)
    logger.info(
        "Loaded configuration: %d webcams, %d allsky videos",
        len(config.webcams),
        len(config.allsky_videos),
    )

    return config


# The keys comms-tools may override per camera; allsky videos have no blackout.
STATUS_OVERRIDE_KEYS = frozenset({"status_note", "status_note_until"})
WEBCAM_OVERRIDE_KEYS = STATUS_OVERRIDE_KEYS | {"blackout", "blackout_dates"}


def _check_override_types(entry: dict):
    """Raise ValueError unless each override has the type the file format gives it."""
    if "blackout" in entry and type(entry["blackout"]) is not bool:
        raise ValueError("blackout must be true or false")
    dates = entry.get("blackout_dates", [])
    if not isinstance(dates, list) or not all(isinstance(d, str) for d in dates):
        raise ValueError("blackout_dates must be a list of YYYY-MM-DD strings")
    note = entry.get("status_note")
    if note is not None and not (isinstance(note, str) and note.strip()):
        raise ValueError("status_note must be text or null")
    until = entry.get("status_note_until")
    if until is not None and not isinstance(until, str):
        raise ValueError("status_note_until must be a YYYY-MM-DD string or null")


def apply_status_overrides(
    config: AppConfig, overrides_file: str = "status-overrides.json"
) -> AppConfig:
    """Lay the overrides file comms-tools writes over the YAML configuration.

    The file is {"cameras": {name: {key: value}}}. A key that is present
    replaces the YAML value, null included; an absent key leaves it. Anything
    malformed is logged and skipped, a camera at a time where possible, so a bad
    edit falls back to webcams.yaml rather than stopping the run.
    """
    path = resolve_path(overrides_file)
    try:
        with open(path) as f:
            data = json.load(f)
    except FileNotFoundError:
        return config
    except (OSError, ValueError) as e:
        logger.warning(f"Ignoring status overrides in {path}: {e}")
        return config

    if (
        not isinstance(data, dict)
        or set(data) - {"cameras"}
        or not isinstance(data.get("cameras", {}), dict)
    ):
        logger.warning(
            f'Ignoring status overrides in {path}: expected {{"cameras": {{...}}}}'
        )
        return config
    overrides = dict(data.get("cameras", {}))

    def overridden(cam, allowed_keys):
        if cam.name not in overrides:
            return cam
        entry = overrides.pop(cam.name)
        try:
            if not isinstance(entry, dict):
                raise ValueError("expected an object")
            unknown = set(entry) - allowed_keys
            if unknown:
                raise ValueError(f"unknown keys {sorted(unknown)}")
            _check_override_types(entry)
            # replace() re-runs __post_init__, which parses and checks the dates.
            cam = replace(cam, **entry)
        except (TypeError, ValueError) as e:
            logger.warning(f"Ignoring status overrides for {cam.name}: {e}")
            return cam
        logger.info(f"{cam.name}: status overrides applied ({', '.join(entry)})")
        return cam

    config = AppConfig(
        webcams=[overridden(w, WEBCAM_OVERRIDE_KEYS) for w in config.webcams],
        allsky_videos=[
            overridden(v, STATUS_OVERRIDE_KEYS) for v in config.allsky_videos
        ],
    )
    for name in overrides:
        logger.warning(f"Ignoring status overrides for unknown camera {name!r}")
    return config


def create_overlay_from_config(overlay_config: OverlayConfig):
    """Create an overlay object from configuration."""

    if isinstance(overlay_config, LogoConfig):
        return Logo(**asdict(overlay_config))
    elif isinstance(overlay_config, AirQualityConfig):
        return AirQuality(**asdict(overlay_config))
    else:
        raise ValueError(f"Unknown overlay config type: {type(overlay_config)}")


def create_webcam_from_config(webcam_config: WebcamConfig):
    """Create a Webcam object from configuration."""

    # Convert logo_placements to overlay objects
    logo_placements = []
    for placement in webcam_config.logo_placements:
        if isinstance(placement, list):
            # Group of overlays - convert each one
            group = tuple(create_overlay_from_config(overlay) for overlay in placement)
            logo_placements.append(group)
        else:
            # Single overlay
            logo_placements.append(create_overlay_from_config(placement))

    if webcam_config.url:
        return HttpWebcam(
            name=webcam_config.name,
            url=webcam_config.url,
            logo_placements=logo_placements,
            blackout=webcam_config.blackout,
            blackout_dates=webcam_config.blackout_dates,
            new_logo=webcam_config.new_logo,
        )

    return Webcam(
        name=webcam_config.name,
        file_name_on_server=webcam_config.file_name_on_server,
        logo_placements=logo_placements,
        blackout=webcam_config.blackout,
        blackout_dates=webcam_config.blackout_dates,
    )


def create_allsky_video_from_config(video_config: AllskyVideoConfig):
    """Create an AllskyVideo object from configuration."""

    placement = LogoConfig(video_config.logo_place, video_config.logo_size)
    logo_img = "overlays/logo-shaded-video.png"
    if video_config.new_logo:
        placement = with_new_logo(placement)
        logo_img = "overlays/logo-2027-shaded-video.png"

    return AllskyVideo(
        name=video_config.name,
        file_name_on_server=video_config.file_name_on_server,
        logo_place=placement.place,
        logo_size=placement.size,
        username=os.getenv("ftp_get_user"),
        password=os.getenv("ftp_get_pwd"),
        logo_img=logo_img,
    )
