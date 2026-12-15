"""Native Ubuntu window. Only the bundled page receives the local playback bridge."""
import json
import sys
import threading
import time
import base64
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PyQt6.QtCore import QObject, QUrl, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import QApplication, QFileDialog
from PyQt6.QtWebChannel import QWebChannel
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings, QWebEngineProfile
from PyQt6.QtWebEngineWidgets import QWebEngineView

from media import ROOT, DATA, Track, import_files, library, lyrics, search, sidecar


class Pool:
    """Coalesce foreground and speculative opens, protecting the playing track."""
    def __init__(self):
        self.lock=threading.Lock()
        self.entries={}
        self.active=None
        self.resolvers=ThreadPoolExecutor(max_workers=4)

    def remove(self,code):
        track, future=self.entries.pop(code)
        future.cancel()
        track.close()

    def expire(self):
        with self.lock:
            for code,(track,_) in list(self.entries.items()):
                if code!=self.active and time.monotonic()-track.updated>180:
                    self.remove(code)

    def get(self,code,active=False,retry=False):
        with self.lock:
            if active:
                self.active=code
            if retry and code in self.entries:
                self.remove(code)
            if code not in self.entries:
                if len(self.entries)>=4:
                    candidates=[k for k in self.entries if k!=self.active]
                    self.remove(min(candidates,key=lambda k:self.entries[k][0].updated))
                track=Track(code)
                self.entries[code]=(track,self.resolvers.submit(track.open))
            track,future=self.entries[code]
            track.updated=time.monotonic()
        try:
            return track,future.result(timeout=45)
        except Exception:
            with self.lock:
                if self.entries.get(code,(None,))[0] is track:
                    self.remove(code)
            raise

    def stop(self):
        with self.lock:
            for code in list(self.entries):
                self.remove(code)
        self.resolvers.shutdown(wait=False,cancel_futures=True)


class Bridge(QObject):
    reply=pyqtSignal(int,str,bool)
    def __init__(self,view):
        super().__init__(view)
        self.view=view
        self.pool=Pool()
        self.io=ThreadPoolExecutor(max_workers=8)
        self.media=ThreadPoolExecutor(max_workers=3)
        self.imports=ThreadPoolExecutor(max_workers=1)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.pool.expire)
        self.timer.start(30000)
        self.closed=False

    def stop(self):
        self.closed=True
        self.pool.stop()
        for workers in (self.io,self.media,self.imports):
            workers.shutdown(wait=False,cancel_futures=True)

    @pyqtSlot(int,str,str)
    def send(self,key,op,raw):
        if self.closed:
            return
        args=json.loads(raw)
        if op=='fullscreen':
            self.view.showNormal() if self.view.isFullScreen() else self.view.showFullScreen()
            self.reply.emit(key,'true',True)
            return
        if op=='import':
            args=[QFileDialog.getOpenFileNames(self.view,'Add music',str(Path.home()/'Music'),
                'Music (*.mp3 *.wav *.flac *.aac *.m4a *.ogg *.opus *.aiff *.webm)')[0]]
        if op=='export':
            name=QFileDialog.getSaveFileName(self.view,'Export theme','color.ini','Themes (*.ini)')[0]
            if name:
                try:
                    Path(name).write_text(args[0],encoding='utf-8')
                except OSError:
                    self.reply.emit(key,json.dumps('Could not write theme'),False)
                    return
            self.reply.emit(key,json.dumps(bool(name)),True)
            return
        workers=self.media if op in ('open','audio') else self.imports if op=='import' else self.io
        workers.submit(self.perform,key,op,args)

    def perform(self,key,op,args):
        try:
            if op=='library':
                result=[x['item'] for x in library().values()]
            elif op=='import':
                result=import_files(*args)
            elif op=='search':
                result=search(*args)
            elif op=='lyrics':
                result=lyrics(*args)
            elif op=='sidecar':
                result=sidecar(*args)
            elif op=='open':
                result=self.pool.get(args[0],True,args[1])[1]
            elif op=='prime':
                track,_=self.pool.get(args[0])
                track.data(0)
                result=True
            elif op=='audio':
                track,_=self.pool.get(args[0])
                result=base64.b64encode(track.data(args[1])).decode('ascii')
            else:
                raise ValueError
            payload=json.dumps(result)
            ok=True
        except Exception as exc:
            payload=json.dumps(type(exc).__name__)
            ok=False
        if not self.closed:
            self.reply.emit(key,payload,ok)


class Page(QWebEnginePage):
    def acceptNavigationRequest(self, target, kind, main):
        return main and target==QUrl.fromLocalFile(str(ROOT/'index.html'))

    def javaScriptConsoleMessage(self,level,message,line,source):
        if level==QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            print(f'UI line {line}: {message[:200]}',file=sys.stderr)
        if '--smoke' in sys.argv and message.startswith('HALO_TEST'):
            print(message,flush=True)
            QApplication.exit(0 if message=='HALO_TEST PASS' else 1)


if __name__=='__main__':
    app=QApplication(['HALO'])
    app.setOrganizationName('HALO')
    app.setApplicationName('HALO Linux')
    window=QWebEngineView()
    profile=QWebEngineProfile("HALOPlayer",app)
    page=Page(profile,window)
    window.setPage(page)
    page.settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture,False)
    page.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls,True)
    channel=QWebChannel(page)
    bridge=Bridge(window)
    channel.registerObject('halo',bridge)
    page.setWebChannel(channel)
    app.aboutToQuit.connect(bridge.stop)
    window.setWindowTitle('HALO')
    window.resize(1170,760)
    window.setMinimumSize(850,570)
    if '--smoke' in sys.argv:
        page.setAudioMuted(True)
        page.loadFinished.connect(lambda ok:page.runJavaScript((ROOT/'smoke.js').read_text()) if ok else QApplication.exit(1))
        QTimer.singleShot(50000,lambda:QApplication.exit(2))
    window.load(QUrl.fromLocalFile(str(ROOT/'index.html')))
    window.show()
    result=app.exec()
    from PyQt6 import sip
    sip.delete(window)
    sip.delete(profile)
    sys.exit(result)
