import unittest
import json
import shutil
import subprocess

from music_deduper.music_client import (
    ARTIST_SEARCH_SCRIPT, COMMON_JXA, ADD_TRACK_TO_NAMED_PLAYLIST_SCRIPT,
    ADD_TRACK_TO_PLAYLIST_SCRIPT,
)


class MusicClientScriptTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node is used only to simulate JXA write results")
    def test_playlist_writes_verify_actual_membership(self):
        mock = r'''
function argv(i) { return i === 6 ? 'COPY' : i === 7 ? 'REVIEW' : '0'; }
const intended = {persistentID: () => 'COPY'};
const wrong = {persistentID: () => 'MASTER'};
const members = [];
const target = {
  persistentID: () => 'REVIEW', name: () => 'REVIEW',
  class: () => 'userPlaylist', smart: () => false, specialKind: () => 'none',
  tracks: {
    get length() { return members.length; },
    persistentID: () => {
      if (!members.length) throw Error("Can't get object. (-1728)");
      return members.map(t => t.persistentID());
    }
  }
};
const allTracks = {whose: () => () => [intended]};
const playlists = [target];
playlists.whose = () => ({length: 1, 0: target});
function Application() { return {
  libraryPlaylists: [{tracks: allTracks}], playlists,
  duplicate: track => members.push(WRONG ? wrong : track)
}; }
'''
        for script in (ADD_TRACK_TO_NAMED_PLAYLIST_SCRIPT, ADD_TRACK_TO_PLAYLIST_SCRIPT):
            for wrong in (False, True):
                with self.subTest(named=script == ADD_TRACK_TO_NAMED_PLAYLIST_SCRIPT, wrong=wrong):
                    source = script.replace(COMMON_JXA, COMMON_JXA + mock)
                    harness = "const vm=require('vm');const fs=require('fs');const x=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(String(vm.runInNewContext(x.source,{ObjC:{import(){}},WRONG:x.wrong})));"
                    result = subprocess.run([shutil.which("node"), "-e", harness],
                                            input=json.dumps({"source": source, "wrong": wrong}),
                                            capture_output=True, text=True, timeout=10, check=True)
                    data = json.loads(result.stdout)
                    self.assertEqual(data['ok'], not wrong)
                    if wrong:
                        self.assertIn('verification failed', data['message'])
                    else:
                        self.assertTrue(data['verified'])

    def test_artist_search_reads_location_even_when_cloud_tracks_are_included(self) -> None:
        self.assertIn("item.location = encode(specifier[i].location())", ARTIST_SEARCH_SCRIPT)
        self.assertNotIn("if (!includeNonLocal)", ARTIST_SEARCH_SCRIPT)


if __name__ == "__main__":
    unittest.main()
