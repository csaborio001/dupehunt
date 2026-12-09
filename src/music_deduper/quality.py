from __future__ import annotations

from pathlib import Path

from .models import QualityAssessment, Track


LOSSLESS_MARKERS = ("lossless", "alac", "apple lossless", "aiff", "wav")
AAC_MARKERS = ("aac", "m4a", "purchased")
MP3_MARKERS = ("mpeg", "mp3")


LOCAL_PREFERENCE_BONUS = 50_000
CLOUD_PREFERENCE_BONUS = 50_000


def assess_quality(track: Track, master_preference: str = "local") -> QualityAssessment:
    kind = (track.kind or "").casefold()
    suffix = Path(track.location or "").suffix.casefold()
    reasons: list[str] = []

    lossless = any(marker in kind for marker in LOSSLESS_MARKERS) or suffix in {".aiff", ".aif", ".wav", ".alac"}
    if lossless:
        family = "lossless"
        score = 100_000
        reasons.append("lossless-looking format")
    elif any(marker in kind for marker in AAC_MARKERS) or suffix in {".m4a", ".aac"}:
        family = "aac"
        score = 70_000
        reasons.append("AAC/M4A lossy format")
    elif any(marker in kind for marker in MP3_MARKERS) or suffix == ".mp3":
        family = "mp3"
        score = 60_000
        reasons.append("MP3/MPEG lossy format")
    else:
        family = "unknown"
        score = 40_000
        reasons.append("unknown format family")

    bit_rate = int(track.bit_rate or 0)
    sample_rate = int(track.sample_rate or 0)
    size = int(track.size or 0)

    score += bit_rate * 10
    score += sample_rate // 100
    score += min(size // 1_000_000, 500)

    if bit_rate:
        reasons.append(f"{bit_rate} kbps")
    if sample_rate:
        reasons.append(f"{sample_rate} Hz")
    if track.location:
        score += 1_000
        reasons.append("has local file path")
    else:
        score -= 5_000
        reasons.append("missing file path")

    if master_preference == "local":
        if is_local_track(track):
            score += LOCAL_PREFERENCE_BONUS
            reasons.append("preferred local track")
    elif master_preference == "cloud":
        if is_cloud_track(track):
            score += CLOUD_PREFERENCE_BONUS
            reasons.append("preferred cloud/non-local track")

    if track.favorited:
        score += 100
        reasons.append("favorited")
    if track.rating:
        score += int(track.rating)
        reasons.append(f"rating {track.rating}")

    return QualityAssessment(score=score, format_family=family, lossless=lossless, reasons=reasons)


def is_local_track(track: Track) -> bool:
    return bool(track.location) or track.track_class == "fileTrack"


def is_cloud_track(track: Track) -> bool:
    cloud_status = (track.cloud_status or "").casefold()
    return not is_local_track(track) or track.track_class == "sharedTrack" or cloud_status in {
        "subscription",
        "purchased",
    }
