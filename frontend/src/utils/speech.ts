/**
 * A.U.R.A. Conversational Speech Playback Engine
 * 
 * Provides lightweight audio playback & speech synthesis listener for conversational dialogue.
 * 
 * Architecture:
 * 1. Primary: Calls local backend Neural TTS endpoint (POST /api/tts) for authentic 
 *    Piper neural voice streaming via HTML5 Audio.
 * 2. Fallback: If backend TTS daemon is offline, falls back to browser SpeechSynthesis
 *    with South Asian / Roman Urdu phonetic tuning to prevent silent user experience.
 * 3. Safe in non-browser / headless test environments.
 */

// Roman Urdu -> South Asian phonetic respelling table
const PHONETIC_REPLACEMENTS: [RegExp, string][] = [
  // 1. Fundamental Pronouns & Oblique Forms
  [/\b[Mm]ain\b/g, 'men'],
  [/\b[Mm]ein\b/g, 'men'],
  [/\b[Hh]oon\b/g, 'hoonh'],
  [/\b[Aa]ap\b/g, 'ahp'],
  [/\b[Aa]p\b/g, 'ahp'],
  [/\b[Aa]apka\b/g, 'ahp-kah'],
  [/\b[Aa]apke\b/g, 'ahp-kay'],
  [/\b[Aa]apki\b/g, 'ahp-kee'],
  [/\b[Aa]pka\b/g, 'ahp-kah'],
  [/\b[Aa]pke\b/g, 'ahp-kay'],
  [/\b[Aa]pki\b/g, 'ahp-kee'],
  [/\b[Mm]era\b/g, 'may-rah'],
  [/\b[Mm]ere\b/g, 'may-ray'],
  [/\b[Mm]eri\b/g, 'may-ree'],
  [/\b[Tt]umhara\b/g, 'toom-hah-rah'],
  [/\b[Tt]umhare\b/g, 'toom-hah-ray'],
  [/\b[Tt]umhari\b/g, 'toom-hah-ree'],
  [/\b[Mm]ujhe\b/g, 'moo-jhay'],
  [/\b[Mm]ujhy\b/g, 'moo-jhay'],
  [/\b[Tt]ujhe\b/g, 'too-jhay'],
  [/\b[Hh]umein\b/g, 'hoo-men'],
  [/\b[Hh]umain\b/g, 'hoo-men'],
  [/\b[Uu]nhein\b/g, 'oon-hen'],
  [/\b[Uu]nhain\b/g, 'oon-hen'],
  [/\b[Ii]nhein\b/g, 'een-hen'],
  [/\b[Ii]nhain\b/g, 'een-hen'],
  [/\b[Uu]nka\b/g, 'oon-kah'],
  [/\b[Uu]nke\b/g, 'oon-kay'],
  [/\b[Uu]nki\b/g, 'oon-kee'],
  [/\b[Ii]nka\b/g, 'een-kah'],
  [/\b[Ii]nke\b/g, 'een-kay'],
  [/\b[Ii]nki\b/g, 'een-kee'],
  [/\b[Aa]pna\b/g, 'up-nah'],
  [/\b[Aa]pne\b/g, 'up-nay'],
  [/\b[Aa]pni\b/g, 'up-nee'],

  // 2. Conversational Affirmations & Politeness
  [/\b[Jj]i\b/g, 'Jee'],
  [/\b[Bb]ilkul\b/g, 'bill-kool'],
  [/\b[Hh]aan\b/g, 'haan'],
  [/\b[Zz]aroor\b/g, 'zuh-roor'],
  [/\b[Zz]arur\b/g, 'zuh-roor'],
  [/\b[Ss]hukriya\b/g, 'shook-ree-yah'],
  [/\b[Tt]heek\b/g, 'theek'],
  [/\b[Tt]hik\b/g, 'theek'],
  [/\b[Aa]cha\b/g, 'uh-chaa'],
  [/\b[Aa]chha\b/g, 'uh-chaa'],
  [/\b[Aa]chi\b/g, 'uh-chee'],
  [/\b[Aa]chhi\b/g, 'uh-chee'],
  [/\b[Aa]che\b/g, 'uh-chay'],
  [/\b[Aa]chhe\b/g, 'uh-chay'],
  [/\b[Ss]ahi\b/g, 'suh-hee'],

  // 3. Auxiliaries, Copulas & Core Verbs
  [/\b[Hh]ai\b/g, 'hay'],
  [/\b[Hh]ain\b/g, 'hehn'],
  [/\b[Tt]ha\b/g, 'thah'],
  [/\b[Tt]hi\b/g, 'thee'],
  [/\b[Tt]he\b/g, 'thay'],
  [/\b[Hh]oga\b/g, 'hoh-gah'],
  [/\b[Hh]ogi\b/g, 'hoh-gee'],
  [/\b[Hh]onge\b/g, 'hoh-ngay'],
  [/\b[Hh]ota\b/g, 'hoh-tah'],
  [/\b[Hh]oti\b/g, 'hoh-tee'],
  [/\b[Hh]ote\b/g, 'hoh-tay'],
  [/\b[Kk]ar\b/g, 'kur'],
  [/\b[Kk]arna\b/g, 'kur-nah'],
  [/\b[Kk]arta\b/g, 'kur-tah'],
  [/\b[Kk]arti\b/g, 'kur-tee'],
  [/\b[Kk]arte\b/g, 'kur-tay'],
  [/\b[Kk]arein\b/g, 'kur-en'],
  [/\b[Kk]arain\b/g, 'kur-en'],
  [/\b[Kk]aro\b/g, 'kur-oh'],
  [/\b[Kk]iya\b/g, 'kee-yah'],
  [/\b[Kk]ia\b/g, 'kee-yah'],
  [/\b[Ss]akta\b/g, 'suk-tah'],
  [/\b[Ss]akti\b/g, 'suk-tee'],
  [/\b[Ss]akte\b/g, 'suk-tay'],
  [/\b[Ss]amajh\b/g, 'sum-ujh'],
  [/\b[Ss]amjho\b/g, 'sum-jhoh'],
  [/\b[Ss]amjha\b/g, 'sum-jhah'],
  [/\b[Ss]amjhi\b/g, 'sum-jhee'],
  [/\b[Mm]adad\b/g, 'muh-dud'],
  [/\b[Bb]atao\b/g, 'buh-tah-oh'],
  [/\b[Bb]atayein\b/g, 'buh-tah-yen'],
  [/\b[Bb]atain\b/g, 'buh-tah-en'],
  [/\b[Bb]ol\b/g, 'bohl'],
  [/\b[Bb]olo\b/g, 'boh-loh'],
  [/\b[Bb]olna\b/g, 'bohl-nah'],
  [/\b[Ss]un\b/g, 'soon'],
  [/\b[Ss]uno\b/g, 'soo-noh'],
  [/\b[Ss]unao\b/g, 'soo-nah-oh'],
  [/\b[Rr]uk\b/g, 'rook'],
  [/\b[Rr]uko\b/g, 'roo-koh'],
  [/\b[Cc]hup\b/g, 'choop'],
  [/\b[Cc]hahiye\b/g, 'chaah-hee-ye'],
  [/\b[Cc]hahta\b/g, 'chaah-tah'],
  [/\b[Cc]hahti\b/g, 'chaah-tee'],
  [/\b[Cc]hahte\b/g, 'chaah-tay'],
  [/\b[Gg]aya\b/g, 'guy-ah'],
  [/\b[Gg]ayi\b/g, 'guy-ee'],
  [/\b[Gg]aye\b/g, 'guy-ay'],
  [/\b[Rr]aha\b/g, 'ruh-hah'],
  [/\b[Rr]ahi\b/g, 'ruh-hee'],
  [/\b[Rr]ahe\b/g, 'ruh-hay'],
  [/\b[Tt]aiyar\b/g, 'ty-yaar'],
  [/\b[Tt]ayyar\b/g, 'ty-yaar'],
  [/\b[Aa]apko\b/g, 'ahp-koh'],
  [/\b[Aa]pko\b/g, 'ahp-koh'],
  [/\b[Mm]ujhko\b/g, 'moojh-koh'],
  [/\b[Kk]yun\b/g, 'kyoon'],
  [/\b[Kk]yon\b/g, 'kyoon'],
  [/\b[Kk]arega\b/g, 'kur-ay-gah'],
  [/\b[Kk]aregi\b/g, 'kur-ay-gee'],
  [/\b[Kk]hatam\b/g, 'khuh-tum'],
  [/\b[Kk]holo\b/g, 'khoh-loh'],
  [/\b[Bb]and\b/g, 'bund'],
  [/\b[Bb]hejo\b/g, 'bhay-joh'],
  [/\b[Pp]arho\b/g, 'pur-hoh'],
  [/\b[Ll]ikho\b/g, 'likh-oh'],
  [/\b[Dd]hoondo\b/g, 'dhoon-doh'],
  [/\b[Ll]ekin\b/g, 'lay-kin'],
  [/\b[Ll]akin\b/g, 'lay-kin'],
];

export function phoneticallyPrepareForTts(text: string): string {
  let res = text;
  for (const [regex, replacement] of PHONETIC_REPLACEMENTS) {
    res = res.replace(regex, replacement);
  }
  return res;
}

/**
 * Sanitizes Roman Urdu phonetics specifically when falling back to US English voices.
 * Removes hyphens in compound syllables (which cause US speech engines to stutter or pause)
 * and normalizes spellings for natural American English synthesis.
 */
export function sanitizePhoneticsForUsVoice(text: string): string {
  let res = phoneticallyPrepareForTts(text);
  res = res.replace(/(\w+)-(\w+)/g, '$1$2');
  res = res.replace(/\bhoonh\b/gi, 'hoon');
  return res;
}

let currentAudio: HTMLAudioElement | null = null;
let currentPlaybackId = 0;
let isSpeakingState = false;
const speechListeners = new Set<(isSpeaking: boolean) => void>();

export function onAuraSpeechChange(listener: (isSpeaking: boolean) => void): () => void {
  speechListeners.add(listener);
  return () => {
    speechListeners.delete(listener);
  };
}

function notifySpeechState(speaking: boolean) {
  isSpeakingState = speaking;
  speechListeners.forEach((fn) => {
    try {
      fn(speaking);
    } catch {}
  });
}

export function isAuraSpeaking(): boolean {
  if (isSpeakingState) return true;
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    return window.speechSynthesis.speaking;
  }
  return false;
}

export function stopAuraSpeech(): void {
  currentPlaybackId++;
  if (currentAudio) {
    try {
      currentAudio.pause();
      currentAudio.currentTime = 0;
      currentAudio = null;
    } catch {}
  }
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    try {
      window.speechSynthesis.cancel();
    } catch {}
  }
  notifySpeechState(false);
}

export interface SpeechOptions {
  /**
   * Browser window.speechSynthesis is an emergency fallback ONLY.
   * NEVER fires automatically when backend /api/tts is active.
   * Only allowed if /api/tts explicitly returns 503 (Service Unavailable) and this option is true.
   */
  allowEmergencyBrowserFallback?: boolean;
  /**
   * Set to true if backend WASAPI audio output is already active on laptop speakers (voice.py:434).
   * When true, frontend speech is suppressed to eliminate double-audio echo.
   */
  isBackendSpeechEnabled?: boolean;
}

/**
 * Deterministic spoken narration: frame a verified result with natural extra
 * words (humans say a bit more than they write). Only framing is added; the
 * factual summary is copied verbatim. Long/empty text is returned unchanged.
 */
function humanizeSpokenText(text: string): string {
  const t = text.trim();
  if (!t || t.length > 220) return t;
  const urdu =
    /[\u0600-\u06ff]/.test(t) ||
    /(^|\s)(hai|ho|hain|karo|kaam|bata|theek|ji|karein|raha|gaya)(\s|$|\.|,)/i.test(t);
  return urdu
    ? `Theek hai, ye raha jawab. ${t} Aur koi kaam ho to bata dena.`
    : `Alright, here you go. ${t} Let me know if you need anything else.`;
}

function triggerBrowserSpeechSynthesis(cleanText: string): void {
  if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
    notifySpeechState(false);
    return;
  }

  try {
    const voices = window.speechSynthesis.getVoices();
    const southAsianVoice = voices.find(
      (v) =>
        v.lang === 'en-IN' ||
        v.lang.startsWith('hi') ||
        v.lang.startsWith('ur') ||
        v.name.includes('India') ||
        v.name.includes('Hemant') ||
        v.name.includes('Ravi') ||
        v.name.includes('Neerja') ||
        v.name.includes('Heera') ||
        v.name.includes('हिन्दी')
    );

    const generalVoice = voices.find(
      (v) =>
        (v.name.includes('Natural') && v.lang.startsWith('en')) ||
        v.name.includes('Google US English') ||
        v.name.includes('David') ||
        v.name.includes('Guy') ||
        v.lang === 'en-US' ||
        v.lang.startsWith('en')
    );

    const selectedVoice = southAsianVoice || generalVoice;
    const isUsEnglishOnly = !southAsianVoice && !!selectedVoice;

    const finalText = isUsEnglishOnly
      ? sanitizePhoneticsForUsVoice(cleanText)
      : phoneticallyPrepareForTts(cleanText);

    const utterance = new SpeechSynthesisUtterance(finalText);
    utterance.onstart = () => notifySpeechState(true);
    utterance.onend = () => notifySpeechState(false);
    utterance.onerror = () => notifySpeechState(false);

    if (selectedVoice) {
      utterance.voice = selectedVoice;
    }

    if (isUsEnglishOnly) {
      // US English voices stumble on rapid South Asian phonetics; slow rate down to soften harsh robotic inflection
      utterance.rate = 0.82;
      utterance.pitch = 0.94;
    } else {
      utterance.rate = 0.96;
      utterance.pitch = 0.98;
    }
    utterance.volume = 1.0;

    window.speechSynthesis.speak(utterance);
  } catch (_err) {
    notifySpeechState(false);
  }
}

export async function speakAuraResponse(
  text: string,
  voice: 'female' | 'male' = 'female',
  options: SpeechOptions = {}
): Promise<void> {
  if (typeof window === 'undefined') return;

  const playbackId = ++currentPlaybackId;

  // Double-Audio Elimination:
  // If backend VoiceService WASAPI hardware audio is active on Windows speakers,
  // frontend stays completely silent.
  if (options.isBackendSpeechEnabled) {
    notifySpeechState(false);
    return;
  }

  // Clean text of markdown syntax, code blocks, file paths, and URLs
  const cleanText = text
    .replace(/```[\s\S]*?```/g, 'Code block output.')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/[*_#~>]/g, '')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/https?:\/\/\S+/g, 'link')
    .replace(/[A-Za-z]:\\[\w\s\\.-]+/g, 'local path')
    .trim();

  if (!cleanText) {
    notifySpeechState(false);
    return;
  }

  // Humans speak a bit more than they write: frame the verified result with a
  // natural opener/closer (deterministic; never fabricates the outcome).
  const spokenText = humanizeSpokenText(cleanText);

  notifySpeechState(true);

  const callBackendTts = async (): Promise<Response | null> => {
    try {
      return await fetch('http://127.0.0.1:8765/api/tts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: spokenText, voice }),
      });
    } catch {
      return null;
    }
  };

  // 1. Authoritative Backend Neural TTS Endpoint (Kokoro / Piper)
  try {
    let res = await callBackendTts();
    if (playbackId !== currentPlaybackId) return;

    // Retry once on 503 (Service Unavailable) before falling back to browser synthesis
    if ((!res || res.status === 503) && options.allowEmergencyBrowserFallback) {
      await new Promise((resolve) => setTimeout(resolve, 400));
      if (playbackId !== currentPlaybackId) return;
      res = await callBackendTts();
      if (playbackId !== currentPlaybackId) return;
    }

    if (res && res.ok) {
      const blob = await res.blob();
      if (playbackId !== currentPlaybackId) return;

      if (currentAudio) {
        try {
          currentAudio.pause();
          currentAudio.currentTime = 0;
          currentAudio = null;
        } catch {}
      }

      const audioUrl = URL.createObjectURL(blob);
      const audio = new Audio(audioUrl);
      currentAudio = audio;
      audio.onended = () => {
        URL.revokeObjectURL(audioUrl);
        if (currentAudio === audio) currentAudio = null;
        notifySpeechState(false);
      };
      audio.onerror = () => {
        URL.revokeObjectURL(audioUrl);
        if (currentAudio === audio) currentAudio = null;
        notifySpeechState(false);
      };
      await audio.play();
      return;
    }

    // Explicit check: Only if backend specifically returns 503 (Service Unavailable)
    // AND emergency browser fallback is explicitly requested, do we allow browser fallback.
    if ((!res || res.status === 503) && options.allowEmergencyBrowserFallback) {
      triggerBrowserSpeechSynthesis(spokenText);
      return;
    }

    // Backend TTS is active (or returned another code) — NEVER fire browser speech automatically
    notifySpeechState(false);
    return;
  } catch (_err) {
    if (playbackId !== currentPlaybackId) return;
    // If backend daemon is entirely unreachable or request timed out:
    // Only invoke emergency browser fallback if explicitly opted-in
    if (options.allowEmergencyBrowserFallback) {
      triggerBrowserSpeechSynthesis(spokenText);
      return;
    }
    notifySpeechState(false);
  }
}
