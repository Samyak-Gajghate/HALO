import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import media


class MediaTests(unittest.TestCase):
    def test_import_and_seek(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(media, 'DATA',Path(folder)), patch.object(media,'LOCAL',Path(folder)/'library.json'):
                item, = media.import_files([media.ROOT/'demo.mp3'])
                self.assertEqual(item['provider'],'Local')
                self.assertIn('[00:04',media.sidecar(item['id']))
                track=media.Track(item['id'])
                meta=track.open()
                for i in [2,0,1,3]:
                    raw=track.data(i)
                    self.assertEqual(len(raw),meta['frames'][i]*4)
                    self.assertTrue(any(raw))
                self.assertLessEqual(len(track.cache),3)
                with self.assertRaises(ValueError):
                    track.data(-1)
                track.close()

    def test_recognized_sources(self):
        self.assertEqual(media.source('https://music.youtube.com/watch?v=test'),'YouTube')
        for link in ['file:///etc/passwd','https://youtube.com.example.org/', 'https://youtube.com@localhost']:
            with self.assertRaises(ValueError):
                media.source(link)

    def test_lyrics_duration(self):
        with patch.object(media,'request',return_value=[dict(duration=180,trackName='Track',
                   artistName='Artist',syncedLyrics='[00:01]Test')]):
            self.assertTrue(media.lyrics('Track','Artist',183))
            self.assertFalse(media.lyrics('Track','Artist',192))
