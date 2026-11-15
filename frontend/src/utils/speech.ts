/**
 * A.U.R.A. In-Browser Speech Synthesis Engine (100% Offline / Local)
 * Uses native Web Speech API Synthesis with authentic South Asian / Roman Urdu phonetic tuning.
 */

// Comprehensive Roman Urdu -> South Asian phonetic respelling table
// Derived from Stage 3 Kokoro / G2P acoustic dictionary to prevent flat American reading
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

  // 4. Conversational Nouns & Connectors
  [/\b[Bb]aat\b/g, 'baht'],
  [/\b[Kk]aam\b/g, 'kahm'],
  [/\b[Ss]aath\b/g, 'saaht'],
  [/\b[Pp]aas\b/g, 'paahs'],
  [/\b[Yy]ahan\b/g, 'yuh-haan'],
  [/\b[Ww]ahan\b/g, 'wuh-haan'],
  [/\b[Kk]ahan\b/g, 'kuh-haan'],
  [/\b[Kk]idhar\b/g, 'kid-hur'],
  [/\b[Jj]idhar\b/g, 'jid-hur'],
  [/\b[Bb]hai\b/g, 'bhaa-ee'],
  [/\b[Yy]aar\b/g, 'yaahr'],
  [/\b[Ww]aqt\b/g, 'wukt'],
  [/\b[Aa]waz\b/g, 'uh-waaz'],
  [/\b[Aa]waaz\b/g, 'uh-waaz'],
  [/\b[Kk]ahani\b/g, 'kuh-hah-nee'],
  [/\b[Gg]inti\b/g, 'gin-tee'],
  [/\b[Ll]ekin\b/g, 'lay-kin'],
  [/\b[Mm]agar\b/g, 'muh-gur'],
  [/\b[Kk]yunke\b/g, 'kyoon-kay'],
  [/\b[Kk]yun\b/g, 'kyoon'],
  [/\b[Kk]ion\b/g, 'kyoon'],
  [/\b[Kk]ya\b/g, 'kyaa'],
  [/\b[Kk]aise\b/g, 'kay-say'],
  [/\b[Kk]ese\b/g, 'kay-say'],
  [/\b[Aa]ise\b/g, 'ay-say'],
  [/\b[Ww]aise\b/g, 'way-say'],
  [/\b[Kk]uch\b/g, 'kooch'],
  [/\b[Kk]oi\b/g, 'koh-ee'],
  [/\b[Bb]ohat\b/g, 'boh-hut'],
  [/\b[Bb]ahut\b/g, 'boh-hut'],
  [/\b[Bb]ht\b/g, 'boh-hut'],
  [/\b[Zz]yada\b/g, 'zyaah-dah'],
  [/\b[Zz]iada\b/g, 'zyaah-dah'],
  [/\b[Kk]am\b/g, 'kumm'],
  [/\b[Ss]irf\b/g, 'sirf'],
  [/\b[Bb]as\b/g, 'buss'],
  [/\b[Nn]ahi\b/g, 'nuh-hee'],
  [/\b[Nn]ahin\b/g, 'nuh-heen'],
  [/\b[Nn]he\b/g, 'nuh-hee'],
  [/\b[Bb]hi\b/g, 'bhee'],
  [/\b[Kk]i\b/g, 'kee'],
  [/\b[Kk]o\b/g, 'koh'],
  [/\b[Ss]e\b/g, 'say'],
  [/\b[Pp]ar\b/g, 'pur'],
  [/\b[Pp]e\b/g, 'pay'],
  [/\b[Kk]e\b/g, 'kay'],
  [/\b[Kk]a\b/g, 'kah'],

  // 5. Numerals
  [/\b[Ee]k\b/g, 'ayk'],
  [/\b[Aa]ik\b/g, 'ayk'],
  [/\b[Dd]o\b/g, 'doh'],
  [/\b[Tt]een\b/g, 'teen'],
  [/\b[Cc]haar\b/g, 'chaar'],
  [/\b[Pp]aanch\b/g, 'paanch'],
  [/\b[Cc]he\b/g, 'chay'],
  [/\b[Ss]aat\b/g, 'saat'],
  [/\b[Aa]ath\b/g, 'aath'],
  [/\b[Nn]au\b/g, 'naw'],
  [/\b[Dd]as\b/g, 'duss'],
  [/\b[Gg]yarah\b/g, 'gyaa-rah'],
  [/\b[Bb]arah\b/g, 'baa-rah'],
  [/\b[Tt]erah\b/g, 'tay-rah'],
  [/\b[Cc]haudah\b/g, 'chaw-dah'],
  [/\b[Pp]andrah\b/g, 'pun-drah'],
  [/\b[Ss]olah\b/g, 'soh-lah'],
  [/\b[Ss]atrah\b/g, 'sut-rah'],
  [/\b[Aa]tharah\b/g, 'uth-aa-rah'],
  [/\b[Uu]nnees\b/g, 'oon-nees'],
  [/\b[Bb]ees\b/g, 'bees'],
];

export function phoneticallyPrepareForTts(text: string): string {
  let res = text;
  for (const [regex, replacement] of PHONETIC_REPLACEMENTS) {
    res = res.replace(regex, replacement);
  }
  return res;
}

let currentAudio: HTMLAudioElement | null = null;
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

export async function speakAuraResponse(text: string, voice: 'female' | 'male' = 'female'): Promise<void> {
  stopAuraSpeech();

  // Clean text of markdown syntax, file paths, and URLs
  const cleanText = text
    .replace(/[*_#`>]/g, '')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/https?:\/\/\S+/g, 'link')
    .replace(/[A-Za-z]:\\[\w\s\\.-]+/g, 'local path')
    .trim();

  if (!cleanText) {
    notifySpeechState(false);
    return;
  }

  notifySpeechState(true);

  // 1. Prioritize Local Neural Piper TTS for authentic Pakistani / Roman Urdu pronunciation
  try {
    const res = await fetch('http://127.0.0.1:8765/api/tts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: cleanText, voice }),
    });

    if (res.ok) {
      const blob = await res.blob();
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
  } catch (piperErr) {
    console.warn('[Piper Local TTS Fallback to Web Speech API]', piperErr);
  }

  // 2. Fallback to Browser Speech Synthesis with South Asian phonetic tuning
  if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
    notifySpeechState(false);
    return;
  }

  try {
    const phoneticallyTunedText = phoneticallyPrepareForTts(cleanText);
    const utterance = new SpeechSynthesisUtterance(phoneticallyTunedText);
    utterance.onstart = () => notifySpeechState(true);
    utterance.onend = () => notifySpeechState(false);
    utterance.onerror = () => notifySpeechState(false);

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
    if (selectedVoice) {
      utterance.voice = selectedVoice;
    }

    utterance.rate = 1.0;
    utterance.pitch = 0.98;
    utterance.volume = 1.0;

    window.speechSynthesis.speak(utterance);
  } catch (err) {
    console.warn('[AURA Speech Synthesis Error]', err);
    notifySpeechState(false);
  }
}

