"""Local speech providers for the synthetic demo. All inference runs on the worker."""
import asyncio
import os
from pathlib import Path

import numpy as np
from livekit import rtc
from livekit.agents import stt, tts, utils
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS
from piper_tts import PiperVoice


def model_directory():
    return Path(os.getenv('VOCURA_SPEECH_MODELS', '.runtime/speech-models')).resolve()


class LocalRecognizer(stt.STT):
    def __init__(self):
        super().__init__(capabilities=stt.STTCapabilities(streaming=False, interim_results=False))
        from faster_whisper import WhisperModel
        self.decoder = WhisperModel(str(model_directory() / 'whisper-small'), device='cpu', compute_type='int8',
                                    cpu_threads=4, local_files_only=True)
        self.decoding = False

    def decode(self, frame):
        if frame.sample_rate != 16000:
            resampler = rtc.AudioResampler(frame.sample_rate, 16000, num_channels=frame.num_channels)
            frame = rtc.combine_audio_frames(resampler.push(frame) + resampler.flush())
        samples = np.frombuffer(frame.data, dtype=np.int16).reshape(-1, frame.num_channels)
        audio = samples.mean(axis=1, dtype=np.float32) / 32768.0
        segments, info = self.decoder.transcribe(audio, beam_size=3, word_timestamps=True,
                                                 condition_on_previous_text=False, task='transcribe')
        parts = [segment for segment in segments if segment.no_speech_prob < 0.6]
        words = [word.probability for part in parts for word in (part.words or [])]
        return stt.SpeechData(language=info.language, text=' '.join(part.text.strip() for part in parts).strip(),
                              confidence=min(words) if words else 0.0)

    async def _recognize_impl(self, buffer, *, language=None, conn_options=DEFAULT_API_CONNECT_OPTIONS):
        self.decoding = True
        try:
            data = await asyncio.to_thread(self.decode, rtc.combine_audio_frames(buffer))
        finally:
            self.decoding = False
        return stt.SpeechEvent(type=stt.SpeechEventType.FINAL_TRANSCRIPT, alternatives=[data])


class LocalSpeech(tts.TTS):
    def __init__(self, language):
        super().__init__(capabilities=tts.TTSCapabilities(streaming=False), sample_rate=22050, num_channels=1)
        self.voices = {lang: PiperVoice.load(model_directory() / (name + '.onnx'))
                       for lang, name in [('en', 'en_US-lessac-medium'), ('hi', 'hi_IN-pratham-medium')]}
        self.update_options(target_language_code=language)

    def update_options(self, *, target_language_code):
        self.language = 'hi' if target_language_code.startswith('hi') else 'en'

    def synthesize(self, text, *, conn_options=DEFAULT_API_CONNECT_OPTIONS):
        return LocalUtterance(self.voices[self.language], tts=self, input_text=text, conn_options=conn_options)


class LocalUtterance(tts.ChunkedStream):
    def __init__(self, voice, **kwargs):
        super().__init__(**kwargs)
        self.voice = voice

    async def _run(self, output_emitter):
        pcm = await asyncio.to_thread(lambda: b''.join(chunk.audio_int16_bytes for chunk in self.voice.synthesize(self.input_text)))
        output_emitter.initialize(request_id=utils.shortuuid(), sample_rate=self.voice.config.sample_rate,
                                  num_channels=1, mime_type='audio/pcm')
        output_emitter.push(pcm)
