import { useCallback, useEffect, useRef, useState } from "react";
import { Call, type CallState } from "@guava-ai/guava-sdk/webrtc";
import type { Phase, Prompt, Results, Utterance } from "./types";

export interface CoachState {
  phase: Phase;
  round: number;
  topics: Prompt[];
  prompt: Prompt | null;
  /** true while the coach is delivering its start line — mic is closed, clock not running */
  waitingForClock: boolean;
  followup: string | null;
  speakingSeconds: number;
  timerStartedAt: number | null; // ms epoch
  timerEnded: boolean;
  interruptions: number;
  utterances: Utterance[];
  results: Results | null;
  error: string | null;
  micStream: MediaStream | null;
  remoteStream: MediaStream | null;
}

const initial: CoachState = {
  phase: "idle",
  round: 1,
  topics: [],
  prompt: null,
  waitingForClock: false,
  followup: null,
  speakingSeconds: 120,
  timerStartedAt: null,
  timerEnded: false,
  interruptions: 0,
  utterances: [],
  results: null,
  error: null,
  micStream: null,
  remoteStream: null,
};

export function useCoachCall(webrtcCode: string | null, userId: string) {
  const [state, setState] = useState<CoachState>(initial);
  const callRef = useRef<Call | null>(null);
  const micRef = useRef<MediaStream | null>(null);
  const callIdRef = useRef<string | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  /** Record the mic during the speaking phase so the backend can run a filler-preserving STT. */
  const startRecording = () => {
    const mic = micRef.current;
    if (!mic || recorderRef.current) return;
    const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find((m) => MediaRecorder.isTypeSupported(m));
    const rec = new MediaRecorder(mic, mime ? { mimeType: mime } : undefined);
    chunksRef.current = [];
    rec.ondataavailable = (e) => { if (e.data.size > 0) chunksRef.current.push(e.data); };
    rec.onstop = async () => {
      const blob = new Blob(chunksRef.current, { type: rec.mimeType || "audio/webm" });
      recorderRef.current = null;
      if (!callIdRef.current || blob.size === 0) return;
      try {
        await fetch(`/api/audio/${encodeURIComponent(callIdRef.current)}`, {
          method: "POST",
          headers: { "Content-Type": blob.type },
          body: blob,
        });
      } catch (e) {
        console.warn("audio upload failed", e);
      }
    };
    rec.start(1000);
    recorderRef.current = rec;
  };

  const stopRecording = () => {
    const rec = recorderRef.current;
    if (rec && rec.state !== "inactive") rec.stop();
  };
  const pauseRecording = () => {
    const rec = recorderRef.current;
    if (rec && rec.state === "recording") rec.pause();
  };
  const resumeRecording = () => {
    const rec = recorderRef.current;
    if (rec && rec.state === "paused") rec.resume();
  };

  /** Mic/coach gating. The user's mic is open only while the clock runs; the coach is muted while it runs. */
  const gate = (mode: "coach-talking" | "user-talking" | "both-open" | "closed") => {
    const call = callRef.current;
    if (!call) return;
    call.setMicrophoneMuted(mode === "coach-talking" || mode === "closed");
    call.setRemoteMuted(mode === "user-talking");
  };

  const patch = (p: Partial<CoachState>) => setState((s) => ({ ...s, ...p }));

  const handleMessage = useCallback((payload: Record<string, unknown>) => {
    const type = payload.type as string;
    switch (type) {
      case "phase": {
        const next = payload.phase as Phase;
        if (next === "briefing") gate("both-open");
        if (next === "speaking") { gate("coach-talking"); pauseRecording(); }   // start line first; clock not yet running
        if (next === "thinking") { gate("closed"); pauseRecording(); }
        if (next === "reviewing") { gate("coach-talking"); stopRecording(); }
        if (next === "narrating" || next === "ended") gate("coach-talking");
        patch({ phase: next, round: Number(payload.round) || 1, waitingForClock: next === "speaking" });
        break;
      }
      case "topics":
        patch({ topics: payload.topics as Prompt[] });
        break;
      case "followup":
        patch({ followup: String(payload.question) });
        break;
      case "interruption":
        patch({ interruptions: Number(payload.count) || 0 });
        break;
      case "prompt":
        patch({ prompt: payload as unknown as Prompt });
        break;
      case "config":
        callIdRef.current = String(payload.call_id ?? "") || null;
        patch({ speakingSeconds: Number(payload.round1_seconds) || 120 });
        break;
      case "timer":
        // The coach has said the start line: open the mic, mute the coach, record.
        gate("user-talking");
        if (recorderRef.current) resumeRecording(); else startRecording();
        patch({
          round: Number(payload.round) || 1,
          timerStartedAt: Number(payload.started_at_ms) || Date.now(),
          speakingSeconds: Number(payload.seconds) || 120,
          timerEnded: false,
          waitingForClock: false,
        });
        break;
      case "timer_end":
        // Deadline: let the coach be heard again; close the mic after a short grace so they can land the sentence.
        callRef.current?.setRemoteMuted(false);
        setTimeout(() => { callRef.current?.setMicrophoneMuted(true); pauseRecording(); }, 3000);
        patch({ timerEnded: true });
        break;
      case "transcript": {
        const u: Utterance = { id: String(payload.id), text: String(payload.text), start_s: Number(payload.start_s), round: Number(payload.round) || 1 };
        setState((s) => {
          const idx = s.utterances.findIndex((x) => x.id === u.id);
          const next = idx >= 0 ? s.utterances.map((x, i) => (i === idx ? u : x)) : [...s.utterances, u];
          return { ...s, utterances: next };
        });
        break;
      }
      case "results":
        patch({ results: payload as unknown as Results });
        break;
      default:
        console.debug("unhandled message", payload);
    }
  }, []);

  const start = useCallback(async () => {
    if (!webrtcCode) {
      patch({ error: "The backend isn't running (no WebRTC code). Start it with `uv run main.py`." });
      return;
    }
    setState({ ...initial, phase: "connecting" });
    try {
      // We own the mic so the waveform can read it; the SDK clones the track for the call.
      const mic = await navigator.mediaDevices.getUserMedia({ audio: true });
      micRef.current = mic;
      patch({ micStream: mic });

      const call = new Call({
        webrtcCode,
        customPayload: { userId },
        audioTrack: mic.getAudioTracks()[0],
        connectingTone: "disabled",
      });
      callRef.current = call;
      call.onMessage(handleMessage);
      call.onRemoteStream((stream) => patch({ remoteStream: stream }));
      call.onStateChange((cs: CallState) => {
        if (cs === "ended") {
          stopRecording();
          patch({ phase: "ended" });
          mic.getTracks().forEach((t) => t.stop());
          micRef.current = null;
          if (call.error) patch({ error: call.error.message });
        }
      });
      await call.start();
    } catch (e) {
      patch({ phase: "idle", error: e instanceof Error ? e.message : String(e) });
      micRef.current?.getTracks().forEach((t) => t.stop());
    }
  }, [webrtcCode, userId, handleMessage]);

  const send = useCallback((type: string, extra: Record<string, unknown> = {}) => {
    callRef.current?.sendMessage({ type, ...extra });
  }, []);

  const hangup = useCallback(async () => {
    await callRef.current?.hangup();
  }, []);

  const reset = useCallback(() => setState(initial), []);

  useEffect(() => () => { micRef.current?.getTracks().forEach((t) => t.stop()); }, []);

  return { state, start, send, hangup, reset };
}
