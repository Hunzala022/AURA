"""Bounded ephemeral acknowledgement PCM, never task-success claims."""
from threading import Lock
from uuid import uuid4
from core.application_contracts import LanguageMode
from core.voice_language import ResponseText


def acknowledgement(language):
    language=LanguageMode(language)
    if language==LanguageMode.ROMAN_URDU:
        return ResponseText('Haan ji, dekh raha hoon.', 'हाँ जी, देख रहा हूँ।', language)
    return ResponseText('Got it, checking now.', 'Got it, checking now.', LanguageMode.ENGLISH)


class AcknowledgementCache:
    def __init__(self):self.lock=Lock();self.data={};self.generation=0
    def clear(self):
        with self.lock:self.data.clear();self.generation+=1
    def get(self,language,persona):
        with self.lock:return self.data.get((language,persona))
    def warm(self,tts,language,persona):
        with self.lock:
            generation=self.generation
            if (language,persona) in self.data:return
        response=acknowledgement(language);chunks=[];size=0
        for chunk in tts.synthesize(response.speech,response.language,persona,str(uuid4())):
            if chunk.final:continue
            size+=len(chunk.pcm)
            if size>1024*1024:raise ValueError('Acknowledgement exceeds memory bound')
            chunks.append((chunk.pcm,chunk.format))
        if not chunks:raise ValueError('No acknowledgement audio')
        with self.lock:
            if generation==self.generation:
                if len(self.data)>=2:self.data.clear()
                self.data[(language,persona)]=tuple(chunks)
