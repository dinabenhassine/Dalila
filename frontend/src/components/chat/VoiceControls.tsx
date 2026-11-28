/**
 * Contrôles vocaux Dalila (BF7, BF8, BF9, BF13, BNF8) :
 * - Modale de consentement explicite au premier clic micro (BNF8)
 * - VAD (Voice Activity Detection) : arrêt automatique ~1,4s après fin de parole
 * - Sous-titres intérimaires temps réel (Web Speech API si dispo) + transcription Groq Whisper
 * - Démarrage immédiat dès l'activation du mode Voix continue (BF13)
 * - Bouton Mute / Stop lecture vocale instantané (BF9)
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  Check,
  Mic,
  MicOff,
  Radio,
  ShieldCheck,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';
import { getFriendlyErrorMessage, transcribeAudio } from '../../api/client';
import type { LangCode } from '../../types/afi';

const CONSENT_STORAGE_KEY = 'afi_mic_consent_v1';

interface SpeechRecognitionAlternativeLike {
  transcript: string;
}

interface SpeechRecognitionResultLike {
  isFinal: boolean;
  0: SpeechRecognitionAlternativeLike;
}

interface SpeechRecognitionEventLike {
  results: ArrayLike<SpeechRecognitionResultLike>;
}

interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((ev: SpeechRecognitionEventLike) => void) | null;
  onerror: (() => void) | null;
  start: () => void;
  stop: () => void;
}

interface VoiceControlsProps {
  lang: LangCode;
  isMuted: boolean;
  onToggleMute: () => void;
  continuousMode: boolean;
  onToggleContinuous: () => void;
  isSpeaking: boolean;
  onStopSpeaking: () => void;
  onListeningChange: (listening: boolean) => void;
  onMicLevelChange: (level: number) => void;
  onInterimCaption?: (caption: string | null) => void;
  onTranscriptReady: (text: string, autoSend: boolean) => void;
  listenTrigger?: number;
}

export default function VoiceControls({
  lang,
  isMuted,
  onToggleMute,
  continuousMode,
  onToggleContinuous,
  isSpeaking,
  onStopSpeaking,
  onListeningChange,
  onMicLevelChange,
  onInterimCaption,
  onTranscriptReady,
  listenTrigger = 0,
}: VoiceControlsProps) {
  const [hasConsent, setHasConsent] = useState<boolean>(() => {
    try {
      return localStorage.getItem(CONSENT_STORAGE_KEY) === 'true';
    } catch {
      return false;
    }
  });
  const [showConsentModal, setShowConsentModal] = useState(false);
  const [pendingAction, setPendingAction] = useState<'single' | 'continuous'>('single');
  const [isRecording, setIsRecording] = useState(false);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [interimText, setInterimText] = useState<string>('');
  const [previewText, setPreviewText] = useState<string | null>(null);
  const [previewMeta, setPreviewMeta] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const rafRef = useRef<number | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const speechRecRef = useRef<SpeechRecognitionLike | null>(null);
  const interimRef = useRef<string>('');
  const continuousRef = useRef<boolean>(continuousMode);
  const isRecordingRef = useRef<boolean>(false);

  // Refs stables pour éviter de déclencher le cleanup useEffect lors des re-renders parent
  const onListeningChangeRef = useRef(onListeningChange);
  const onMicLevelChangeRef = useRef(onMicLevelChange);
  const onInterimCaptionRef = useRef(onInterimCaption);
  const onTranscriptReadyRef = useRef(onTranscriptReady);
  const onStopSpeakingRef = useRef(onStopSpeaking);

  useEffect(() => {
    onListeningChangeRef.current = onListeningChange;
    onMicLevelChangeRef.current = onMicLevelChange;
    onInterimCaptionRef.current = onInterimCaption;
    onTranscriptReadyRef.current = onTranscriptReady;
    onStopSpeakingRef.current = onStopSpeaking;
  });

  useEffect(() => {
    continuousRef.current = continuousMode;
  }, [continuousMode]);

  const isAr = lang === 'ar';

  const stopMeterAndSpeech = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (speechRecRef.current) {
      try {
        speechRecRef.current.stop();
      } catch {
        // ignore
      }
      speechRecRef.current = null;
    }
    onMicLevelChangeRef.current(0);
    onInterimCaptionRef.current?.(null);
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
  }, []);

  const stopRecording = useCallback(() => {
    isRecordingRef.current = false;
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.stop();
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    stopMeterAndSpeech();
    setIsRecording(false);
    onListeningChangeRef.current(false);
  }, [stopMeterAndSpeech]);

  // Nettoyage uniquement au démontage réel du composant
  useEffect(() => {
    return () => {
      if (isRecordingRef.current) {
        stopRecording();
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const startRecording = useCallback(
    async (forceAutoSend?: boolean) => {
      setErrorMsg(null);
      setPreviewText(null);
      setPreviewMeta(null);
      setInterimText('');
      interimRef.current = '';

      if (isSpeaking) {
        onStopSpeakingRef.current();
      }

      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            channelCount: 1,
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        });
        streamRef.current = stream;

        // Reconnaissance du navigateur en parallèle (Chrome, Edge) : le texte s'écrit pendant que le visiteur parle,
        // et il sert de réponse si le serveur n'a pas de reconnaissance (STT_PROVIDER=navigateur) ou est hors service.
        const SR = (window as unknown as { SpeechRecognition?: new () => SpeechRecognitionLike;
          webkitSpeechRecognition?: new () => SpeechRecognitionLike }).SpeechRecognition ||
          (window as unknown as { webkitSpeechRecognition?: new () => SpeechRecognitionLike }).webkitSpeechRecognition;
        if (SR) {
          try {
            const codes: Record<string, string> = { tn: 'ar-TN', dz: 'ar-DZ', ly: 'ar-LY', ar: 'ar-SA', fr: 'fr-FR',
              en: 'en-US', de: 'de-DE', tr: 'tr-TR' };
            const rec = new SR();
            rec.lang = codes[lang] || 'fr-FR';
            rec.continuous = true;
            rec.interimResults = true;
            rec.onresult = (ev) => {
              let texte = '';
              for (let i = 0; i < ev.results.length; i += 1) texte += ev.results[i][0].transcript;
              interimRef.current = texte;
              setInterimText(texte);
              onInterimCaptionRef.current?.(texte);
            };
            rec.onerror = () => {};
            rec.start();
            speechRecRef.current = rec;
          } catch {
            speechRecRef.current = null;
          }
        }
        // Analyseur temps réel + VAD (auto-stop ~1.4s après la fin de la parole)
        const ctx = new AudioContext();
        if (ctx.state === 'suspended') {
          await ctx.resume().catch(() => {});
        }
        audioCtxRef.current = ctx;
        const source = ctx.createMediaStreamSource(stream);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 128;
        source.connect(analyser);
        const data = new Uint8Array(analyser.frequencyBinCount);

        let heardSpeech = false;
        let lastVoiceAt = performance.now();
        const startedAt = performance.now();

        const preferredMime = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
          ? 'audio/webm;codecs=opus'
          : '';
        const recorder = new MediaRecorder(
          stream,
          preferredMime ? { mimeType: preferredMime } : undefined
        );
        chunksRef.current = [];

        const tick = () => {
          if (!isRecordingRef.current || !mediaRecorderRef.current || mediaRecorderRef.current.state === 'inactive') {
            return;
          }
          analyser.getByteFrequencyData(data);
          const avg = data.reduce((acc, v) => acc + v, 0) / data.length;
          const level = Math.min(1, avg / 75);
          onMicLevelChangeRef.current(level);

          const now = performance.now();
          if (avg > 10) {
            heardSpeech = true;
            lastVoiceAt = now;
          } else if (heardSpeech && now - startedAt > 1200 && now - lastVoiceAt > (lang === 'tn' || lang === 'dz' || lang === 'ly' || lang === 'ar' ? 2200 : 1600)) {
            stopRecording();
            return;
          } else if (!heardSpeech && now - startedAt > 9000) {
            stopRecording();
            return;
          }

          rafRef.current = requestAnimationFrame(tick);
        };

        recorder.ondataavailable = (ev) => {
          if (ev.data.size > 0) chunksRef.current.push(ev.data);
        };

        recorder.onstop = async () => {
          stopMeterAndSpeech();
          const blob = new Blob(chunksRef.current, {
            type: recorder.mimeType || 'audio/webm',
          });
          const fallbackInterim = interimRef.current.trim();
          setInterimText('');
          // Laisse au navigateur un instant pour livrer la fin de la phrase
          if (!fallbackInterim) await new Promise((r) => setTimeout(r, 400));
          const texteNavigateur = interimRef.current.trim();

          if (blob.size < 250 && !texteNavigateur) {
            setErrorMsg(
              isAr ? 'لم يتم التقاط صوت. حاول مجدداً.' : 'Aucun son capté. Réessayez.'
            );
            return;
          }

          setIsTranscribing(true);
          try {
            const sttHint: LangCode | undefined =
              lang === 'tn' || lang === 'dz' || lang === 'ly' || lang === 'de' || lang === 'tr' || lang === 'en'
                ? lang
                : undefined;
            const res = await transcribeAudio(blob, sttHint);
            const serverText = (res.text || '').trim();
            const clean = serverText || texteNavigateur;
            const metaLabel = serverText
              ? `${res.provider} · ${res.detected_lang}`
              : isAr
                ? 'المتصفح (احتياطي)'
                : 'Navigateur (secours)';
            if (!clean) {
              setErrorMsg(isAr ? 'لم يتم التقاط نص واضح.' : 'Aucun texte détecté.');
            } else if (forceAutoSend || continuousRef.current) {
              onTranscriptReadyRef.current(clean, true);
            } else {
              setPreviewMeta(metaLabel);
              setPreviewText(clean);
            }
          } catch (err) {
            if (texteNavigateur) {
              if (forceAutoSend || continuousRef.current) {
                onTranscriptReadyRef.current(texteNavigateur, true);
              } else {
                setPreviewMeta(isAr ? 'المتصفح' : 'Reconnaissance du navigateur');
                setPreviewText(texteNavigateur);
              }
            } else {
              setErrorMsg(getFriendlyErrorMessage(err));
            }
          } finally {
            setIsTranscribing(false);
          }
        };

        mediaRecorderRef.current = recorder;
        isRecordingRef.current = true;
        recorder.start(250);
        setIsRecording(true);
        onListeningChangeRef.current(true);
        rafRef.current = requestAnimationFrame(tick);
      } catch {
        isRecordingRef.current = false;
        setErrorMsg(
          isAr
            ? 'تعذر الوصول إلى الميكروفون.'
            : 'Accès microphone refusé ou indisponible.'
        );
        setIsRecording(false);
        onListeningChangeRef.current(false);
      }
    },
    [isAr, isSpeaking, lang, stopMeterAndSpeech, stopRecording]
  );

  // Déclenchement automatique en mode vocal continu après la fin du TTS
  useEffect(() => {
    if (listenTrigger > 0 && continuousMode && hasConsent && !isRecording && !isTranscribing) {
      startRecording(true);
    }
  }, [listenTrigger, continuousMode, hasConsent, isRecording, isTranscribing, startRecording]);

  const handleMicClick = () => {
    if (isRecording) {
      stopRecording();
      return;
    }
    if (!hasConsent) {
      setPendingAction('single');
      setShowConsentModal(true);
      return;
    }
    startRecording(false);
  };

  const handleContinuousClick = () => {
    if (continuousMode) {
      if (isRecording) stopRecording();
      onToggleContinuous();
      return;
    }
    if (!hasConsent) {
      setPendingAction('continuous');
      setShowConsentModal(true);
      return;
    }
    onToggleContinuous();
    startRecording(true);
  };

  const acceptConsent = () => {
    try {
      localStorage.setItem(CONSENT_STORAGE_KEY, 'true');
    } catch {
      // Ignore storage errors
    }
    setHasConsent(true);
    setShowConsentModal(false);
    if (pendingAction === 'continuous') {
      if (!continuousMode) onToggleContinuous();
      startRecording(true);
    } else {
      startRecording(false);
    }
  };

  return (
    <>
      <div className="space-y-2">
        {/* Retour live pendant l'écoute */}
        {isRecording && (
          <div className="flex items-center justify-between gap-2 rounded-xl border border-[#E94E1B]/40 bg-[#E94E1B]/10 px-3 py-1.5 text-xs text-[#E94E1B]">
            <span className="flex items-center gap-2 min-w-0">
              <span className="w-2 h-2 rounded-full bg-[#E94E1B] animate-ping shrink-0" />
              <span className="font-semibold truncate">
                {interimText ||
                  (isAr
                    ? 'تحدث الآن... (توقف تلقائي عند الصمت)'
                    : 'Parlez maintenant... (arrêt auto au silence)')}
              </span>
            </span>
            <button
              type="button"
              onClick={stopRecording}
              className="shrink-0 rounded-lg bg-[#E94E1B] text-white px-2 py-0.5 text-[11px] font-bold"
            >
              {isAr ? 'إرسال' : 'Terminer'}
            </button>
          </div>
        )}

        {/* Aperçu STT avant envoi (BF7) */}
        {previewText !== null && (
          <div className="rounded-xl border border-[#04B4E3] bg-[#F4F7FA] p-2 space-y-1.5">
            <div className="flex items-center justify-between text-[11px] font-semibold text-[#17598B]">
              <span>
                {isAr ? 'معاينة النص الصوتي :' : 'Aperçu vocal (modifiable) :'}
                {previewMeta ? (
                  <span className="ml-1.5 font-normal text-slate-500">({previewMeta})</span>
                ) : null}
              </span>
              <button
                type="button"
                onClick={() => setPreviewText(null)}
                className="text-slate-400 hover:text-slate-700"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
            <textarea
              rows={2}
              value={previewText}
              onChange={(e) => setPreviewText(e.target.value)}
              className="w-full rounded-lg border border-[#D4DFE4] bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:outline-none focus:border-[#04B4E3]"
            />
            <div className="flex justify-end gap-1.5">
              <button
                type="button"
                onClick={() => setPreviewText(null)}
                className="px-2.5 py-1 rounded-lg text-[11px] font-medium text-slate-600 hover:bg-[#E6E8F0]"
              >
                {isAr ? 'إلغاء' : 'Annuler'}
              </button>
              <button
                type="button"
                onClick={() => {
                  const text = previewText.trim();
                  setPreviewText(null);
                  if (text) onTranscriptReady(text, true);
                }}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#17598B] text-white text-[11px] font-semibold hover:bg-[#0A6FA9]"
              >
                <Check className="w-3 h-3" />
                <span>{isAr ? 'إرسال' : 'Envoyer'}</span>
              </button>
            </div>
          </div>
        )}

        {errorMsg && (
          <p className="text-[11px] text-[#E94E1B] font-semibold px-1">{errorMsg}</p>
        )}

        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={handleMicClick}
              disabled={isTranscribing}
              title={isRecording ? 'Arrêter la dictée' : 'Parler à Dalila'}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition-all ${
                isRecording
                  ? 'bg-[#E94E1B] text-white shadow-md'
                  : 'bg-[#F4F7FA] border border-[#D4DFE4] text-[#17598B] hover:border-[#04B4E3]'
              }`}
            >
              {isRecording ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5" />}
              <span>
                {isTranscribing
                  ? isAr
                    ? 'جاري التفريغ...'
                    : 'Transcription...'
                  : isRecording
                    ? isAr
                      ? 'إيقاف'
                      : 'Stop'
                    : isAr
                      ? 'تحدث'
                      : 'Parler'}
              </span>
            </button>

            <button
              type="button"
              onClick={handleContinuousClick}
              title={
                isAr
                  ? 'محادثة صوتية متواصلة'
                  : 'Mode conversation vocale continue (mains-libres)'
              }
              className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition-colors ${
                continuousMode
                  ? 'bg-[#04B4E3] text-white shadow-sm'
                  : 'bg-[#F4F7FA] border border-[#D4DFE4] text-slate-700 hover:border-[#04B4E3]'
              }`}
            >
              <Radio className="w-3.5 h-3.5" />
              <span>{isAr ? 'محادثة متواصلة' : 'Voix continue'}</span>
            </button>
          </div>

          <div className="flex items-center gap-1.5">
            {isSpeaking && (
              <button
                type="button"
                onClick={onStopSpeaking}
                className="rounded-xl bg-[#E94E1B]/10 text-[#E94E1B] px-2.5 py-1.5 text-xs font-semibold hover:bg-[#E94E1B]/20"
              >
                {isAr ? 'إيقاف الصوت' : 'Stop voix'}
              </button>
            )}
            <button
              type="button"
              onClick={onToggleMute}
              title={isMuted ? 'Activer la voix de Dalila' : 'Couper le son'}
              className={`p-1.5 rounded-xl border transition-colors ${
                isMuted
                  ? 'border-[#E94E1B]/40 bg-[#E94E1B]/10 text-[#E94E1B]'
                  : 'border-[#D4DFE4] bg-[#F4F7FA] text-[#17598B] hover:border-[#04B4E3]'
              }`}
            >
              {isMuted ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
            </button>
          </div>
        </div>
      </div>

      {/* Modale de Consentement Micro (BNF8) */}
      {showConsentModal && createPortal(
        // Rendue dans <body> : le panneau du chat est animé (transform), ce qui décalait la fenêtre hors de l'écran.
        <div
          className="fixed inset-0 z-[1100] bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4"
          onClick={() => setShowConsentModal(false)}
        >
          <div
            className="w-full max-w-md max-h-[90dvh] overflow-y-auto rounded-2xl bg-white border border-[#D4DFE4] shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-2.5 px-5 py-4 bg-[#17598B] text-white">
              <ShieldCheck className="w-5 h-5 text-[#04B4E3] shrink-0" />
              <h3 className="text-sm sm:text-base font-bold">
                {isAr ? 'إذن استخدام الميكروفون' : 'Consentement Microphone (BNF8)'}
              </h3>
            </div>
            <div className="p-5 space-y-3 text-xs sm:text-sm text-slate-700">
              <p>
                {isAr
                  ? 'تستخدم دليلة الميكروفون لتحويل سؤالك إلى نص فقط. لا يتم تخزين أي تسجيل صوتي على القرص.'
                  : 'Dalila utilise votre microphone uniquement pour transcrire votre question en mémoire vive. Aucun enregistrement audio n’est conservé sur disque.'}
              </p>
              <div className="rounded-xl bg-[#F4F7FA] border border-[#D4DFE4] p-3 text-xs text-slate-600">
                {isAr
                  ? 'يمكنك كتم الصوت أو إيقاف الميكروفون في أي لحظة.'
                  : 'Vous pouvez couper le microphone ou la synthèse vocale à tout moment.'}
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowConsentModal(false)}
                  className="px-3.5 py-2 rounded-xl border border-[#D4DFE4] text-xs font-semibold text-slate-700 hover:bg-[#F4F7FA]"
                >
                  {isAr ? 'رفض' : 'Refuser'}
                </button>
                <button
                  type="button"
                  onClick={acceptConsent}
                  className="px-4 py-2 rounded-xl bg-[#008D36] hover:bg-[#00732C] text-white text-xs font-semibold"
                >
                  {isAr ? 'موافق وتفعيل الميكروفون' : 'Autoriser le micro'}
                </button>
              </div>
            </div>
          </div>
        </div>,
        document.body
      )}
    </>
  );
}
