from unittest.mock import Mock

import pytest

import jukebox.playlistgenerator as playlistgenerator
from jukebox.library import LibraryError
from jukebox.playlistgenerator import PlaylistCollector


def test_pdf_is_excluded_from_folder_content_and_playlist(tmp_path):
    mp3 = tmp_path / 'track.mp3'
    mp3.touch()
    (tmp_path / 'booklet.pdf').touch()

    collector = PlaylistCollector(str(tmp_path))
    collector.parse()
    assert list(collector) == [str(mp3)]

    collector.get_directory_content()
    assert [entry['name'] for entry in collector.playlist] == ['track.mp3']


def test_folder_content_cannot_escape_music_library_by_path(tmp_path):
    music = tmp_path / 'music'
    music.mkdir()
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'private.mp3').touch()
    collector = PlaylistCollector(str(music))

    with pytest.raises(LibraryError) as traversal_error:
        collector.get_directory_content('../outside')
    assert traversal_error.value.code == 'invalid_path'

    with pytest.raises(LibraryError):
        collector.get_directory_content(str(outside))

    collector.parse('../outside')
    assert list(collector) == []


@pytest.fixture
def library_with_external_symlink(tmp_path):
    music = tmp_path / 'music'
    music.mkdir()
    usb = tmp_path / 'usb'
    (usb / 'disc1').mkdir(parents=True)
    (usb / 'disc1' / '01.mp3').touch()
    (usb / 'intro.mp3').touch()
    (music / 'Stick').symlink_to(usb, target_is_directory=True)
    return music


def test_symlinked_folder_outside_library_is_played(library_with_external_symlink):
    music = library_with_external_symlink
    collector = PlaylistCollector(str(music))

    collector.parse('Stick', recursive=True)

    assert list(collector) == [str(music / 'Stick' / 'intro.mp3'), str(music / 'Stick' / 'disc1' / '01.mp3')]


def test_symlinked_folder_outside_library_can_be_browsed(library_with_external_symlink):
    collector = PlaylistCollector(str(library_with_external_symlink))

    collector.get_directory_content('Stick')

    assert [entry['name'] for entry in collector.playlist] == ['disc1', 'intro.mp3']


def test_missing_folder_gives_empty_playlist(tmp_path):
    collector = PlaylistCollector(str(tmp_path))

    collector.parse('does-not-exist', recursive=True)

    assert list(collector) == []


def _response(content, encoding='utf-8', status_code=200):
    return Mock(content=content, encoding=encoding, status_code=status_code)


FEED = (b'<rss><channel><item><enclosure url="https://example.org/a.mp3?x=1&amp;y=2" length="1" type="audio/mpeg"/>'
        b'</item><item><enclosure type="audio/mpeg" url=\'https://example.org/b.mp3\'/></item></channel></rss>')


def test_podcast_feed_on_one_line_yields_all_enclosures(monkeypatch):
    get = Mock(return_value=_response(FEED))
    monkeypatch.setattr(playlistgenerator.requests, 'get', get)
    playlist = []

    playlistgenerator.decode_podcast_core('https://example.org/feed.xml', playlist)

    assert [entry.path for entry in playlist] == ['https://example.org/a.mp3?x=1&y=2', 'https://example.org/b.mp3']
    assert get.call_args.kwargs['timeout'] == playlistgenerator.PODCAST_FETCH_TIMEOUT


@pytest.mark.parametrize('encoding', [None, 'no-such-encoding'])
def test_podcast_feed_without_usable_encoding_falls_back_to_utf8(monkeypatch, encoding):
    monkeypatch.setattr(playlistgenerator.requests, 'get', Mock(return_value=_response(FEED, encoding=encoding)))
    playlist = []

    playlistgenerator.decode_podcast_core('https://example.org/feed.xml', playlist)

    assert len(playlist) == 2


def test_podcast_http_error_adds_nothing(monkeypatch):
    monkeypatch.setattr(playlistgenerator.requests, 'get', Mock(return_value=_response(FEED, status_code=404)))
    playlist = []

    playlistgenerator.decode_podcast_core('https://example.org/feed.xml', playlist)

    assert playlist == []


def test_podcast_url_in_m3u_is_expanded(monkeypatch, tmp_path):
    monkeypatch.setattr(playlistgenerator.requests, 'get', Mock(return_value=_response(FEED)))
    (tmp_path / 'list.m3u').write_text('#EXTM3U\nhttps://example.org/feed.xml\nhttps://radio.example.org/live\nlocal.mp3\n')
    collector = PlaylistCollector(str(tmp_path))

    collector.parse()

    assert list(collector) == [
        'https://example.org/a.mp3?x=1&y=2',
        'https://example.org/b.mp3',
        'https://radio.example.org/live',
        str(tmp_path / 'local.mp3'),
    ]
