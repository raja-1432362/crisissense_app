import { MapPin, Mic, RefreshCw, ShieldAlert, Trash2, Volume2 } from 'lucide-react';
import { Suspense, lazy, useEffect, useRef, useState } from 'react';
import { PageShell } from '../components/PageShell';

const LocationPickerMap = lazy(() => import('../components/LocationPickerMap'));
import { API_BASE, apiFetch, getAuth, setAuth } from '../lib/api';
import { isFirebaseConfigured, signInWithGoogleFirebase } from '../lib/firebase';
import { LANGS, LangCode, tr } from '../lib/i18n';
import { OutboxItem, allOutboxItems, clearOutboxItems, delOutboxItem, putOutboxItem } from '../lib/outbox';

interface Candidate {
  id: string;
  name: string;
  kind: string;
  district: string;
}

interface GuidanceItem {
  text: string;
  source: string;
  last_reviewed: string;
}

interface ShelterItem {
  id: string;
  name: string;
  type: string;
  availability: string;
  source: string;
}

const GUIDED_TAGS = [
  'Flood water rising',
  'People trapped',
  'Someone injured',
  'Children / elderly at risk',
  'Fire',
  'Building collapse',
];

export default function ReportPage() {
  const [lang, setLang] = useState<LangCode>('en');
  const [text, setText] = useState('');
  const [forOther, setForOther] = useState(false);
  const [relationship, setRelationship] = useState('');
  const [clue, setClue] = useState('');
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [selectedPlace, setSelectedPlace] = useState<string | null>(null);
  const [gps, setGps] = useState<{ lat: number; lon: number; accuracy_m?: number } | null>(null);
  const [gpsStatus, setGpsStatus] = useState('');
  const [lowData, setLowData] = useState(false);
  const [recording, setRecording] = useState(false);
  const [dictating, setDictating] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [items, setItems] = useState<OutboxItem[]>([]);
  const [guidance, setGuidance] = useState<GuidanceItem[]>([]);
  const [shelters, setShelters] = useState<ShelterItem[]>([]);
  const [banners, setBanners] = useState<{ id: string; message: string }[]>([]);
  const [replyDrafts, setReplyDrafts] = useState<Record<string, string>>({});
  const [statusNotes, setStatusNotes] = useState<Record<string, string>>({});
  const [citizenUser, setCitizenUser] = useState(() => getAuth().user);
  const [error, setError] = useState('');
  const recorderRef = useRef<MediaRecorder | null>(null);
  const ttsAudioRef = useRef<HTMLAudioElement | null>(null);
  const syncingRef = useRef(false);

  const loadOutbox = async () => {
    const all = await allOutboxItems();
    setItems(all.sort((a, b) => b.created - a.created));
  };

  const syncAll = async () => {
    if (syncingRef.current || !navigator.onLine) return;
    syncingRef.current = true;
    try {
      const all = (await allOutboxItems()).sort((a, b) => a.created - b.created);
      for (const item of all) {
        if (item.state === 'rejected' || (item.receipt && (item.mediaDone || !item.media))) continue;
        try {
          if (!item.receipt) {
            item.state = 'uploading';
            await putOutboxItem(item);
            await loadOutbox();
            const res = await fetch(`${API_BASE}/reports`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(item.payload),
            });
            if (res.status === 400 || res.status === 422) {
              item.state = 'rejected';
              await putOutboxItem(item);
              continue;
            }
            if (!res.ok) throw new Error('sync failed');
            const b = await res.json();
            item.receipt = {
              report_id: b.report_id,
              token: b.access_token,
              ref: b.receipt_ref,
              at: b.server_received_at,
            };
            item.state = 'received';
            await putOutboxItem(item);
          }
          if (item.media && !item.mediaDone && item.receipt) {
            const m = await fetch(`${API_BASE}/reports/${item.receipt.report_id}/media`, {
              method: 'POST',
              headers: {
                'Content-Type': (item.media.type || 'audio/webm').split(';')[0],
                'X-Report-Token': item.receipt.token,
                'X-Consent': 'true',
              },
              body: item.media,
            });
            if (m.ok || m.status === 413 || m.status === 415) {
              item.mediaDone = true;
              await putOutboxItem(item);
            }
          }
        } catch {
          item.attempts += 1;
          item.state = item.receipt ? 'received' : 'waiting';
          await putOutboxItem(item);
        }
      }
      await loadOutbox();
    } finally {
      syncingRef.current = false;
    }
  };

  useEffect(() => {
    loadOutbox();
    syncAll();
    fetch(`${API_BASE}/guidance`).then((r) => r.json()).then((d) => setGuidance(d.items || [])).catch(() => {});
    fetch(`${API_BASE}/shelters/nearby`).then((r) => r.json()).then((d) => setShelters(d.items || [])).catch(() => {});
    fetch(`${API_BASE}/banners`).then((r) => r.json()).then((d) => setBanners(d.items || [])).catch(() => {});
    const onOnline = () => syncAll();
    window.addEventListener('online', onOnline);
    return () => window.removeEventListener('online', onOnline);
  }, []);

  const stopAllSpeech = () => {
    if (ttsAudioRef.current) {
      ttsAudioRef.current.pause();
      ttsAudioRef.current = null;
    }
    if (window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
    setSpeaking(false);
  };

  const readAloud = (msg: string) => {
    if (speaking) {
      stopAllSpeech();
      return;
    }
    stopAllSpeech();
    setSpeaking(true);

    const speakFallback = () => {
      if (!window.speechSynthesis) {
        setSpeaking(false);
        return;
      }
      const u = new SpeechSynthesisUtterance(msg);
      const targetLang = { en: 'en-IN', bn: 'bn-IN', hi: 'hi-IN', 'bn-Latn': 'bn-IN' }[lang];
      u.lang = targetLang;
      const voices = window.speechSynthesis.getVoices();
      const prefix = targetLang.split('-')[0];
      const match =
        voices.find((v) => v.lang.toLowerCase() === targetLang.toLowerCase()) ||
        voices.find((v) => v.lang.toLowerCase().startsWith(prefix));
      if (match) u.voice = match;
      u.onend = () => setSpeaking(false);
      u.onerror = () => setSpeaking(false);
      window.speechSynthesis.speak(u);
    };

    const spokenText = lang === 'bn-Latn' ? `${tr('bn', 'tagline')}. ${tr('bn', 'text_hint')}` : msg;
    const ttsLang = lang === 'bn-Latn' ? 'bn' : lang;
    if (navigator.onLine) {
      const audio = new Audio(`${API_BASE}/tts?lang=${encodeURIComponent(ttsLang)}&text=${encodeURIComponent(spokenText)}`);
      ttsAudioRef.current = audio;
      audio.onended = () => setSpeaking(false);
      audio.onerror = () => speakFallback();
      audio.play().catch(() => speakFallback());
    } else {
      speakFallback();
    }
  };

  const startDictation = () => {
    const W = window as unknown as { SpeechRecognition?: new () => unknown; webkitSpeechRecognition?: new () => unknown };
    const Ctor = W.SpeechRecognition || W.webkitSpeechRecognition;
    if (!Ctor) {
      setError('Live speech dictation is not supported in this browser. Use Record or Text.');
      return;
    }
    const rec = new Ctor() as {
      lang: string;
      interimResults: boolean;
      onresult: (e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
      onerror: () => void;
      onend: () => void;
      start: () => void;
    };
    rec.lang = { en: 'en-IN', bn: 'bn-IN', hi: 'hi-IN', 'bn-Latn': 'en-IN' }[lang];
    rec.interimResults = false;
    rec.onresult = (e) => {
      const spoken = Array.from(e.results).map((r) => r[0].transcript).join(' ');
      setText((prev) => (prev ? `${prev} ${spoken}` : spoken));
    };
    rec.onerror = () => setDictating(false);
    rec.onend = () => setDictating(false);
    setDictating(true);
    rec.start();
  };

  const toggleRecord = async () => {
    if (recorderRef.current) {
      recorderRef.current.stop();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const chunks: Blob[] = [];
      const rec = new MediaRecorder(stream);
      rec.ondataavailable = (e) => chunks.push(e.data);
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunks, { type: rec.mimeType || 'audio/webm' });
        setAudioBlob(blob);
        setAudioUrl(URL.createObjectURL(blob));
        setRecording(false);
        recorderRef.current = null;
      };
      rec.start();
      recorderRef.current = rec;
      setRecording(true);
    } catch {
      setError('Microphone unavailable. Please use text reporting.');
    }
  };

  const searchPlaces = async () => {
    setError('');
    if (!clue.trim()) {
      setError('Enter a city, village, or landmark name to search.');
      return;
    }
    try {
      const r = await fetch(`${API_BASE}/location-candidates?q=${encodeURIComponent(clue)}`);
      const d = await r.json();
      setCandidates(d.candidates || []);
      setSelectedPlace(null);
      if (!d.candidates || d.candidates.length === 0) {
        setError('No matching place found in gazetteer. Your written description will still be saved.');
      }
    } catch {
      setError('Offline: place search unavailable. Your written description will be saved.');
    }
  };

  const captureGps = () => {
    if (!navigator.geolocation) {
      setGpsStatus('Geolocation is not supported by this browser.');
      return;
    }
    setGpsStatus('Requesting GPS...');
    navigator.geolocation.getCurrentPosition(
      (p) => {
        setGps({ lat: p.coords.latitude, lon: p.coords.longitude, accuracy_m: p.coords.accuracy });
        setGpsStatus(`Phone location captured (${p.coords.latitude.toFixed(4)}, ${p.coords.longitude.toFixed(4)}).`);
      },
      () => setGpsStatus('Could not get GPS. Please describe a nearby landmark.'),
      { enableHighAccuracy: true, timeout: 12000 }
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    const finalText = text.trim() || (audioBlob ? '[Voice report. Written description not provided.]' : '');
    if (!finalText) {
      setError('Please describe what is happening or record voice.');
      return;
    }
    const item: OutboxItem = {
      id: crypto.randomUUID(),
      created: Date.now(),
      state: 'saved_local',
      attempts: 0,
      media: lowData ? null : audioBlob,
      mediaDone: false,
      payload: {
        idempotency_key: crypto.randomUUID(),
        text: finalText,
        language_hint: lang,
        for_other: forOther,
        relationship_to_affected: forOther && relationship.trim() ? relationship.trim() : null,
        reporter_gps: gps,
        incident_location_clue: clue.trim() || null,
        confirmed_place_id: selectedPlace,
        source_device: navigator.userAgent.slice(0, 190),
        client_created_at: new Date().toISOString(),
      },
    };
    await putOutboxItem(item);
    setText('');
    setClue('');
    setCandidates([]);
    setSelectedPlace(null);
    setAudioBlob(null);
    setAudioUrl(null);
    await loadOutbox();
    await syncAll();
  };

  const checkStatus = async (item: OutboxItem) => {
    if (!item.receipt) {
      setStatusNotes((p) => ({ ...p, [item.id]: 'Saved locally only — sync when online to check server status.' }));
      return;
    }
    setStatusNotes((p) => ({ ...p, [item.id]: 'Checking server status...' }));
    try {
      const r = await fetch(`${API_BASE}/reports/${item.receipt.report_id}`, {
        headers: { 'X-Report-Token': item.receipt.token },
      });
      if (!r.ok) {
        setStatusNotes((p) => ({ ...p, [item.id]: `Server returned ${r.status} (report may have been deleted).` }));
        return;
      }
      const b = await r.json();
      item.state = ['processing', 'under_review', 'action_recorded'].includes(b.state) ? b.state : 'received';
      item.followUps = b.follow_up_questions;
      item.clarifications = b.clarifications;
      await putOutboxItem(item);
      await loadOutbox();
      setStatusNotes((p) => ({
        ...p,
        [item.id]: `Status: ${item.state} · Location: ${b.incident_location_status} · Checked ${new Date().toLocaleTimeString()}`,
      }));
    } catch {
      setStatusNotes((p) => ({ ...p, [item.id]: 'Offline: could not reach server.' }));
    }
  };

  const sendUpdate = async (item: OutboxItem, kind: 'safe' | 'update', msg: string) => {
    if (!item.receipt) return;
    try {
      const r = await fetch(`${API_BASE}/reports/${item.receipt.report_id}/updates`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Report-Token': item.receipt.token },
        body: JSON.stringify({ kind, text: msg }),
      });
      if (!r.ok) throw new Error('Update failed');
      setStatusNotes((p) => ({ ...p, [item.id]: 'Update sent to control room.' }));
      await checkStatus(item);
    } catch {
      setStatusNotes((p) => ({ ...p, [item.id]: 'Failed to send update.' }));
    }
  };

  const replyClarification = async (item: OutboxItem, clarificationId: string) => {
    const val = (replyDrafts[clarificationId] || '').trim();
    if (!item.receipt || !val) return;
    try {
      const r = await fetch(`${API_BASE}/reports/${item.receipt.report_id}/clarifications/reply`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Report-Token': item.receipt.token },
        body: JSON.stringify({ clarification_id: clarificationId, text: val }),
      });
      if (!r.ok) throw new Error('Reply failed');
      setReplyDrafts((prev) => ({ ...prev, [clarificationId]: '' }));
      setStatusNotes((p) => ({ ...p, [item.id]: 'Reply sent.' }));
      await checkStatus(item);
    } catch {
      setStatusNotes((p) => ({ ...p, [item.id]: 'Failed to send reply.' }));
    }
  };

  const exportData = async (item: OutboxItem) => {
    if (!item.receipt) return;
    try {
      const r = await fetch(`${API_BASE}/me/data-requests`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Report-Token': item.receipt.token },
        body: JSON.stringify({ kind: 'export', report_id: item.receipt.report_id }),
      });
      if (!r.ok) {
        setStatusNotes((p) => ({ ...p, [item.id]: `Export failed (${r.status}).` }));
        return;
      }
      const data = await r.json();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `crisissense-report-${item.receipt.ref || item.id.slice(0, 8)}.json`;
      a.click();
      URL.revokeObjectURL(url);
      setStatusNotes((p) => ({ ...p, [item.id]: 'Report JSON downloaded.' }));
    } catch {
      setStatusNotes((p) => ({ ...p, [item.id]: 'Export failed.' }));
    }
  };

  const deleteReport = async (item: OutboxItem) => {
    if (!confirm('Delete this report from this device' + (item.receipt ? ' and request server deletion?' : '?'))) return;
    if (item.receipt && navigator.onLine) {
      try {
        const r = await fetch(`${API_BASE}/me/data-requests`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-Report-Token': item.receipt.token },
          body: JSON.stringify({ kind: 'deletion', report_id: item.receipt.report_id }),
        });
        if (r.ok) {
          const d = await r.json();
          if (d.status === 'blocked_legal_hold') {
            setStatusNotes((p) => ({ ...p, [item.id]: 'Cannot delete: report is under a legal hold.' }));
            return;
          }
        }
      } catch {
        /* still allow local removal if offline */
      }
    }
    await delOutboxItem(item.id);
    await loadOutbox();
  };

  return (
    <PageShell
      tag="[ CITIZEN_INTAKE // OFFLINE_FIRST ]"
      title="Report an Emergency"
      subtitle={tr(lang, 'tagline')}
      rightSlot={
        <>
          <select
            aria-label="Language"
            value={lang}
            onChange={(e) => setLang(e.target.value as LangCode)}
            className="bg-black border border-white/25 text-white font-manrope text-[13px] px-3 py-2"
          >
            {Object.entries(LANGS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => readAloud(`${tr(lang, 'tagline')}. ${tr(lang, 'text_hint')}`)}
            className={`border px-3 py-2 font-manrope text-[13px] flex items-center gap-2 transition-colors ${
              speaking ? 'border-[#AFDDFF] bg-[#AFDDFF] text-black' : 'border-white/25 hover:border-[#AFDDFF]'
            }`}
          >
            <Volume2 className={`w-4 h-4 ${speaking ? 'text-black' : 'text-[#AFDDFF]'}`} />
            {speaking ? 'Stop reading' : tr(lang, 'read_aloud')}
          </button>
          <button
            type="button"
            onClick={async () => {
              if (confirm('Clear all saved drafts and local history from this device?')) {
                await clearOutboxItems();
                await loadOutbox();
              }
            }}
            className="border border-white/25 px-3 py-2 font-manrope text-[13px] flex items-center gap-2 hover:border-[#AFDDFF]"
          >
            <Trash2 className="w-4 h-4 text-[#AFDDFF]" />
            {tr(lang, 'quick_exit')}
          </button>
        </>
      }
    >
      {banners.map((b) => (
        <div key={b.id} className="border border-[#AFDDFF] bg-[#AFDDFF]/10 px-4 py-3 mb-6 font-manrope text-[13px]">
          {b.message}
        </div>
      ))}

      <div className="border border-white/20 bg-white/[0.03] px-4 py-3 mb-8 flex items-start gap-3">
        <ShieldAlert className="w-5 h-5 text-[#AFDDFF] shrink-0 mt-0.5" />
        <p className="font-manrope text-[13px] leading-[18px] text-white/80">{tr(lang, 'disclaimer')}</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
        {/* Left: Intake Form */}
        <form onSubmit={handleSubmit} className="lg:col-span-7 border border-white/20 p-6 bg-black">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-6">
            <span className="font-manrope text-[#AFDDFF] text-[13px]">[ 01 // VOICE_&amp;_TEXT ]</span>
            <label className="font-manrope text-[13px] text-white/70 flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={lowData} onChange={(e) => setLowData(e.target.checked)} />
              {tr(lang, 'low_data')}
            </label>
          </div>

          {/* Voice recorder + Web Speech dictation */}
          <div className="mb-6 flex flex-wrap items-center gap-4 border border-white/15 p-4">
            <button
              type="button"
              onClick={toggleRecord}
              className="border border-[#AFDDFF] px-4 py-2 font-manrope text-[13px] text-[#AFDDFF] flex items-center gap-2 hover:bg-[#AFDDFF] hover:text-black transition-colors"
            >
              <Mic className="w-4 h-4" />
              {recording ? tr(lang, 'stop') : tr(lang, 'rec')}
            </button>
            <button
              type="button"
              onClick={startDictation}
              className="border border-white/30 px-4 py-2 font-manrope text-[13px] text-white flex items-center gap-2 hover:border-[#AFDDFF] hover:text-[#AFDDFF] transition-colors"
            >
              <Mic className="w-4 h-4 text-[#AFDDFF]" />
              {dictating ? 'Listening…' : 'Dictate to text'}
            </button>
            {audioUrl && <audio controls src={audioUrl} className="h-9" />}
          </div>

          {/* Guided one-tap tags */}
          <div className="flex flex-wrap gap-2 mb-4">
            {GUIDED_TAGS.map((tag) => (
              <button
                key={tag}
                type="button"
                onClick={() => setText((prev) => (prev ? `${prev}, ${tag}` : tag))}
                className="border border-white/20 px-3 py-1.5 font-manrope text-[12px] text-white/80 hover:border-[#AFDDFF] hover:text-[#AFDDFF]"
              >
                + {tag}
              </button>
            ))}
          </div>

          <label htmlFor="report-text" className="block font-manrope text-[13px] mb-1">
            {tr(lang, 'text_label')}
          </label>
          <p className="font-manrope text-[12px] text-white/50 mb-2">{tr(lang, 'text_hint')}</p>
          <textarea
            id="report-text"
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={4}
            maxLength={5000}
            className="w-full bg-black border border-white/25 p-3 font-manrope text-[14px] text-white focus:outline-none focus:border-[#AFDDFF] mb-4"
          />

          <label className="flex items-center gap-2 font-manrope text-[13px] mb-4 cursor-pointer">
            <input type="checkbox" checked={forOther} onChange={(e) => setForOther(e.target.checked)} />
            {tr(lang, 'other')}
          </label>

          {forOther && (
            <div className="mb-4">
              <label htmlFor="rel" className="block font-manrope text-[12px] text-white/70 mb-1">
                {tr(lang, 'rel_label')}
              </label>
              <input
                id="rel"
                type="text"
                value={relationship}
                onChange={(e) => setRelationship(e.target.value)}
                className="w-full bg-black border border-white/25 px-3 py-2 font-manrope text-[13px] text-white"
              />
            </div>
          )}

          {/* Location Resolver */}
          <div className="border-t border-white/15 pt-5 mt-5 mb-6">
            <span className="font-manrope text-[#AFDDFF] text-[13px] block mb-3">[ 02 // LOCATION_RESOLVER ]</span>
            <label htmlFor="loc-clue" className="block font-manrope text-[13px] mb-2">
              {tr(lang, 'loc_label')}
            </label>
            <div className="flex flex-col sm:flex-row gap-2 mb-3">
              <input
                id="loc-clue"
                type="text"
                value={clue}
                onChange={(e) => setClue(e.target.value)}
                placeholder="e.g. Mumbai, Chennai, Delhi, Guwahati, Haldia..."
                className="flex-1 bg-black border border-white/25 px-3 py-2 font-manrope text-[13px] text-white focus:outline-none focus:border-[#AFDDFF]"
              />
              <button
                type="button"
                onClick={searchPlaces}
                className="border border-white/30 px-4 py-2 font-manrope text-[13px] hover:border-[#AFDDFF]"
              >
                {tr(lang, 'search')}
              </button>
              <button
                type="button"
                onClick={captureGps}
                className="border border-white/30 px-4 py-2 font-manrope text-[13px] flex items-center gap-2 hover:border-[#AFDDFF]"
              >
                <MapPin className="w-4 h-4 text-[#AFDDFF]" />
                GPS
              </button>
            </div>
            {gpsStatus && <p className="font-manrope text-[12px] text-[#AFDDFF] mb-2">{gpsStatus}</p>}
            {!lowData && (
              <Suspense fallback={<div className="h-[220px] border border-white/15 flex items-center justify-center text-[12px] text-white/50">Loading interactive map...</div>}>
                <LocationPickerMap
                  gps={gps}
                  onPick={(coords) => {
                    setGps(coords);
                    setGpsStatus(`Map pin set (${coords.lat.toFixed(4)}, ${coords.lon.toFixed(4)}).`);
                  }}
                />
              </Suspense>
            )}
            {candidates.length > 0 && (
              <div className="space-y-1.5 border border-white/15 p-3">
                {candidates.map((c) => (
                  <label key={c.id} className="flex items-center gap-2 font-manrope text-[13px] cursor-pointer">
                    <input
                      type="radio"
                      name="place_cand"
                      checked={selectedPlace === c.id}
                      onChange={() => setSelectedPlace(c.id)}
                    />
                    {c.name} ({c.kind}, {c.district})
                  </label>
                ))}
                <label className="flex items-center gap-2 font-manrope text-[13px] text-white/60 cursor-pointer">
                  <input
                    type="radio"
                    name="place_cand"
                    checked={selectedPlace === null}
                    onChange={() => setSelectedPlace(null)}
                  />
                  {tr(lang, 'none')}
                </label>
              </div>
            )}
          </div>

          {error && <p className="font-manrope text-[13px] text-red-400 mb-4">{error}</p>}

          <button
            type="submit"
            className="w-full bg-[#AFDDFF] hover:bg-[#c8e8ff] text-black font-manrope text-[13px] uppercase tracking-wide py-3.5 transition-colors"
          >
            ✦ {tr(lang, 'submit')}
          </button>
        </form>

        {/* Right: Outbox + Shelters + Guidance */}
        <div className="lg:col-span-5 space-y-6">
          <div className="border border-white/20 p-6 bg-black">
            <div className="flex items-center justify-between mb-4">
              <span className="font-manrope text-[#AFDDFF] text-[13px]">[ DEVICE_OUTBOX ]</span>
              <button
                type="button"
                onClick={syncAll}
                className="border border-white/25 px-3 py-1.5 font-manrope text-[12px] flex items-center gap-1.5 hover:border-[#AFDDFF]"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                {tr(lang, 'sync')}
              </button>
            </div>

            {items.length === 0 ? (
              <p className="font-manrope text-[13px] text-white/50">{tr(lang, 'empty')}</p>
            ) : (
              <div className="space-y-4">
                {items.map((item) => (
                  <div key={item.id} className="border border-white/15 p-4 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="bg-[#AFDDFF] text-black px-2 py-0.5 text-[11px] font-manrope uppercase">
                        {item.state}
                      </span>
                      {item.receipt?.ref && (
                        <span className="font-manrope text-[12px] text-[#AFDDFF]">REF: {item.receipt.ref}</span>
                      )}
                    </div>
                    <p className="font-manrope text-[12px] text-white/60">{tr(lang, item.state)}</p>
                    <p className="font-manrope text-[13px] text-white">{item.payload.text.slice(0, 140)}</p>
                    {statusNotes[item.id] && (
                      <p className="font-manrope text-[12px] text-[#AFDDFF]">{statusNotes[item.id]}</p>
                    )}
                    {item.followUps && item.followUps.length > 0 && (
                      <div className="border-t border-white/10 pt-2">
                        <span className="font-manrope text-[11px] text-white/60 block">Follow-up questions:</span>
                        <ul className="list-disc pl-4 font-manrope text-[12px] text-white/80">
                          {item.followUps.map((q, qi) => (
                            <li key={qi}>{q}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {item.clarifications && item.clarifications.length > 0 && (
                      <div className="border-t border-white/10 pt-2 space-y-2">
                        <span className="font-manrope text-[12px] text-[#AFDDFF]">Control-room clarification:</span>
                        {item.clarifications.map((c) => (
                          <div key={c.id} className="space-y-1">
                            <p className="font-manrope text-[12px]">{c.text}</p>
                            <div className="flex gap-2">
                              <input
                                type="text"
                                placeholder="Reply..."
                                value={replyDrafts[c.id] || ''}
                                onChange={(e) => setReplyDrafts((p) => ({ ...p, [c.id]: e.target.value }))}
                                className="flex-1 bg-black border border-white/20 px-2 py-1 text-[12px]"
                              />
                              <button
                                type="button"
                                onClick={() => replyClarification(item, c.id)}
                                className="border border-[#AFDDFF] px-2 py-1 text-[12px] text-[#AFDDFF]"
                              >
                                {tr(lang, 'reply_btn')}
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}

                    <div className="flex flex-wrap gap-2 pt-2">
                      {item.receipt && (
                        <>
                          <button
                            type="button"
                            onClick={() => checkStatus(item)}
                            className="border border-[#AFDDFF]/60 text-[#AFDDFF] px-2.5 py-1 text-[12px] hover:bg-[#AFDDFF] hover:text-black"
                          >
                            {tr(lang, 'check')}
                          </button>
                          <button
                            type="button"
                            onClick={() => sendUpdate(item, 'safe', 'I am safe / help no longer needed')}
                            className="border border-white/25 px-2.5 py-1 text-[12px] hover:border-[#AFDDFF]"
                          >
                            {tr(lang, 'mark_safe')}
                          </button>
                          <button
                            type="button"
                            onClick={() => exportData(item)}
                            className="border border-white/25 px-2.5 py-1 text-[12px] hover:border-[#AFDDFF]"
                          >
                            {tr(lang, 'export_data')}
                          </button>
                        </>
                      )}
                      <button
                        type="button"
                        onClick={() => deleteReport(item)}
                        className="border border-red-500/50 text-red-400 px-2.5 py-1 text-[12px] hover:bg-red-500/20"
                      >
                        Delete
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="border border-white/20 p-6 bg-black">
            <span className="font-manrope text-[#AFDDFF] text-[13px] block mb-2">[ OPTIONAL_CITIZEN_ACCOUNT ]</span>
            {citizenUser ? (
              <p className="font-manrope text-[12px] text-[#AFDDFF]">Signed in as {citizenUser}</p>
            ) : (
              <div className="space-y-3">
                <p className="font-manrope text-[12px] text-white/60">
                  Reporting never requires an account. Optionally sign in with Google (Firebase) to keep report history across devices.
                </p>
                <button
                  type="button"
                  onClick={async () => {
                    setError('');
                    try {
                      const { idToken } = await signInWithGoogleFirebase();
                      const res = await apiFetch<{ token: string; role: string; username: string }>('/auth/firebase', {
                        method: 'POST',
                        body: JSON.stringify({ id_token: idToken, mode: 'citizen' }),
                      });
                      setAuth(res.token, res.role, res.username);
                      setCitizenUser(res.username);
                    } catch (err) {
                      setError(err instanceof Error ? err.message : 'Firebase sign-in unavailable');
                    }
                  }}
                  className="w-full border border-white/30 bg-white text-black hover:bg-[#AFDDFF] hover:border-[#AFDDFF] px-4 py-2.5 font-manrope text-[13px] font-medium flex items-center justify-center gap-2.5 transition-colors"
                >
                  <svg className="w-4 h-4" viewBox="0 0 24 24" aria-hidden="true">
                    <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
                    <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
                    <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
                    <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
                  </svg>
                  Sign in with Google
                </button>
                {!isFirebaseConfigured() && (
                  <p className="font-manrope text-[11px] text-white/40">
                    Set VITE_FIREBASE_* keys when deploying to enable Google sign-in.
                  </p>
                )}
              </div>
            )}
          </div>

          <div className="border border-white/20 p-6 bg-black">
            <span className="font-manrope text-[#AFDDFF] text-[13px] block mb-3">[ NEARBY_SHELTERS ]</span>
            <p className="font-manrope text-[11px] text-white/50 mb-3">
              Information may be outdated. Capacity and route access are not guaranteed.
            </p>
            <ul className="space-y-2">
              {shelters.map((s) => (
                <li key={s.id} className="font-manrope text-[13px] text-white/80 border-b border-white/10 pb-2">
                  <strong>{s.name}</strong> ({s.type}) · {s.availability}
                </li>
              ))}
            </ul>
          </div>

          <div className="border border-white/20 p-6 bg-black">
            <span className="font-manrope text-[#AFDDFF] text-[13px] block mb-3">[ SAFETY_GUIDANCE ]</span>
            <ul className="space-y-2">
              {guidance.map((g, idx) => (
                <li key={idx} className="font-manrope text-[13px] text-white/80 border-b border-white/10 pb-2">
                  {g.text}{' '}
                  <span className="text-[11px] text-white/40">
                    ({g.source}; reviewed {g.last_reviewed})
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </PageShell>
  );
}
