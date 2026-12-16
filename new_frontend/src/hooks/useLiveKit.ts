import { useState, useCallback, useRef, useEffect } from "react";
import { Track, type Room } from "livekit-client";
import {
  createRoom,
  connectRoom,
  fetchToken,
  onDataChannel,
  onRoomDisconnect,
  onRoomReconnecting,
  onRoomReconnected,
  onTrackSubscribed,
  onTrackUnsubscribed,
  type DataChannelPayload,
} from "../services/livekitService";
import type { ConnectionStatus } from "../types/state";

export interface LiveKitState {
  room: Room | null;
  connectionStatus: ConnectionStatus;
  error: string | null;
  connect: (language?: string) => Promise<void>;
  disconnect: () => Promise<void>;
  setMicEnabled: (enabled: boolean) => Promise<void>;
  clearError: () => void;
  isMicEnabled: boolean;
  localAudioTrack: MediaStreamTrack | null;
}

export function useLiveKit(
  onDataEvent: (event: DataChannelPayload) => void,
): LiveKitState {
  const [room, setRoom] = useState<Room | null>(null);
  const [connectionStatus, setConnectionStatus] = useState<ConnectionStatus>("disconnected");
  const [error, setError] = useState<string | null>(null);
  const [isMicEnabled, setIsMicEnabled] = useState(false);
  const [localAudioTrack, setLocalAudioTrack] = useState<MediaStreamTrack | null>(null);

  const roomRef = useRef<Room | null>(null);
  const cleanupFnsRef = useRef<Array<() => void>>([]);
  const onDataEventRef = useRef(onDataEvent);
  onDataEventRef.current = onDataEvent;

  // FIX 1: Tracks whether this hook instance has been unmounted (StrictMode double-invoke guard)
  const destroyedRef = useRef(false);

  // FIX 2: Prevents two concurrent connect() calls from both proceeding
  const connectingRef = useRef(false);

  // FIX 3: Tracks all injected <audio> elements so we can remove them on disconnect
  const audioElementsRef = useRef<HTMLAudioElement[]>([]);

  const clearCleanups = useCallback(() => {
    for (const fn of cleanupFnsRef.current) fn();
    cleanupFnsRef.current = [];
  }, []);

  const removeAudioElements = useCallback(() => {
    for (const el of audioElementsRef.current) {
      el.pause();
      el.srcObject = null;
      el.remove();
    }
    audioElementsRef.current = [];
  }, []);

  const refreshLocalTrack = useCallback((r: Room) => {
    try {
      const pub = r.localParticipant.getTrackPublication(Track.Source.Microphone);
      const track = pub?.track?.mediaStreamTrack ?? null;
      setLocalAudioTrack(track);
    } catch {
      setLocalAudioTrack(null);
    }
  }, []);

  const connect = useCallback(async (language: string = "en") => {
    // FIX 2: Hard-stop if already connected or mid-connection
    if (roomRef.current?.state === "connected") return;
    if (connectingRef.current) return;

    connectingRef.current = true;
    destroyedRef.current = false;
    setError(null);
    setConnectionStatus("connecting");

    try {
      const token = await fetchToken(language);

      // FIX 1: If StrictMode unmounted us between fetchToken and here, bail out
      if (destroyedRef.current) {
        connectingRef.current = false;
        return;
      }

      const r = createRoom();
      roomRef.current = r;
      console.log("REGISTERING DATA CHANNEL LISTENER");

      cleanupFnsRef.current.push(
        onDataChannel(r, (ev) => onDataEventRef.current(ev)),
      );

      cleanupFnsRef.current.push(
        onRoomDisconnect(r, () => {
          removeAudioElements();
          setConnectionStatus("disconnected");
          setIsMicEnabled(false);
          setLocalAudioTrack(null);
        }),
      );

      cleanupFnsRef.current.push(
        onRoomReconnecting(r, () => setConnectionStatus("reconnecting")),
      );

      cleanupFnsRef.current.push(
        onRoomReconnected(r, () => {
          setConnectionStatus("connected");
          refreshLocalTrack(r);
        }),
      );

      // FIX 3: Track injected audio elements so they can be cleaned up
      cleanupFnsRef.current.push(
        onTrackSubscribed(r, (track) => {
          if (track.kind === Track.Kind.Audio) {
            const element = track.attach() as HTMLAudioElement;
            element.autoplay = true;
            document.body.appendChild(element);
            audioElementsRef.current.push(element);
            element.play().catch(console.error);
          }
        }),
      );

      cleanupFnsRef.current.push(
        onTrackUnsubscribed(r, (mediaStreamTrack) => {
          const index = audioElementsRef.current.findIndex((el) => {
            const stream = el.srcObject as MediaStream | null;
            return stream?.getAudioTracks().some((t) => t.id === mediaStreamTrack.id) ?? false;
          });
          if (index !== -1) {
            const el = audioElementsRef.current[index]!;
            el.pause();
            el.srcObject = null;
            el.remove();
            audioElementsRef.current.splice(index, 1);
          }
        }),
      );

      await connectRoom(r, token);

      // FIX 1: StrictMode may have called cleanup between connectRoom and here
      if (destroyedRef.current) {
        clearCleanups();
        removeAudioElements();
        await r.disconnect();
        roomRef.current = null;
        connectingRef.current = false;
        return;
      }

      setRoom(r);
      setConnectionStatus("connected");
    } catch (err) {
      clearCleanups();
      removeAudioElements();
      const message = err instanceof Error ? err.message : "Failed to connect";
      setError(message);
      setConnectionStatus("disconnected");
      roomRef.current = null;
      throw err;
    } finally {
      connectingRef.current = false;
    }
  }, [refreshLocalTrack, clearCleanups, removeAudioElements]);

  const disconnect = useCallback(async () => {
    clearCleanups();
    removeAudioElements();
    const r = roomRef.current;
    if (r) {
      if (r.state === "connected") await r.disconnect();
      roomRef.current = null;
    }
    setRoom(null);
    setConnectionStatus("disconnected");
    setIsMicEnabled(false);
    setLocalAudioTrack(null);
    setError(null);
  }, [clearCleanups, removeAudioElements]);

  const setMicEnabled = useCallback(async (enabled: boolean) => {
    const r = roomRef.current;
    if (!r) return;
    try {
      await r.localParticipant.setMicrophoneEnabled(enabled);
      setIsMicEnabled(enabled);
      if (enabled) refreshLocalTrack(r);
      else setLocalAudioTrack(null);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to toggle microphone";
      setError(message);
      throw err;
    }
  }, [refreshLocalTrack]);

  const clearError = useCallback(() => {
    setError(null);
  }, []);

  // FIX 1: On unmount (including StrictMode's fake unmount), destroy everything
  useEffect(() => {
    return () => {
      destroyedRef.current = true;
      clearCleanups();
      removeAudioElements();
      const r = roomRef.current;
      if (r && r.state === "connected") {
        r.disconnect().catch(() => {});
      }
      roomRef.current = null;
    };
  }, [clearCleanups, removeAudioElements]);

  return {
    room,
    connectionStatus,
    error,
    connect,
    disconnect,
    setMicEnabled,
    clearError,
    isMicEnabled,
    localAudioTrack,
  };
}