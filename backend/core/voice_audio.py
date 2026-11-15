"""Explicit-session laptop audio; no recording files or background listening."""
import threading
import time
from core.provider_contracts import AudioChunk, AudioFormat


def _route(device, direction):
    """Prefer Windows shared-mode audio; retain explicit device selection."""
    import sounddevice as sd
    if device is None:
        for host in sd.query_hostapis():
            if host['name'] == 'Windows WASAPI':
                candidate = host['default_' + direction + '_device']
                if candidate >= 0:
                    device = candidate
                break
    info = sd.query_devices(device, direction)
    host = sd.query_hostapis(info['hostapi'])
    extra = sd.WasapiSettings(auto_convert=True) if host['name'] == 'Windows WASAPI' else None
    return device, extra


def devices():
    import sounddevice as sd
    return tuple({'id':i,'name':d['name'],'input_channels':d['max_input_channels'],
                  'output_channels':d['max_output_channels'],'sample_rate':d['default_samplerate'],
                  'host_api':sd.query_hostapis(d['hostapi'])['name'],
                  'classification':_classification(d['name'])}
                 for i,d in enumerate(sd.query_devices()))


def _classification(name):
    if 'usb' in name.casefold():return 'usb_external'
    if 'intel' in name.casefold() and ('microphone array' in name.casefold() or 'speakers' in name.casefold()):
        return 'builtin_name_identified'
    return 'unknown'


def endpoint(device,direction):
    import sounddevice as sd
    info=sd.query_devices(device,direction)
    return {'id':device,'name':info['name'],'host_api':sd.query_hostapis(info['hostapi'])['name'],
            'classification':_classification(info['name']),'recorded_at':'stream_open'}


class LaptopInput:
    def __init__(self,device=None,*,automatic_endpoint=True,max_seconds=30):
        if type(automatic_endpoint) is not bool or not 1<=max_seconds<=30:raise ValueError('Invalid capture bounds')
        self.device=device;self._stopped=set();self._lock=threading.Lock();self.metrics={};self.ready=threading.Event()
        self.automatic_endpoint=automatic_endpoint;self.max_seconds=max_seconds
    def stop(self,stream_id):
        with self._lock:self._stopped.add(stream_id)
    def capture(self,stream_id):
        import numpy as np
        import sounddevice as sd
        device,extra=_route(self.device,'input')
        sd.check_input_settings(device=device,channels=1,dtype='int16',samplerate=16000,extra_settings=extra)
        self.ready.clear();last_voice=None;sequence=0;sum_squares=0.;sample_count=0;peak=0.;clipped=0
        self.metrics={};end_reason='duration_limit'
        # PTT release ends capture; energy endpoint only cuts trailing silence.
        # Authoritative no-speech rejection is Silero VAD in faster-whisper.
        with sd.RawInputStream(device=device,samplerate=16000,channels=1,dtype='int16',blocksize=320,extra_settings=extra) as stream:
            started=time.perf_counter();self.metrics={'microphone_start':started,'input_endpoint':endpoint(stream.device,'input')};self.ready.set()
            while time.perf_counter()-started<self.max_seconds:
                with self._lock:
                    if stream_id in self._stopped:end_reason='released';break
                data,overflow=stream.read(320)
                if overflow:raise RuntimeError('Microphone overflow')
                pcm=bytes(data);now=time.perf_counter()
                samples=np.frombuffer(pcm,dtype='<i2').astype(np.float32)
                squares=float(np.sum(samples**2));energy=float(np.sqrt(squares/len(samples)))
                sum_squares+=squares;sample_count+=len(samples);peak=max(peak,float(np.max(np.abs(samples))));clipped+=int(np.count_nonzero(np.abs(samples)>=32760))
                if energy>220:last_voice=now
                yield AudioChunk(stream_id,sequence,pcm,AudioFormat());sequence+=1
                if self.automatic_endpoint:
                    if last_voice is not None and now-started>=3 and now-last_voice>=.7:end_reason='silence';break
                    if last_voice is None and now-started>=5:end_reason='no_speech';break
        ended=time.perf_counter()
        self.metrics.update(speech_end=last_voice or ended,vad_end=ended,vad_end_delay=ended-(last_voice or ended),
                            end_reason=end_reason,
                            rms=float(np.sqrt(sum_squares/max(1,sample_count)))/32768,
                            peak=peak/32768,clipped_fraction=clipped/max(1,sample_count))
        yield AudioChunk(stream_id,sequence,b'',AudioFormat(),True)


class LaptopOutput:
    def __init__(self,device=None):
        self.device=device;self._cancelled=set();self._lock=threading.RLock();self._stream=None;self._id=None
        self.first_audio={};self.finished={};self.endpoints={};self.stop_metrics={}
        self._format=None;self._prepared_endpoint=None;self.open_seconds={};self._open_seconds=0.

    def prepare(self,format):
        """Open the shared output endpoint silently; never capture or synthesize."""
        import sounddevice as sd
        with self._lock:
            if self._stream is not None and self._id is not None:return False
            if self._stream is not None and self._format==format:return True
            if self._stream is not None:self._stream.close();self._stream=None
            started=time.perf_counter();device,extra=_route(self.device,'output')
            sd.check_output_settings(device=device,channels=format.channels,dtype='int16',samplerate=format.sample_rate,extra_settings=extra)
            self._stream=sd.RawOutputStream(device=device,samplerate=format.sample_rate,channels=format.channels,dtype='int16',latency='low',extra_settings=extra)
            self._stream.start();self._id=None;self._format=format
            self._prepared_endpoint=endpoint(self._stream.device,'output');self._open_seconds=time.perf_counter()-started
            return True

    def close(self):
        with self._lock:
            if self._stream is not None:self._stream.abort();self._stream.close();self._stream=None
    def stop(self,stream_id):
        requested=time.perf_counter()
        with self._lock:
            self._cancelled.add(stream_id)
            if self._id==stream_id and self._stream is not None:
                self._stream.abort();self._stream.close();self._stream=None
                self.stop_metrics[stream_id]={'request':requested,'host_stopped':time.perf_counter()}
    def play(self,chunk):
        import sounddevice as sd
        with self._lock:
            if chunk.stream_id in self._cancelled:return
            if chunk.final:
                if self._id==chunk.stream_id and self._stream:
                    self._stream.stop();self._stream.close();self._stream=None
                    self.finished[chunk.stream_id]=time.perf_counter()
                return
            if self._stream is None:
                self._id=None;self.prepare(chunk.format)
            if self._id is None:
                if self._format!=chunk.format:self.prepare(chunk.format)
                self._id=chunk.stream_id;self.endpoints[chunk.stream_id]=dict(self._prepared_endpoint)
                self.open_seconds[chunk.stream_id]=self._open_seconds
            if self._id!=chunk.stream_id:raise RuntimeError('Overlapping audio streams rejected')
            if chunk.stream_id not in self.first_audio:
                # Host estimate, not an acoustic-loopback measurement.
                self.first_audio[chunk.stream_id]=time.perf_counter()+float(self._stream.latency)
            self._stream.write(chunk.pcm)
