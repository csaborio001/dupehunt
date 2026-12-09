from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import asdict
from typing import Any

from .models import Playlist, ScanWarning, Track


class MusicClientError(RuntimeError):
    pass


class MusicClient:
    """Bridge to Music.app's scripting interface.

    Scanner methods are read-only. Write methods are intentionally narrow and
    are only called by explicit apply commands.
    """

    def __init__(self, osascript_path: str | None = None, timeout: int = 120) -> None:
        self.osascript_path = osascript_path or shutil.which("osascript")
        self.timeout = timeout
        if not self.osascript_path:
            raise MusicClientError("osascript was not found on PATH")

    def version(self) -> str | None:
        data = self._run_json("JSON.stringify({version: Application('Music').version()})")
        return data.get("version")

    def track_count(self) -> int:
        data = self._run_json(
            "const Music = Application('Music'); JSON.stringify({count: Music.libraryPlaylists[0].tracks.length})"
        )
        return int(data["count"])

    def local_track_count(self) -> int:
        data = self._run_json(
            "const Music = Application('Music'); JSON.stringify({count: Music.libraryPlaylists[0].fileTracks.length})"
        )
        return int(data["count"])

    def playlist_count(self) -> int:
        data = self._run_json("const Music = Application('Music'); JSON.stringify({count: Music.playlists.length})")
        return int(data["count"])

    def fetch_track_batch(self, start: int, limit: int, *, include_non_local: bool = False) -> list[Track]:
        script = TRACK_BATCH_SCRIPT
        data = self._run_json(script, str(start), str(limit), "1" if include_non_local else "0")
        return [Track.from_mapping(item) for item in data.get("tracks", [])]

    def fetch_tracks_by_artist(
        self,
        artist: str,
        *,
        limit: int | None = None,
        include_non_local: bool = False,
    ) -> list[Track]:
        data = self._run_json(
            ARTIST_SEARCH_SCRIPT,
            artist,
            str(limit if limit is not None else -1),
            "1" if include_non_local else "0",
        )
        return [Track.from_mapping(item) for item in data.get("tracks", [])]

    def fetch_tracks_by_playlist(
        self,
        playlist_name: str,
        *,
        limit: int | None = None,
        include_non_local: bool = False,
    ) -> tuple[Playlist | None, list[Track], list[ScanWarning]]:
        data = self._run_json(
            PLAYLIST_TRACKS_SCRIPT,
            playlist_name,
            str(limit if limit is not None else -1),
            "1" if include_non_local else "0",
        )
        playlist = Playlist.from_mapping(data["playlist"]) if data.get("playlist") else None
        tracks = [Track.from_mapping(item) for item in data.get("tracks", [])]
        warnings = [ScanWarning.from_mapping(item, scope="playlist_search") for item in data.get("warnings", [])]
        return playlist, tracks, warnings

    def fetch_playlist(self, index: int, include_track_ids: bool = True) -> Playlist:
        script = PLAYLIST_SCRIPT
        data = self._run_json(script, str(index), "1" if include_track_ids else "0")
        return Playlist.from_mapping(data["playlist"])

    def fetch_playlist_batch(self, start: int, limit: int, include_track_ids: bool = True) -> list[Playlist]:
        data = self._run_json(PLAYLIST_BATCH_SCRIPT, str(start), str(limit), "1" if include_track_ids else "0")
        return [Playlist.from_mapping(item) for item in data.get("playlists", [])]

    def add_track_to_playlist(
        self,
        *,
        track_persistent_id: str,
        playlist_persistent_id: str,
    ) -> dict[str, Any]:
        return self._run_json(ADD_TRACK_TO_PLAYLIST_SCRIPT, track_persistent_id, playlist_persistent_id)

    def add_track_to_named_playlist(
        self,
        *,
        track_persistent_id: str,
        playlist_name: str,
        create: bool = True,
    ) -> dict[str, Any]:
        return self._run_json(
            ADD_TRACK_TO_NAMED_PLAYLIST_SCRIPT,
            track_persistent_id,
            playlist_name,
            "1" if create else "0",
        )

    def _run_json(self, script: str, *args: str) -> Any:
        command = [self.osascript_path, "-l", "JavaScript", "-e", script]
        if args:
            command.extend(["--", *args])
        proc = subprocess.run(command, text=True, capture_output=True, timeout=self.timeout, check=False)
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip()
            raise MusicClientError(detail or f"osascript failed with exit code {proc.returncode}")
        try:
            return json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise MusicClientError(f"osascript returned invalid JSON: {exc}") from exc


def dataclass_to_dict(value: Any) -> Any:
    return asdict(value)


COMMON_JXA = r"""
ObjC.import("Foundation");

function argv(index) {
  return ObjC.unwrap($.NSProcessInfo.processInfo.arguments.objectAtIndex(index));
}

function encode(value) {
  if (value === undefined || value === null) {
    return null;
  }
  if (value instanceof Date) {
    return isNaN(value.getTime()) ? null : value.toISOString();
  }
  if (typeof value === "object") {
    return String(value);
  }
  return value;
}

function encodeList(value) {
  if (value === undefined || value === null) {
    return [];
  }
  if (Array.isArray(value)) {
    return value.map(encode);
  }
  return [encode(value)];
}

function readProp(obj, jsName, outputName, warnings) {
  try {
    return [outputName, encode(obj[jsName]())];
  } catch (error) {
    warnings.push({field: outputName, message: String(error)});
    return [outputName, null];
  }
}

function readProperties(obj) {
  try {
    return obj.properties();
  } catch (error) {
    return {};
  }
}

function readClass(obj) {
  try {
    return encode(obj.class());
  } catch (error) {
    return null;
  }
}

function uniqueTrack(collection, persistentID) {
  const matches = collection.whose({persistentID: persistentID})();
  if (matches.length !== 1) {
    throw Error("expected exactly one track for persistent ID " + persistentID);
  }
  const track = matches[0];
  if (String(track.persistentID()) !== persistentID) {
    throw Error("resolved track persistent ID does not match requested ID");
  }
  return track;
}

function verifiedMembership(playlist, persistentID) {
  if (playlist.tracks.length === 0) {
    return false;
  }
  const ids = encodeList(playlist.tracks.persistentID()).map(String);
  return ids.includes(persistentID);
}
"""


TRACK_BATCH_SCRIPT = COMMON_JXA + r"""
const args = $.NSProcessInfo.processInfo.arguments;
const start = Number(argv(6));
const limit = Number(argv(7));
const includeNonLocal = String(argv(8)) === "1";
const Music = Application("Music");
const tracks = includeNonLocal ? Music.libraryPlaylists[0].tracks : Music.libraryPlaylists[0].fileTracks;
const end = Math.min(start + limit, tracks.length);
const fields = [
  ["persistentID", "persistent_id"],
  ["databaseID", "database_id"],
  ["id", "object_id"],
  ["index", "index"],
  ["name", "name"],
  ["artist", "artist"],
  ["album", "album"],
  ["albumArtist", "album_artist"],
  ["composer", "composer"],
  ["genre", "genre"],
  ["year", "year"],
  ["trackNumber", "track_number"],
  ["trackCount", "track_count"],
  ["discNumber", "disc_number"],
  ["discCount", "disc_count"],
  ["duration", "duration"],
  ["time", "time"],
  ["bitRate", "bit_rate"],
  ["sampleRate", "sample_rate"],
  ["size", "size"],
  ["mediaKind", "media_kind"],
  ["kind", "kind"],
  ["cloudStatus", "cloud_status"],
  ["dateAdded", "date_added"],
  ["modificationDate", "modification_date"],
  ["releaseDate", "release_date"],
  ["playedCount", "played_count"],
  ["playedDate", "played_date"],
  ["skippedCount", "skipped_count"],
  ["skippedDate", "skipped_date"],
  ["rating", "rating"],
  ["ratingKind", "rating_kind"],
  ["favorited", "favorited"],
  ["disliked", "disliked"],
  ["albumRating", "album_rating"],
  ["albumRatingKind", "album_rating_kind"],
  ["albumFavorited", "album_favorited"],
  ["albumDisliked", "album_disliked"],
  ["comment", "comment"],
  ["compilation", "compilation"],
  ["bpm", "bpm"],
  ["grouping", "grouping"],
  ["work", "work"],
  ["movement", "movement"],
  ["movementNumber", "movement_number"],
  ["movementCount", "movement_count"],
  ["sortName", "sort_name"],
  ["sortArtist", "sort_artist"],
  ["sortAlbum", "sort_album"],
  ["sortAlbumArtist", "sort_album_artist"],
  ["sortComposer", "sort_composer"],
  ["purchaserAccount", "purchaser_account"],
  ["purchaserName", "purchaser_name"],
  ["downloaderAccount", "downloader_account"],
  ["downloaderName", "downloader_name"]
];
const out = [];
for (let i = start; i < end; i++) {
  const warnings = [];
  try {
    const track = tracks[i];
    const item = {
      track_class: readClass(track),
      location: null,
      location_error: null,
      warnings: warnings
    };
    for (const [jsName, outputName] of fields) {
      const pair = readProp(track, jsName, outputName, warnings);
      item[pair[0]] = pair[1];
    }
    try {
      item.location = encode(track.location());
    } catch (error) {
      item.location_error = String(error);
      if (item.track_class === "fileTrack") {
        warnings.push({field: "location", message: String(error)});
      }
    }
    out.push(item);
  } catch (error) {
    out.push({
      persistent_id: null,
      database_id: null,
      object_id: null,
      index: i + 1,
      track_class: null,
      name: null,
      warnings: [{field: "track", message: String(error)}]
    });
  }
}
JSON.stringify({tracks: out});
"""


ARTIST_SEARCH_SCRIPT = COMMON_JXA + r"""
const artistFilter = String(argv(6));
const maxResults = Number(argv(7));
const includeNonLocal = String(argv(8)) === "1";
const Music = Application("Music");
const source = includeNonLocal ? Music.libraryPlaylists[0].tracks : Music.libraryPlaylists[0].fileTracks;
const fields = [
  ["class", "track_class"],
  ["persistentID", "persistent_id"],
  ["databaseID", "database_id"],
  ["id", "object_id"],
  ["index", "index"],
  ["name", "name"],
  ["artist", "artist"],
  ["album", "album"],
  ["albumArtist", "album_artist"],
  ["composer", "composer"],
  ["genre", "genre"],
  ["year", "year"],
  ["trackNumber", "track_number"],
  ["trackCount", "track_count"],
  ["discNumber", "disc_number"],
  ["discCount", "disc_count"],
  ["duration", "duration"],
  ["time", "time"],
  ["bitRate", "bit_rate"],
  ["sampleRate", "sample_rate"],
  ["size", "size"],
  ["mediaKind", "media_kind"],
  ["kind", "kind"],
  ["cloudStatus", "cloud_status"],
  ["dateAdded", "date_added"],
  ["modificationDate", "modification_date"],
  ["releaseDate", "release_date"],
  ["playedCount", "played_count"],
  ["playedDate", "played_date"],
  ["skippedCount", "skipped_count"],
  ["skippedDate", "skipped_date"],
  ["rating", "rating"],
  ["ratingKind", "rating_kind"],
  ["favorited", "favorited"],
  ["disliked", "disliked"],
  ["albumRating", "album_rating"],
  ["albumRatingKind", "album_rating_kind"],
  ["albumFavorited", "album_favorited"],
  ["albumDisliked", "album_disliked"],
  ["comment", "comment"],
  ["compilation", "compilation"],
  ["bpm", "bpm"],
  ["grouping", "grouping"],
  ["work", "work"],
  ["movement", "movement"],
  ["movementNumber", "movement_number"],
  ["movementCount", "movement_count"],
  ["sortName", "sort_name"],
  ["sortArtist", "sort_artist"],
  ["sortAlbum", "sort_album"],
  ["sortAlbumArtist", "sort_album_artist"],
  ["sortComposer", "sort_composer"],
  ["purchaserAccount", "purchaser_account"],
  ["purchaserName", "purchaser_name"],
  ["downloaderAccount", "downloader_account"],
  ["downloaderName", "downloader_name"]
];

function readBulk(specifier, jsName) {
  try {
    return encodeList(specifier[jsName]());
  } catch (error) {
    return [];
  }
}

function recordsFromSpecifier(specifier) {
  const pids = readBulk(specifier, "persistentID");
  const count = pids.length;
  const values = {};
  for (const [jsName, outputName] of fields) {
    values[outputName] = readBulk(specifier, jsName);
  }

  const records = [];
  for (let i = 0; i < count; i++) {
    const item = {warnings: [], location_error: null};
    for (const [, outputName] of fields) {
      item[outputName] = values[outputName][i] === undefined ? null : values[outputName][i];
    }
    if (item.index === null) {
      item.index = i + 1;
    }
    item.location = null;
    try {
      item.location = encode(specifier[i].location());
    } catch (error) {
      item.location_error = String(error);
      if (item.track_class === "fileTrack") {
        item.warnings.push({field: "location", message: String(error)});
      }
    }
    records.push(item);
  }
  return records;
}

function appendUnique(records, seen, out) {
  for (const item of records) {
    if (maxResults >= 0 && out.length >= maxResults) {
      return;
    }
    const key = item.persistent_id || String(item.database_id || "") || String(item.object_id || "");
    if (key && seen[key]) {
      continue;
    }
    if (key) {
      seen[key] = true;
    }
    out.push(item);
  }
}

const out = [];
const seen = {};
try {
  appendUnique(recordsFromSpecifier(source.whose({artist: artistFilter})), seen, out);
} catch (error) {
  out.push({persistent_id: null, database_id: null, object_id: null, index: null, track_class: null, name: null, warnings: [{field: "artist", message: String(error)}]});
}

if (maxResults < 0 || out.length < maxResults) {
  try {
    appendUnique(recordsFromSpecifier(source.whose({albumArtist: artistFilter})), seen, out);
  } catch (error) {
    out.push({persistent_id: null, database_id: null, object_id: null, index: null, track_class: null, name: null, warnings: [{field: "album_artist", message: String(error)}]});
  }
}
JSON.stringify({tracks: out});
"""


PLAYLIST_TRACKS_SCRIPT = COMMON_JXA + r"""
const playlistName = String(argv(6));
const maxResults = Number(argv(7));
const includeNonLocal = String(argv(8)) === "1";
const Music = Application("Music");
const fields = [
  ["class", "track_class"],
  ["persistentID", "persistent_id"],
  ["databaseID", "database_id"],
  ["id", "object_id"],
  ["index", "index"],
  ["name", "name"],
  ["artist", "artist"],
  ["album", "album"],
  ["albumArtist", "album_artist"],
  ["composer", "composer"],
  ["genre", "genre"],
  ["year", "year"],
  ["trackNumber", "track_number"],
  ["trackCount", "track_count"],
  ["discNumber", "disc_number"],
  ["discCount", "disc_count"],
  ["duration", "duration"],
  ["time", "time"],
  ["bitRate", "bit_rate"],
  ["sampleRate", "sample_rate"],
  ["size", "size"],
  ["mediaKind", "media_kind"],
  ["kind", "kind"],
  ["cloudStatus", "cloud_status"],
  ["dateAdded", "date_added"],
  ["modificationDate", "modification_date"],
  ["releaseDate", "release_date"],
  ["playedCount", "played_count"],
  ["playedDate", "played_date"],
  ["skippedCount", "skipped_count"],
  ["skippedDate", "skipped_date"],
  ["rating", "rating"],
  ["ratingKind", "rating_kind"],
  ["favorited", "favorited"],
  ["disliked", "disliked"],
  ["albumRating", "album_rating"],
  ["albumRatingKind", "album_rating_kind"],
  ["albumFavorited", "album_favorited"],
  ["albumDisliked", "album_disliked"],
  ["comment", "comment"],
  ["compilation", "compilation"],
  ["bpm", "bpm"],
  ["grouping", "grouping"],
  ["work", "work"],
  ["movement", "movement"],
  ["movementNumber", "movement_number"],
  ["movementCount", "movement_count"],
  ["sortName", "sort_name"],
  ["sortArtist", "sort_artist"],
  ["sortAlbum", "sort_album"],
  ["sortAlbumArtist", "sort_album_artist"],
  ["sortComposer", "sort_composer"],
  ["purchaserAccount", "purchaser_account"],
  ["purchaserName", "purchaser_name"],
  ["downloaderAccount", "downloader_account"],
  ["downloaderName", "downloader_name"]
];

function optional(obj, name) {
  try {
    return encode(obj[name]());
  } catch (error) {
    return null;
  }
}

function isFolderPlaylist(playlist) {
  try {
    if (String(playlist.class()) === "folderPlaylist") {
      return true;
    }
  } catch (error) {
  }
  try {
    return String(playlist.specialKind()) === "folder";
  } catch (error) {
    return false;
  }
}

function playlistRecord(playlist) {
  const trackIDs = [];
  const databaseIDs = [];
  try {
    const allTracks = playlist.tracks;
    trackIDs.push(...encodeList(allTracks.persistentID()));
    databaseIDs.push(...encodeList(allTracks.databaseID()));
  } catch (error) {
  }
  return {
    persistent_id: optional(playlist, "persistentID"),
    object_id: optional(playlist, "id"),
    index: optional(playlist, "index"),
    name: optional(playlist, "name"),
    playlist_class: optional(playlist, "class"),
    special_kind: optional(playlist, "specialKind"),
    visible: optional(playlist, "visible"),
    smart: optional(playlist, "smart"),
    genius: optional(playlist, "genius"),
    shared: optional(playlist, "shared"),
    duration: null,
    size: null,
    time: null,
    track_count: Math.max(trackIDs.length, databaseIDs.length),
    track_persistent_ids: trackIDs,
    track_database_ids: databaseIDs,
    warnings: []
  };
}

function readBulk(specifier, jsName) {
  try {
    return encodeList(specifier[jsName]());
  } catch (error) {
    return [];
  }
}

function recordsFromSpecifier(specifier) {
  const pids = readBulk(specifier, "persistentID");
  const count = maxResults >= 0 ? Math.min(maxResults, pids.length) : pids.length;
  const values = {};
  for (const [jsName, outputName] of fields) {
    values[outputName] = readBulk(specifier, jsName);
  }

  const records = [];
  for (let i = 0; i < count; i++) {
    const item = {warnings: [], location_error: null};
    for (const [, outputName] of fields) {
      item[outputName] = values[outputName][i] === undefined ? null : values[outputName][i];
    }
    if (item.index === null) {
      item.index = i + 1;
    }
    item.location = null;
    try {
      item.location = encode(specifier[i].location());
    } catch (error) {
      item.location_error = String(error);
      if (item.track_class === "fileTrack") {
        item.warnings.push({field: "location", message: String(error)});
      }
    }
    records.push(item);
  }
  return records;
}

const matches = [];
const playlists = Music.playlists;
for (let i = 0; i < playlists.length; i++) {
  try {
    const playlist = playlists[i];
    if (String(playlist.name()) === playlistName && !isFolderPlaylist(playlist)) {
      matches.push(playlist);
    }
  } catch (error) {
  }
}

const warnings = [];
if (matches.length === 0) {
  warnings.push({scope: "playlist_search", item_id: playlistName, message: "playlist not found"});
  JSON.stringify({playlist: null, tracks: [], warnings: warnings});
} else if (matches.length > 1) {
  warnings.push({scope: "playlist_search", item_id: playlistName, message: "multiple playlists have this name; refusing ambiguous playlist scan"});
  JSON.stringify({playlist: null, tracks: [], warnings: warnings});
} else {
  const playlist = matches[0];
  const source = includeNonLocal ? playlist.tracks : playlist.fileTracks;
  const out = recordsFromSpecifier(source);
  JSON.stringify({playlist: playlistRecord(playlist), tracks: out, warnings: warnings});
}
"""


PLAYLIST_SCRIPT = COMMON_JXA + r"""
const args = $.NSProcessInfo.processInfo.arguments;
const index = Number(argv(6));
const includeTrackIds = String(argv(7)) === "1";
const Music = Application("Music");
const playlist = Music.playlists[index];
const warnings = [];
function optional(name) {
  try {
    return encode(playlist[name]());
  } catch (error) {
    return null;
  }
}
const item = {
  persistent_id: optional("persistentID"),
  object_id: optional("id"),
  index: optional("index"),
  name: optional("name"),
  playlist_class: optional("class"),
  special_kind: optional("specialKind"),
  visible: optional("visible"),
  smart: optional("smart"),
  genius: optional("genius"),
  shared: optional("shared"),
  duration: null,
  size: null,
  time: null,
  track_count: null,
  track_persistent_ids: [],
  track_database_ids: [],
  warnings: warnings
};
if (includeTrackIds) {
  try {
    const tracks = playlist.tracks;
    item.track_persistent_ids = encodeList(tracks.persistentID());
    item.track_database_ids = encodeList(tracks.databaseID());
    item.track_count = Math.max(item.track_persistent_ids.length, item.track_database_ids.length);
  } catch (error) {
    warnings.push({field: "tracks", message: String(error)});
  }
}
JSON.stringify({playlist: item});
"""


PLAYLIST_BATCH_SCRIPT = COMMON_JXA + r"""
const start = Number(argv(6));
const limit = Number(argv(7));
const includeTrackIds = String(argv(8)) === "1";
const Music = Application("Music");
const playlists = Music.playlists;
const end = Math.min(start + limit, playlists.length);

function optional(playlist, name) {
  try {
    return encode(playlist[name]());
  } catch (error) {
    return null;
  }
}

function playlistRecord(playlist) {
  const warnings = [];
  const item = {
    persistent_id: optional(playlist, "persistentID"),
    object_id: optional(playlist, "id"),
    index: optional(playlist, "index"),
    name: optional(playlist, "name"),
    playlist_class: optional(playlist, "class"),
    special_kind: optional(playlist, "specialKind"),
    visible: optional(playlist, "visible"),
    smart: optional(playlist, "smart"),
    genius: optional(playlist, "genius"),
    shared: optional(playlist, "shared"),
    duration: null,
    size: null,
    time: null,
    track_count: null,
    track_persistent_ids: [],
    track_database_ids: [],
    warnings: warnings
  };
  if (includeTrackIds) {
    try {
      const tracks = playlist.tracks;
      item.track_persistent_ids = encodeList(tracks.persistentID());
      item.track_database_ids = encodeList(tracks.databaseID());
      item.track_count = Math.max(item.track_persistent_ids.length, item.track_database_ids.length);
    } catch (error) {
      warnings.push({field: "tracks", message: String(error)});
    }
  }
  return item;
}

const out = [];
for (let i = start; i < end; i++) {
  try {
    out.push(playlistRecord(playlists[i]));
  } catch (error) {
    out.push({
      persistent_id: null,
      object_id: null,
      index: i + 1,
      name: null,
      playlist_class: null,
      special_kind: null,
      visible: null,
      smart: null,
      genius: null,
      shared: null,
      duration: null,
      size: null,
      time: null,
      track_count: null,
      track_persistent_ids: [],
      track_database_ids: [],
      warnings: [{field: "playlist", message: String(error)}]
    });
  }
}
JSON.stringify({playlists: out});
"""


ADD_TRACK_TO_PLAYLIST_SCRIPT = COMMON_JXA + r"""
const trackPersistentID = String(argv(6));
const playlistPersistentID = String(argv(7));
const Music = Application("Music");

function first(specifier) {
  try {
    return specifier.length ? specifier[0] : null;
  } catch (error) {
    return null;
  }
}

const track = uniqueTrack(Music.libraryPlaylists[0].tracks, trackPersistentID);
if (!track) {
  JSON.stringify({ok: false, message: "track not found", track_persistent_id: trackPersistentID});
} else {
  const playlist = first(Music.playlists.whose({persistentID: playlistPersistentID}));
  if (!playlist) {
    JSON.stringify({ok: false, message: "playlist not found", playlist_persistent_id: playlistPersistentID});
  } else {
    try {
      if (String(playlist.persistentID()) !== playlistPersistentID) {
        throw Error("resolved playlist persistent ID does not match requested ID");
      }
      if (String(playlist.class()) !== "userPlaylist" || playlist.smart() || String(playlist.specialKind()) !== "none") {
        throw Error("destination is not an editable user playlist; smart and subscription playlist memberships cannot be added");
      }
      const alreadyPresent = verifiedMembership(playlist, trackPersistentID);
      if (!alreadyPresent) {
        Music.duplicate(track, {to: playlist});
      }
      if (!verifiedMembership(playlist, trackPersistentID)) {
        throw Error("playlist verification failed: requested track is absent after addition; inspect playlist before retrying");
      }
      JSON.stringify({
        ok: true,
        verified: true,
        already_present: alreadyPresent,
        message: alreadyPresent ? "track already present in playlist; membership verified" : "track added to playlist; membership verified",
        track_persistent_id: trackPersistentID,
        playlist_persistent_id: playlistPersistentID
      });
    } catch (error) {
      JSON.stringify({ok: false, message: String(error)});
    }
  }
}
"""


ADD_TRACK_TO_NAMED_PLAYLIST_SCRIPT = COMMON_JXA + r"""
const trackPersistentID = String(argv(6));
const playlistName = String(argv(7));
const createPlaylist = String(argv(8)) === "1";
const Music = Application("Music");

function first(specifier) {
  try {
    return specifier.length ? specifier[0] : null;
  } catch (error) {
    return null;
  }
}

function playlistRecord(playlist) {
  return {
    persistent_id: encode(playlist.persistentID()),
    name: encode(playlist.name())
  };
}

function isEditableUserPlaylist(playlist) {
  try {
    if (String(playlist.class()) !== "userPlaylist") {
      return false;
    }
  } catch (error) {
    return false;
  }
  try {
    if (playlist.smart()) {
      return false;
    }
  } catch (error) {
    return false;
  }
  try {
    const specialKind = String(playlist.specialKind());
    if (specialKind !== "none") {
      return false;
    }
  } catch (error) {
    return false;
  }
  return true;
}

function matchingEditablePlaylists(name) {
  const matches = [];
  const playlists = Music.playlists;
  for (let i = 0; i < playlists.length; i++) {
    try {
      const playlist = playlists[i];
      if (String(playlist.name()) === name && isEditableUserPlaylist(playlist)) {
        matches.push(playlist);
      }
    } catch (error) {
    }
  }
  return matches;
}

const track = uniqueTrack(Music.libraryPlaylists[0].tracks, trackPersistentID);
if (!track) {
  JSON.stringify({ok: false, message: "track not found", track_persistent_id: trackPersistentID});
} else {
  let matches = matchingEditablePlaylists(playlistName);
  let playlist = null;
  if (matches.length > 1) {
    JSON.stringify({ok: false, message: "multiple editable playlists have this name; refusing ambiguous staging target", playlist_name: playlistName});
  } else {
    if (matches.length === 1) {
      playlist = matches[0];
    } else if (createPlaylist) {
      try {
        playlist = Music.make({new: "playlist", withProperties: {name: playlistName}});
      } catch (error) {
        JSON.stringify({ok: false, message: "could not create review playlist: " + String(error), playlist_name: playlistName});
      }
    } else {
      JSON.stringify({ok: false, message: "review playlist not found", playlist_name: playlistName});
    }

    if (playlist) {
      const playlistPersistentID = encode(playlist.persistentID());
      const existing = verifiedMembership(playlist, trackPersistentID);
      if (existing) {
        JSON.stringify({
          ok: true,
          verified: true,
          already_present: true,
          message: "track already present in review playlist",
          track_persistent_id: trackPersistentID,
          playlist_name: playlistName,
          playlist_persistent_id: playlistPersistentID
        });
      } else {
        try {
          Music.duplicate(track, {to: playlist});
          if (!verifiedMembership(playlist, trackPersistentID)) {
            throw Error("review playlist verification failed: requested track is absent after addition; inspect playlist before retrying");
          }
          JSON.stringify({
            ok: true,
            verified: true,
            already_present: false,
            message: "track added to review playlist",
            track_persistent_id: trackPersistentID,
            playlist_name: playlistName,
            playlist_persistent_id: playlistPersistentID
          });
        } catch (error) {
          JSON.stringify({ok: false, message: String(error), playlist_name: playlistName, playlist_persistent_id: playlistPersistentID});
        }
      }
    }
  }
}
"""
