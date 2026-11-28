/**
 * Espace de discussion Dalila (Lead-owned UI) :
 * - Avatar Dalila (Mode A/B, 4 états, Scène Vocale étendue en mode continu)
 * - Parsing des balises [[ZONE:...]], [[LOT:...]], [[CHOIX:...]], [[PDF:...]]
 * - Badge langue détectée + notice de repli TTS (X-TTS-Fallback)
 * - Feedback pouce haut/bas + commentaire optionnel (/carte/chatbot/{id}/avis)
 * - Lecture TTS avec Web Audio AnalyserNode pour halo / lip-sync temps réel
 */

import { Fragment, useCallback, useEffect, useRef, useState } from 'react';
import {
  ChevronDown,
  ChevronUp,
  FileDown,
  MapPin,
  Send,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  Volume2,
} from 'lucide-react';
import {
  API_BASE_URL,
  getFriendlyErrorMessage,
  getTtsStreamUrl,
  sendChatMessage,
  submitChatFeedback,
  synthesizeSpeech,
} from '../../api/client';
import type {
  ActionPayload,
  ChatHistoryItem,
  ChatResponse,
  LangCode,
  ScriptType,
} from '../../types/afi';
import DalilaAvatar, { type DalilaState } from './DalilaAvatar';
import VoiceControls from './VoiceControls';

interface ChatMessageItem {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  logId?: number;
  detectedLang?: LangCode;
  script?: ScriptType;
  ttsText?: string;
  reasoningTrace?: string[];
  feedback?: 1 | -1 | null;
}

interface ChatWorkspaceProps {
  sessionId: string;
  lang: LangCode;
  langForcee?: boolean;
  scriptChoisi?: ScriptType;
  activeGouvId?: number | null;
  activeZoneId: number | null;
  activeLotId: number | null;
  layout?: 'sidebar' | 'full';
  onAction: (action: ActionPayload) => void;
  onSelectZone: (codeZone: number) => void;
  onSelectLot: (lotId: number) => void;
  onMinimize?: () => void;
  onExpandChat?: () => void;
  onToggleMap?: () => void;
}

const TAG_REGEX = /\[\[(ZONE|LOT|CHOIX|PDF):((?:[^\[\]]|\[\[[^\]]*\]\])+)\]\]/g;

function cleanChoicePayload(raw: string): string {
  return raw
    .replace(/\[\[(?:ZONE|LOT|PDF):[^:\]]+:([^\]]+)\]\]/g, '$1')
    .replace(/\[\[|\]\]/g, '')
    .trim();
}

const STARTER_PROMPTS = [
  'n7eb terrain 3000 m2 f Sfax wela Gabes 9rib mel port',
  'La banque me demande un papier pour mon prêt',
  'Quels sont les avantages ZDR à Gabès ?',
];

export default function ChatWorkspace({
  sessionId,
  lang,
  langForcee = false,
  scriptChoisi = 'latin',
  activeGouvId = null,
  activeZoneId,
  activeLotId,
  layout = 'sidebar',
  onAction,
  onSelectZone,
  onSelectLot,
  onMinimize,
  onExpandChat,
  onToggleMap,
}: ChatWorkspaceProps) {
  const [messages, setMessages] = useState<ChatMessageItem[]>([
    {
      id: 'welcome',
      role: 'assistant',
      content:
        'Marhba ! Je suis Dalila, votre assistante AFI. Posez votre question en tunisien (arabizi ou arabe), français, anglais, allemand ou turc.',
      detectedLang: lang,
    },
  ]);
  // Langue de la dictée : celle choisie dans le menu, sinon celle de la conversation (dernière réponse de Dalila).
  // Sans ça, une conversation en tunisien était dictée avec la reconnaissance française.
  const voiceLang: LangCode = langForcee
    ? lang
    : ([...messages].reverse().find((m) => m.id !== 'welcome' && m.detectedLang)?.detectedLang ?? lang);
  const [input, setInput] = useState('');
  const [isSending, setIsSending] = useState(false);
  const [avatarState, setAvatarState] = useState<DalilaState>('idle');
  const [reasoningStep, setReasoningStep] = useState<string | undefined>(undefined);
  const [isMuted, setIsMuted] = useState(false);
  const [continuousMode, setContinuousMode] = useState(false);
  const [audioLevel, setAudioLevel] = useState(0);
  const [audioRoundness, setAudioRoundness] = useState(0);
  const happyTimerRef = useRef<number | null>(null);
  const [interimCaption, setInterimCaption] = useState<string | null>(null);
  const [ttsFallbackNotice, setTtsFallbackNotice] = useState<string | null>(null);
  const [expandedTraceId, setExpandedTraceId] = useState<string | null>(null);
  const [expandedMsgIds, setExpandedMsgIds] = useState<Record<string, boolean>>({});
  const [commentTargetLogId, setCommentTargetLogId] = useState<number | null>(null);
  const [commentText, setCommentText] = useState('');
  const [listenTrigger, setListenTrigger] = useState(0);

  const listEndRef = useRef<HTMLDivElement | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const ttsRafRef = useRef<number | null>(null);

  const isAr = lang === 'ar';

  useEffect(() => {
    listEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isSending]);

  const stopSpeaking = useCallback(() => {
    if (ttsRafRef.current !== null) {
      cancelAnimationFrame(ttsRafRef.current);
      ttsRafRef.current = null;
    }
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.src = '';
      audioRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    setAudioLevel(0);
    setAudioRoundness(0);
    setAvatarState((prev) => (prev === 'speaking' ? 'idle' : prev));
  }, []);

  useEffect(() => {
    return () => {
      stopSpeaking();
      if (happyTimerRef.current !== null) {
        window.clearTimeout(happyTimerRef.current);
      }
    };
  }, [stopSpeaking]);

  const playTts = useCallback(
    async (
      text: string,
      ttsLang: LangCode,
      ttsScript: ScriptType,
      streamId?: string | null
    ) => {
      if (isMuted || !text.trim()) return;
      stopSpeaking();

      const startAudioElement = async (url: string, isBlobUrl: boolean) => {
        const audio = new Audio();
        if (!isBlobUrl) {
          audio.crossOrigin = 'anonymous';
        }
        audio.preload = 'auto';
        audio.src = url;
        audioRef.current = audio;

        const ctx = new AudioContext();
        if (ctx.state === 'suspended') {
          await ctx.resume().catch(() => {});
        }
        audioCtxRef.current = ctx;
        const source = ctx.createMediaElementSource(audio);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 64;
        source.connect(analyser);
        analyser.connect(ctx.destination);
        const data = new Uint8Array(analyser.frequencyBinCount);

        const tick = () => {
          if (!audioRef.current) return;
          analyser.getByteFrequencyData(data);
          const avg = data.reduce((a, b) => a + b, 0) / data.length;
          let low = 0;
          let high = 0;
          for (let i = 1; i <= 5; i++) low += data[i];
          for (let i = 6; i <= 18; i++) high += data[i];
          const round = low / 4 / Math.max(1, (high / 13) * 3.2);
          setAudioLevel(Math.min(1, avg / 85));
          setAudioRoundness(Math.min(1, Math.max(0, round - 0.45)));
          ttsRafRef.current = requestAnimationFrame(tick);
        };

        audio.onplay = () => {
          setAvatarState('speaking');
          tick();
        };
        audio.onended = () => {
          if (isBlobUrl) URL.revokeObjectURL(url);
          stopSpeaking();
          if (continuousMode) {
            setListenTrigger((n) => n + 1);
          }
        };
        audio.onerror = () => {
          if (isBlobUrl) URL.revokeObjectURL(url);
          stopSpeaking();
        };

        await audio.play();
      };

      try {
        setTtsFallbackNotice(null);
        const streamUrl = getTtsStreamUrl(streamId, { text, lang: ttsLang, script: ttsScript });
        await startAudioElement(streamUrl, false);
      } catch {
        // Repli sur POST /api/voice/tts (ex: mode browser_only ou flux expiré)
        try {
          const res = await synthesizeSpeech({ text, lang: ttsLang, script: ttsScript });
          if (res.fallback_used && res.fallback_notice) {
            setTtsFallbackNotice(res.fallback_notice);
          }
          if (res.blob.size > 0 && res.blob.type.startsWith('audio/')) {
            const blobUrl = URL.createObjectURL(res.blob);
            await startAudioElement(blobUrl, true);
          } else {
            stopSpeaking();
          }
        } catch {
          stopSpeaking();
        }
      }
    },
    [continuousMode, isMuted, stopSpeaking]
  );

  const handleSend = useCallback(
    async (rawText: string) => {
      const text = rawText.trim();
      if (!text || isSending) return;

      stopSpeaking();
      setInput('');
      setIsSending(true);
      setAvatarState('thinking');
      setReasoningStep(isAr ? 'تحليل اللغة والطلب...' : 'Analyse sémantique & SQL...');

      const userMsg: ChatMessageItem = {
        id: `u-${Date.now()}`,
        role: 'user',
        content: text,
      };

      const history: ChatHistoryItem[] = messages
        .filter((m) => m.id !== 'welcome')
        .slice(-10)
        .map((m) => ({ role: m.role, content: m.content }));

      setMessages((prev) => [...prev, userMsg]);

      try {
        const res: ChatResponse = await sendChatMessage({
          message: text,
          history,
          lang: langForcee ? lang : 'auto',
          script: scriptChoisi,
          session_id: sessionId,
          contexte: {
            page: 'carte',
            gouv_id: activeGouvId,
            zone_id: activeZoneId,
            lot_id: activeLotId,
            favoris: [],
          },
        });

        if (res.reasoning_trace?.length > 0) {
          setReasoningStep(res.reasoning_trace[res.reasoning_trace.length - 1]);
        }

        const assistantMsg: ChatMessageItem = {
          id: `a-${res.log_id || Date.now()}`,
          role: 'assistant',
          content: res.message,
          logId: res.log_id,
          detectedLang: res.detected_lang,
          script: res.script,
          ttsText: res.tts_text || res.message,
          reasoningTrace: res.reasoning_trace,
          feedback: null,
        };

        const ttsText = res.tts_text || res.message;
        const ttsLang = res.detected_lang || lang;
        const ttsScript = res.script || 'latin';

        setMessages((prev) => [...prev, assistantMsg]);

        if (res.action && (res.action.type as string) === 'clear_history') {
          // « efface la conversation » : on repart de l'accueil
          setMessages((prev) => [prev[0], assistantMsg]);
        } else if (res.action && res.action.type !== 'none') {
          onAction(res.action);
        }

        setAvatarState('idle');
        if (!isMuted) {
          void playTts(ttsText, ttsLang, ttsScript, res.tts_stream_id);
        }
      } catch (err) {
        setAvatarState('idle');
        setMessages((prev) => [
          ...prev,
          {
            id: `err-${Date.now()}`,
            role: 'assistant',
            content: getFriendlyErrorMessage(err),
          },
        ]);
      } finally {
        setIsSending(false);
        setReasoningStep(undefined);
      }
    },
    [
      activeGouvId,
      activeLotId,
      activeZoneId,
      isAr,
      isMuted,
      isSending,
      lang,
      langForcee,
      scriptChoisi,
      messages,
      onAction,
      playTts,
      sessionId,
      stopSpeaking,
    ]
  );

  const handleFeedback = async (msg: ChatMessageItem, avis: 1 | -1, commentaire?: string) => {
    if (!msg.logId) return;
    setMessages((prev) =>
      prev.map((m) => (m.id === msg.id ? { ...m, feedback: avis } : m))
    );
    if (avis === 1) {
      if (happyTimerRef.current !== null) {
        window.clearTimeout(happyTimerRef.current);
      }
      setAvatarState((prev) => (prev === 'idle' ? 'happy' : prev));
      happyTimerRef.current = window.setTimeout(() => {
        setAvatarState((prev) => (prev === 'happy' ? 'idle' : prev));
      }, 1600);
    }
    try {
      await submitChatFeedback(msg.logId, { avis, commentaire });
    } catch {
      // Silencieux : ne bloque pas la conversation
    }
  };

  const renderInlineBoldAndTables = (text: string, keyPrefix: string): React.ReactNode[] => {
    const lines = text.split('\n');
    const out: React.ReactNode[] = [];
    let i = 0;

    while (i < lines.length) {
      const isTableStart =
        lines[i].trim().startsWith('|') &&
        i + 1 < lines.length &&
        /^\s*\|[\s:\-|]+\|\s*$/.test(lines[i + 1]);

      if (isTableStart) {
        const parseRow = (ln: string) =>
          ln
            .trim()
            .replace(/^\|/, '')
            .replace(/\|$/, '')
            .split('|')
            .map((c) => c.trim());
        const headers = parseRow(lines[i]);
        i += 2;
        const rows: string[][] = [];
        while (i < lines.length && lines[i].trim().startsWith('|')) {
          rows.push(parseRow(lines[i]));
          i += 1;
        }
        out.push(
          <div key={`${keyPrefix}-tbl-${i}`} className="my-2 overflow-x-auto rounded-xl border border-[#D4DFE4]">
            <table className="w-full text-left text-[11px] sm:text-xs border-collapse">
              <thead className="bg-[#17598B] text-white">
                <tr>
                  {headers.map((h, hi) => (
                    <th key={hi} className="px-2.5 py-1.5 font-semibold whitespace-nowrap">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6E8F0] bg-white">
                {rows.map((r, ri) => (
                  <tr key={ri} className="hover:bg-[#F4F7FA]">
                    {r.map((cell, ci) => (
                      <td key={ci} className="px-2.5 py-1.5 text-slate-700 align-top">
                        {cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
        continue;
      }

      const line = lines[i];
      const segs = line.split(/(\*\*[^*]+\*\*)/g);
      out.push(
        <Fragment key={`${keyPrefix}-ln-${i}`}>
          {segs.map((seg, j) => {
            if (seg.startsWith('**') && seg.endsWith('**') && seg.length > 4) {
              return (
                <strong key={`${keyPrefix}-b-${i}-${j}`} className="font-bold">
                  {seg.slice(2, -2)}
                </strong>
              );
            }
            return <Fragment key={`${keyPrefix}-t-${i}-${j}`}>{seg.replace(/\*\*/g, '')}</Fragment>;
          })}
          {i < lines.length - 1 ? '\n' : ''}
        </Fragment>
      );
      i += 1;
    }
    return out;
  };

  const renderRichContent = (content: string) => {
    const parts: React.ReactNode[] = [];
    let lastIdx = 0;
    let match: RegExpExecArray | null;
    const regex = new RegExp(TAG_REGEX.source, 'g');

    while ((match = regex.exec(content)) !== null) {
      if (match.index > lastIdx) {
        parts.push(
          ...renderInlineBoldAndTables(content.slice(lastIdx, match.index), `seg-${lastIdx}`)
        );
      }
      const kind = match[1];
      const payload = match[2];
      const [first, ...rest] = payload.split(':');
      const label = rest.join(':') || first;

      if (kind === 'ZONE') {
        const zoneCode = Number(first);
        parts.push(
          <button
            key={`z-${match.index}`}
            type="button"
            onClick={() => !Number.isNaN(zoneCode) && onSelectZone(zoneCode)}
            className="inline-flex items-center gap-1 mx-0.5 my-0.5 rounded-full bg-[#17598B]/10 hover:bg-[#17598B] text-[#17598B] hover:text-white border border-[#17598B]/30 px-2.5 py-0.5 text-xs font-semibold transition-colors"
          >
            <MapPin className="w-3 h-3" />
            <span>{label}</span>
          </button>
        );
      } else if (kind === 'LOT') {
        const lotId = Number(first);
        parts.push(
          <button
            key={`l-${match.index}`}
            type="button"
            onClick={() => !Number.isNaN(lotId) && onSelectLot(lotId)}
            className="inline-flex items-center gap-1 mx-0.5 my-0.5 rounded-full bg-[#008D36]/10 hover:bg-[#008D36] text-[#008D36] hover:text-white border border-[#008D36]/30 px-2.5 py-0.5 text-xs font-semibold transition-colors"
          >
            <span>{label}</span>
          </button>
        );
      } else if (kind === 'CHOIX') {
        const cleanLabel = cleanChoicePayload(payload);
        parts.push(
          <button
            key={`c-${match.index}`}
            type="button"
            onClick={() => cleanLabel && handleSend(cleanLabel)}
            className="inline-flex items-center gap-1 mx-0.5 my-1 rounded-xl bg-white hover:bg-[#0A6FA9] text-[#0A6FA9] hover:text-white border border-[#0A6FA9] px-3 py-1 text-xs font-semibold shadow-sm transition-colors"
          >
            <Sparkles className="w-3 h-3" />
            <span>{cleanLabel}</span>
          </button>
        );
      } else if (kind === 'PDF') {
        const href = first.startsWith('http') ? first : `${API_BASE_URL}${first}`;
        parts.push(
          <a
            key={`p-${match.index}`}
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 mx-0.5 my-0.5 rounded-full bg-[#E94E1B]/10 hover:bg-[#E94E1B] text-[#E94E1B] hover:text-white border border-[#E94E1B]/30 px-2.5 py-0.5 text-xs font-semibold transition-colors"
          >
            <FileDown className="w-3 h-3" />
            <span>{label}</span>
          </a>
        );
      }

      lastIdx = regex.lastIndex;
    }

    if (lastIdx < content.length) {
      parts.push(...renderInlineBoldAndTables(content.slice(lastIdx), `seg-${lastIdx}`));
    }

    return parts;
  };

  const formatVoiceCaption = (raw?: string) => {
    if (!raw) return undefined;
    return raw
      .replace(TAG_REGEX, (_full, kind, payload: string) => {
        if (kind === 'CHOIX') return payload;
        const parts = payload.split(':');
        return parts.length > 1 ? parts.slice(1).join(':') : payload;
      })
      .replace(/\*\*/g, '');
  };

  const lastAssistantMsg = [...messages].reverse().find((m) => m.role === 'assistant');

  const isFull = layout === 'full';

  return (
    <div
      className={`flex flex-col h-full min-h-0 ${
        isFull
          ? 'bg-[#EEF4F9]'
          : 'bg-gradient-to-b from-[#EAF4FA]/90 via-[#F4F7FA]/95 to-white/95 backdrop-blur-2xl'
      }`}
      style={
        isFull
          ? {
              backgroundImage:
                'radial-gradient(rgba(23, 89, 139, 0.12) 1.2px, transparent 1.2px), linear-gradient(180deg, rgba(234, 244, 250, 0.92) 0%, rgba(244, 247, 250, 0.96) 55%, rgba(255, 255, 255, 0.98) 100%)',
              backgroundSize: '22px 22px, 100% 100%',
            }
          : undefined
      }
    >
      {/* Scène Avatar Dalila libre en avant-plan */}
      <DalilaAvatar
        state={avatarState}
        audioLevel={audioLevel}
        audioRoundness={audioRoundness}
        reasoningStep={reasoningStep}
        caption={
          interimCaption ||
          (continuousMode ? formatVoiceCaption(lastAssistantMsg?.content) : undefined)
        }
        layout={layout}
        onMinimize={onMinimize}
        onExpandChat={onExpandChat}
        onToggleMap={onToggleMap}
        lang={lang}
      />

      {/* Notice Repli TTS (BF8) */}
      {ttsFallbackNotice && (
        <div
          className={`${
            isFull ? 'w-full max-w-3xl mx-auto px-4' : 'mx-4'
          } mb-1`}
        >
          <div className="rounded-xl px-3 py-1.5 bg-[#FFED00]/25 border border-[#17598B]/15 text-[11px] font-medium text-[#17598B]">
            {ttsFallbackNotice}
          </div>
        </div>
      )}

      {/* Fil de messages éphémère avec fondu progressif vers Dalila */}
      <div
        className="flex-1 overflow-y-auto px-4 pt-5 pb-3"
        style={{
          WebkitMaskImage:
            'linear-gradient(to bottom, transparent 0%, black 10%, black 100%)',
          maskImage: 'linear-gradient(to bottom, transparent 0%, black 10%, black 100%)',
        }}
      >
        <div className={`space-y-3 ${isFull ? 'max-w-3xl mx-auto w-full' : ''}`}>
        {messages.map((msg) => {
          const isUser = msg.role === 'user';
          const isRtlMsg =
            msg.detectedLang === 'ar' ||
            ((msg.detectedLang === 'tn' || msg.detectedLang === 'dz' || msg.detectedLang === 'ly') &&
              msg.script === 'arabic');

          return (
            <div
              key={msg.id}
              dir={isRtlMsg ? 'rtl' : 'ltr'}
              className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}
            >
              <div
                className={`max-w-[88%] rounded-2xl px-4 py-2.5 text-xs sm:text-sm leading-relaxed transition-colors ${
                  isUser
                    ? 'bg-[#17598B] text-white rounded-ee-sm shadow-sm'
                    : 'bg-white/80 backdrop-blur-md border border-[#17598B]/15 text-slate-800 rounded-es-sm shadow-[0_2px_12px_rgba(23,89,139,0.06)]'
                }`}
              >
                <div
                  className={`whitespace-pre-wrap break-words ${
                    !isUser && msg.content.length > 1100 && !expandedMsgIds[msg.id]
                      ? 'max-h-56 overflow-hidden'
                      : ''
                  }`}
                >
                  {isUser ? msg.content : renderRichContent(msg.content)}
                </div>
                {!isUser && msg.content.length > 1100 && (
                  <button
                    type="button"
                    onClick={() =>
                      setExpandedMsgIds((prev) => ({ ...prev, [msg.id]: !prev[msg.id] }))
                    }
                    className="mt-1 text-[11px] font-semibold text-[#0A6FA9] hover:underline"
                  >
                    {expandedMsgIds[msg.id]
                      ? isAr
                        ? 'عرض أقل ▴'
                        : 'Réduire ▴'
                      : isAr
                        ? 'قراءة المزيد ▾'
                        : 'Lire la suite ▾'}
                  </button>
                )}

                {/* Métadonnées assistant + replay audio + feedback */}
                {!isUser && msg.id !== 'welcome' && (
                  <div className="mt-2 pt-1.5 border-t border-[#E6E8F0] flex flex-wrap items-center justify-between gap-2 text-[10px] text-slate-500">
                    <div className="flex items-center gap-1.5">
                      {msg.detectedLang && (
                        <span className="rounded bg-[#F4F7FA] border border-[#D4DFE4] px-1.5 py-0.5 font-semibold text-[#17598B] uppercase">
                          {msg.detectedLang}
                          {msg.script === 'arabizi' ? ' · arabizi' : ''}
                        </span>
                      )}
                      {msg.ttsText && (
                        <button
                          type="button"
                          onClick={() =>
                            playTts(
                              msg.ttsText || msg.content,
                              msg.detectedLang || lang,
                              msg.script || 'latin'
                            )
                          }
                          title="Écouter"
                          className="p-1 rounded hover:bg-[#E6E8F0] text-[#0A6FA9]"
                        >
                          <Volume2 className="w-3.5 h-3.5" />
                        </button>
                      )}
                      {msg.reasoningTrace && msg.reasoningTrace.length > 0 && (
                        <button
                          type="button"
                          onClick={() =>
                            setExpandedTraceId((prev) => (prev === msg.id ? null : msg.id))
                          }
                          className="inline-flex items-center gap-0.5 text-[#2C89AA] hover:underline"
                        >
                          <span>Trace ({msg.reasoningTrace.length})</span>
                          {expandedTraceId === msg.id ? (
                            <ChevronUp className="w-3 h-3" />
                          ) : (
                            <ChevronDown className="w-3 h-3" />
                          )}
                        </button>
                      )}
                    </div>

                    {msg.logId && (
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => handleFeedback(msg, 1)}
                          aria-label="Utile"
                          className={`p-1 rounded transition-colors ${
                            msg.feedback === 1
                              ? 'bg-[#008D36]/15 text-[#008D36]'
                              : 'hover:bg-[#E6E8F0]'
                          }`}
                        >
                          <ThumbsUp className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            handleFeedback(msg, -1);
                            setCommentTargetLogId(msg.logId ?? null);
                          }}
                          aria-label="À améliorer"
                          className={`p-1 rounded transition-colors ${
                            msg.feedback === -1
                              ? 'bg-[#E94E1B]/15 text-[#E94E1B]'
                              : 'hover:bg-[#E6E8F0]'
                          }`}
                        >
                          <ThumbsDown className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    )}
                  </div>
                )}

                {/* Trace de raisonnement dépliable */}
                {expandedTraceId === msg.id && msg.reasoningTrace && (
                  <ul className="mt-1.5 pt-1.5 border-t border-dashed border-[#D4DFE4] space-y-0.5 text-[10px] text-slate-600">
                    {msg.reasoningTrace.map((step, idx) => (
                      <li key={idx}>• {step}</li>
                    ))}
                  </ul>
                )}

                {/* Commentaire optionnel sur avis négatif */}
                {msg.logId && commentTargetLogId === msg.logId && (
                  <div className="mt-2 flex gap-1.5">
                    <input
                      type="text"
                      value={commentText}
                      onChange={(e) => setCommentText(e.target.value)}
                      placeholder="Précisez ce qui manquait (optionnel)..."
                      className="flex-1 rounded-lg border border-[#D4DFE4] px-2 py-1 text-[11px] focus:outline-none focus:border-[#04B4E3]"
                    />
                    <button
                      type="button"
                      onClick={() => {
                        handleFeedback(msg, -1, commentText);
                        setCommentTargetLogId(null);
                        setCommentText('');
                      }}
                      className="rounded-lg bg-[#17598B] text-white px-2.5 py-1 text-[11px] font-semibold"
                    >
                      OK
                    </button>
                  </div>
                )}
              </div>
            </div>
          );
        })}

        {isSending && (
          <div className="flex items-start">
            <div className="rounded-2xl rounded-es-sm bg-white border border-[#D4DFE4] px-3.5 py-2.5 text-xs text-[#0A6FA9] flex items-center gap-2 shadow-sm">
              <span className="w-2 h-2 rounded-full bg-[#04B4E3] animate-bounce" />
              <span className="w-2 h-2 rounded-full bg-[#04B4E3] animate-bounce [animation-delay:150ms]" />
              <span className="w-2 h-2 rounded-full bg-[#04B4E3] animate-bounce [animation-delay:300ms]" />
              <span className="ms-1 font-medium">{reasoningStep || 'Dalila réfléchit...'}</span>
            </div>
          </div>
        )}

        <div ref={listEndRef} />
        </div>
      </div>

      {/* Suggestions rapides initiales */}
      {messages.length <= 2 && (
        <div className="px-4 pb-2.5">
          <div
            className={
              isFull
                ? 'max-w-3xl mx-auto w-full flex flex-wrap items-center justify-center gap-2'
                : 'flex gap-1.5 overflow-x-auto no-scrollbar py-0.5'
            }
          >
            {STARTER_PROMPTS.map((p, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => handleSend(p)}
                className="shrink-0 rounded-full bg-white/90 backdrop-blur-sm border border-[#17598B]/15 hover:border-[#04B4E3] hover:bg-white px-3.5 py-1.5 text-[11px] font-medium text-[#17598B] shadow-sm transition-colors"
              >
                {p}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Dock de saisie & contrôles vocaux flottant */}
      <div className="p-3.5 bg-white/80 backdrop-blur-xl border-t border-[#17598B]/10">
        <div className={`space-y-2 ${isFull ? 'max-w-3xl mx-auto w-full' : ''}`}>
        <VoiceControls
          lang={voiceLang}
          isMuted={isMuted}
          onToggleMute={() => {
            setIsMuted((prev) => {
              if (!prev) stopSpeaking();
              return !prev;
            });
          }}
          continuousMode={continuousMode}
          onToggleContinuous={() => setContinuousMode((prev) => !prev)}
          isSpeaking={avatarState === 'speaking'}
          onStopSpeaking={stopSpeaking}
          onListeningChange={(listening) =>
            setAvatarState(listening ? 'listening' : isSending ? 'thinking' : 'idle')
          }
          onMicLevelChange={setAudioLevel}
          onInterimCaption={setInterimCaption}
          onTranscriptReady={(text, autoSend) => {
            if (autoSend) {
              handleSend(text);
            } else {
              setInput(text);
            }
          }}
          listenTrigger={listenTrigger}
        />

        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSend(input);
          }}
          className="flex items-center gap-2"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            maxLength={500}
            placeholder={
              isAr
                ? 'اكتب سؤالك هنا (عربي، فرنسي، تونسي)...'
                : 'Posez votre question (tunisien, FR, EN, AR)...'
            }
            className="flex-1 rounded-xl border border-[#D4DFE4] bg-[#F4F7FA] px-3.5 py-2 text-xs sm:text-sm text-slate-800 placeholder:text-slate-400 focus:outline-none focus:border-[#04B4E3] focus:bg-white"
          />
          <button
            type="submit"
            disabled={!input.trim() || isSending}
            aria-label="Envoyer"
            className="inline-flex items-center justify-center rounded-xl bg-[#17598B] hover:bg-[#0A6FA9] disabled:opacity-40 text-white p-2.5 shadow-sm transition-colors"
          >
            <Send className="w-4 h-4" />
          </button>
        </form>
        </div>
      </div>
    </div>
  );
}
