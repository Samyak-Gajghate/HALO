"""HALO sources. The renderer passes provider IDs, never arbitrary download paths."""
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse as url
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import yt_dlp

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')/'halo-player'
LOCAL = DATA/'library.json'
YT = 'https://www.youtube.com/watch?v='
SC_HOSTS = {'soundcloud.com', 'www.soundcloud.com', 'm.soundcloud.com', 'on.soundcloud.com'}
OPTS = dict(quiet=True, no_warnings=True, noplaylist=True, cachedir=False,
            socket_timeout=8, retries=1, extractor_retries=1)


def source(link):
    u = url.urlsplit(link)
    if u.scheme != 'https' or u.hostname != u.netloc:
        raise ValueError('Use an HTTPS track link.')
    if u.hostname in SC_HOSTS:
        return 'SoundCloud'
    if u.hostname in {'youtu.be', 'youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com'}:
        return 'YouTube'
    raise ValueError('Paste a YouTube, YouTube Music or SoundCloud track link.')


def request(path, **params):
    req = urllib.request.Request(path+'?'+url.urlencode(params), headers={'User-Agent':'HALO Linux/1.0'})
    with urllib.request.urlopen(req, timeout=10) as res:
        return json.loads(res.read(4*1024*1024))


def song(code, name, artist, seconds, provider, cover='', album=''):
    return dict(id=code,title=name or 'Untitled',artist=artist or 'Unknown artist',
                duration=float(seconds or 0),provider=provider,cover=cover or '',album=album or '')


def search(provider, text):
    text = text.strip()[:350]
    if provider == 'Audius':
        rows = request('https://api.audius.co/v1/tracks/'+('search' if text else 'trending'),
                       limit=25, **({'query':text} if text else {}))['data']
        return [song('au:'+r['id'],r['title'],r['user']['name'],r.get('duration'),provider,
                     (r.get('artwork') or {}).get('480x480'), r.get('genre'))
                for r in rows if r.get('is_streamable',True) and not r.get('is_stream_gated')]
    if provider in ('IN','US'):
        rows = request('https://itunes.apple.com/search',country=provider,term=text,
                       entity='song',media='music',limit=30)['results']
        return [song('cat:'+str(r['trackId']),r['trackName'],r['artistName'],
                     r.get('trackTimeMillis',0)/1000,'Catalog',r.get('artworkUrl100'),
                     r.get('collectionName')) for r in rows if r.get('trackId') and r.get('trackName')]
    direct = '://' in text
    if direct:
        provider = source(text)
    if provider not in ('YouTube','SoundCloud'):
        raise ValueError('Unknown provider')
    cloud = provider == 'SoundCloud'
    target = text if direct else ('scsearch8:' if cloud else 'ytsearch10:')+text
    with yt_dlp.YoutubeDL(dict(OPTS,extract_flat=not direct,playlistend=10)) as client:
        info=client.extract_info(target,download=False)
    hits=[]
    for r in info.get('entries',[info]):
        if not r or r.get('is_live') or r.get('has_drm') or not r.get('id'):
            continue
        if cloud:
            link=r.get('webpage_url') or r.get('url','')
            if url.urlsplit(link).hostname not in SC_HOSTS:
                link='https://soundcloud.com/tracks/'+str(r['id'])
            code='sc:'+link
        else:
            code='yt:'+r['id']
        art = r.get('thumbnail') or ((r.get('thumbnails') or [{}])[-1]).get('url')
        hits.append(song(code,r.get('track') or r.get('title'),r.get('artist') or r.get('channel')
                         or r.get('uploader'),r.get('duration'),provider,art,r.get('album')))
    return hits


@lru_cache(maxsize=100)
def lyrics(title,artist,duration):
    if ' - ' in title:
        artist,title=title.split(' - ',1)
    title=re.sub(r'(?i) *[([](official |full )?(audio|video|music video|lyrics?|hd|4k)[])]','',title)
    artist=artist.removesuffix(' - Topic')
    norm=lambda s: re.sub(r'\W','',s.casefold())
    rows=request('https://lrclib.net/api/search',track_name=title,artist_name=artist)
    matches=[(abs(float(r.get('duration') or 0)-duration),r['syncedLyrics']) for r in rows
             if r.get('syncedLyrics') and norm(r.get('trackName',''))==norm(title)
             and norm(artist) in norm(r.get('artistName',''))]
    return min((pair for pair in matches if pair[0]<=4),default=(0,''))[1]


def library():
    try:
        return json.loads(LOCAL.read_text())
    except (OSError,ValueError):
        return {}


def import_files(files):
    result=library()
    added=[]
    for path in map(Path,files):
        try:
            meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-protocol_whitelist',
                'file','-show_format','-of','json',str(path)],timeout=12))['format']
            tags={k.lower():v for k,v in meta.get('tags',{}).items()}
            code='local:'+hashlib.sha256(os.fsencode(path)).hexdigest()
            item=song(code,tags.get('title',path.stem),tags.get('artist'),meta['duration'],
                      'Local',album=tags.get('album'))
            result[code]=dict(path=str(path),item=item)
            added.append(item)
        except (ValueError,KeyError,subprocess.SubprocessError):
            continue
    DATA.mkdir(parents=True,exist_ok=True)
    tmp=LOCAL.with_suffix('.tmp')
    tmp.write_text(json.dumps(result))
    tmp.replace(LOCAL)
    return added


def sidecar(code):
    if code=='demo':
        return (ROOT/'demo.lrc').read_text()
    if code.startswith('local:'):
        path=Path(library()[code]['path']).with_suffix('.lrc')
        if path.is_file() and path.stat().st_size<=524288:
            return path.read_text(encoding='utf-8-sig')
    return ''


class Track:
    def __init__(self, code):
        self.code=code
        self.worker=None
        self.decoder=None
        self.next_chunk=None
        self.lock=threading.Lock()
        self.cache={}
        self.closed=False
        self.updated=time.monotonic()

    def close(self):
        self.closed=True
        for proc in (self.worker,self.decoder):
            if proc and proc.poll() is None:
                proc.kill()

    def open(self):
        code=self.code
        self.rate=48000
        self.remote=False
        if re.fullmatch(r'yt:[a-zA-Z0-9_-]{11}',code):
            self.worker=subprocess.Popen([sys.executable,str(ROOT/'stream.py'),YT+code[3:]],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            if self.closed:
                self.close()
                raise InterruptedError
            timer=threading.Timer(40,self.close)
            timer.start()
            try:
                meta=json.loads(self.worker.stdout.readline(65536))
                if meta['id']!=code[3:]:
                    raise ValueError('Recording changed')
                self.rate=meta['rate']
                self.frames=meta['frames']
            finally:
                timer.cancel()
        else:
            if code=='demo':
                self.path=str(ROOT/'demo.mp3')
            elif code.startswith('local:'):
                self.path=library()[code]['path']
            elif re.fullmatch(r'au:[A-Za-z0-9_-]+',code):
                self.path='https://api.audius.co/v1/tracks/'+code[3:]+'/stream'
                self.remote=True
            elif code.startswith('sc:') and source(code[3:])=='SoundCloud':
                with yt_dlp.YoutubeDL(dict(OPTS,format='bestaudio[protocol=https]/bestaudio')) as client:
                    info=client.extract_info(code[3:],download=False)
                    self.path=info['url']
                if not self.path.startswith('https://'):
                    raise ValueError('Unavailable format')
                self.remote=True
            else:
                raise ValueError('Unknown track')
            self.protocols='https,tls,tcp,crypto,http' if self.remote else 'file'
            duration=float(subprocess.check_output(['ffprobe','-v','error','-protocol_whitelist',self.protocols,
                 '-show_entries','format=duration','-of','csv=p=0',self.path],
                 stderr=subprocess.DEVNULL,timeout=16))
            count=round(duration*self.rate)
            if not 0<count<=self.rate*86400:
                raise ValueError('Unsupported duration')
            self.frames=[min(self.rate*10,count-i) for i in range(0,count,self.rate*10)]
        return dict(rate=self.rate,frames=self.frames)

    def remote_audio(self,i,length):
        # Keep one decoder across segment boundaries. Pipe backpressure limits
        # read-ahead. Some HLS playlists reset timestamps at each fragment.
        # Retry an empty fast seek by counting decoded samples from the start.
        for fallback in (False,True):
            if i!=self.next_chunk or fallback:
                if self.decoder:
                    self.decoder.kill()
                    self.decoder.wait()
                    self.decoder.stdout.close()
                start=10*i
                seek=['-ss',str(start)] if start and not fallback else []
                trim=['-af',f'aresample={self.rate},atrim=start_sample={self.rate*start}'] if fallback else []
                self.decoder=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-protocol_whitelist',
                    self.protocols,*seek,'-i',self.path,'-map','0:a:0',*trim,
                    '-ac','2','-ar',str(self.rate),'-f','s16le','pipe:1'],
                    stderr=subprocess.DEVNULL,stdout=subprocess.PIPE)
                if self.closed:
                    self.close()
                    raise InterruptedError
            timer=threading.Timer(32,self.decoder.kill)
            timer.start()
            try:
                raw=self.decoder.stdout.read(length)
            finally:
                timer.cancel()
            self.next_chunk=i+1
            if raw or not i or fallback:
                return raw

    def data(self,i):
        with self.lock:
            if self.closed or not 0<=i<len(self.frames):
                raise ValueError('Invalid audio range')
            if i in self.cache:
                return self.cache[i]
            length=self.frames[i]*4
            if self.worker:
                timer=threading.Timer(25,self.close)
                timer.start()
                try:
                    self.worker.stdin.write(f'{i}\n'.encode())
                    self.worker.stdin.flush()
                    raw=self.worker.stdout.read(length)
                finally:
                    timer.cancel()
            elif self.remote:
                raw=self.remote_audio(i,length)
            else:
                raw=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-protocol_whitelist',
                    self.protocols,'-ss',str(10*i),'-i',self.path,'-map','0:a:0',
                    '-af',f'aresample={self.rate},asetpts=N/SR/TB,atrim=end_sample={self.frames[i]}',
                    '-ac','2','-ar',str(self.rate),'-f','s16le','pipe:1'],
                    stderr=subprocess.DEVNULL, timeout=22)
            if not self.worker and raw and i==len(self.frames)-1 and abs(len(raw)-length)<self.rate*2:
                raw=raw[:length].ljust(length,b'\0')
            if len(raw)!=length:
                raise IOError('Truncated audio')
            if len(self.cache)>=3:
                del self.cache[next(iter(self.cache))]
            self.cache[i]=raw
            return raw
