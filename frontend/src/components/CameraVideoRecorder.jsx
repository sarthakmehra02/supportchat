import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Check, Circle, Loader2, RotateCcw, Square, X } from 'lucide-react';

const MAX_RECORDING_MS = 5700;
const MAX_FILE_BYTES = 25 * 1024 * 1024;

export function CameraVideoRecorder({ onRecorded, onClose }) {
    const cameraRef = useRef(null);
    const streamRef = useRef(null);
    const recorderRef = useRef(null);
    const chunksRef = useRef([]);
    const stopTimerRef = useRef(null);
    const tickTimerRef = useRef(null);
    const previewUrlRef = useRef(null);
    const startedAtRef = useRef(0);
    const mountedRef = useRef(false);

    const [stream, setStream] = useState(null);
    const [captured, setCaptured] = useState(null);
    const [isStarting, setIsStarting] = useState(true);
    const [isRecording, setIsRecording] = useState(false);
    const [elapsedMs, setElapsedMs] = useState(0);
    const [error, setError] = useState('');

    const openCamera = useCallback(async () => {
        setError('');
        setIsStarting(true);
        try {
            if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
                throw new Error('In-page video recording is not supported by this browser. Open the site in a current browser over HTTPS.');
            }

            const cameraStream = await navigator.mediaDevices.getUserMedia({
                audio: false,
                video: {
                    facingMode: { ideal: 'environment' },
                    width: { ideal: 1280, max: 1920 },
                    height: { ideal: 720, max: 1080 },
                    frameRate: { ideal: 24, max: 30 }
                }
            });
            if (!mountedRef.current) {
                cameraStream.getTracks().forEach(track => track.stop());
                return;
            }
            streamRef.current = cameraStream;
            setStream(cameraStream);
        } catch (err) {
            if (!mountedRef.current) return;
            const message = err?.name === 'NotAllowedError'
                ? 'Camera permission was denied. Allow camera access in your browser settings, then try again.'
                : err?.name === 'NotFoundError'
                    ? 'No camera was found on this device.'
                    : (err?.message || 'Could not open the camera. Check browser permission and try again.');
            setError(message);
        } finally {
            if (mountedRef.current) setIsStarting(false);
        }
    }, []);

    useEffect(() => {
        mountedRef.current = true;
        openCamera();
        return () => {
            window.clearTimeout(stopTimerRef.current);
            window.clearInterval(tickTimerRef.current);
            mountedRef.current = false;
            if (recorderRef.current?.state === 'recording') {
                recorderRef.current.onstop = null;
                recorderRef.current.ondataavailable = null;
                recorderRef.current.onerror = null;
                try { recorderRef.current.stop(); } catch (_) {}
            }
            streamRef.current?.getTracks().forEach(track => track.stop());
            if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
        };
    }, [openCamera]);

    useEffect(() => {
        if (cameraRef.current && stream && !captured) {
            cameraRef.current.srcObject = stream;
            cameraRef.current.play().catch(() => {});
        }
    }, [stream, captured]);

    const stopCamera = () => {
        streamRef.current?.getTracks().forEach(track => track.stop());
        streamRef.current = null;
        setStream(null);
    };

    const stopRecording = () => {
        window.clearTimeout(stopTimerRef.current);
        window.clearInterval(tickTimerRef.current);
        const recorder = recorderRef.current;
        if (recorder?.state === 'recording') recorder.stop();
    };

    const startRecording = () => {
        if (!streamRef.current) return;
        setError('');
        setElapsedMs(0);
        chunksRef.current = [];

        try {
            const supportedTypes = [
                'video/mp4;codecs=avc1.42E01E',
                'video/mp4',
                'video/webm;codecs=vp9',
                'video/webm;codecs=vp8',
                'video/webm'
            ];
            const mimeType = supportedTypes.find(type => MediaRecorder.isTypeSupported?.(type));
            const options = { videoBitsPerSecond: 1_500_000 };
            if (mimeType) options.mimeType = mimeType;

            const recorder = new MediaRecorder(streamRef.current, options);
            recorderRef.current = recorder;
            recorder.ondataavailable = event => {
                if (event.data?.size) chunksRef.current.push(event.data);
            };
            recorder.onerror = () => {
                setError('The camera recording failed. Please try again.');
                setIsRecording(false);
                stopCamera();
            };
            recorder.onstop = () => {
                setIsRecording(false);
                stopCamera();
                const blob = new Blob(chunksRef.current, { type: recorder.mimeType || mimeType || 'video/webm' });
                if (blob.size < 1024) {
                    setError('The recording was too short or empty. Record the evidence again.');
                    return;
                }
                if (blob.size > MAX_FILE_BYTES) {
                    setError('This recording exceeds the 25 MB evidence limit. Please record again at a lower resolution.');
                    return;
                }

                const type = blob.type.toLowerCase();
                const extension = type.includes('mp4') ? 'mp4' : type.includes('quicktime') ? 'mov' : 'webm';
                const file = new File([blob], `camera-evidence-${Date.now()}.${extension}`, { type: blob.type });
                const previewUrl = URL.createObjectURL(file);
                if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
                previewUrlRef.current = previewUrl;
                setCaptured({ file, previewUrl });
            };

            recorder.start(200);
            startedAtRef.current = Date.now();
            setIsRecording(true);
            tickTimerRef.current = window.setInterval(() => {
                setElapsedMs(Math.min(Date.now() - startedAtRef.current, 6000));
            }, 100);
            stopTimerRef.current = window.setTimeout(stopRecording, MAX_RECORDING_MS);
        } catch (err) {
            setError(err?.message || 'This browser could not start a camera recording.');
        }
    };

    const retake = async () => {
        if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
        previewUrlRef.current = null;
        setCaptured(null);
        setElapsedMs(0);
        await openCamera();
    };

    const acceptRecording = () => {
        if (!captured) return;
        onRecorded(captured.file);
        onClose();
    };

    const seconds = Math.min(elapsedMs / 1000, 6).toFixed(1);

    return (
        <div className="fixed inset-0 z-[120] flex items-center justify-center bg-black/70 p-3 sm:p-6" role="presentation">
            <section
                role="dialog"
                aria-modal="true"
                aria-labelledby="camera-recorder-title"
                className="w-full max-w-xl overflow-hidden rounded-xl border border-slate-border bg-surface shadow-2xl"
            >
                <header className="flex items-center justify-between border-b border-slate-border px-4 py-3">
                    <div>
                        <h2 id="camera-recorder-title" className="font-semibold text-ink">Record evidence video</h2>
                        <p className="text-xs text-slate">Record in the site, up to 6 seconds.</p>
                    </div>
                    <button type="button" onClick={onClose} aria-label="Close camera" className="rounded p-2 text-slate hover:bg-paper hover:text-ink">
                        <X className="h-4 w-4" />
                    </button>
                </header>

                <div className="space-y-3 p-4">
                    <div className="relative aspect-video overflow-hidden rounded-lg bg-black">
                        {captured ? (
                            <video src={captured.previewUrl} controls playsInline className="h-full w-full object-contain" />
                        ) : (
                            <video ref={cameraRef} autoPlay muted playsInline className="h-full w-full object-contain" />
                        )}
                        {isStarting && !captured && (
                            <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-black/70 text-white">
                                <Loader2 className="h-6 w-6 animate-spin" />
                                <span className="text-sm">Opening camera...</span>
                            </div>
                        )}
                        {isRecording && (
                            <div className="absolute left-3 top-3 flex items-center gap-2 rounded bg-black/70 px-2 py-1 text-xs text-white">
                                <span className="h-2 w-2 animate-pulse rounded-full bg-red-500" />
                                Recording {seconds}s / 6s
                            </div>
                        )}
                    </div>

                    {error && (
                        <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">
                            <p role="alert">{error}</p>
                            {!stream && !captured && !isStarting && (
                                <button type="button" onClick={openCamera} className="rounded border border-red-300 px-2.5 py-1 text-xs font-medium hover:bg-red-100">
                                    Try camera again
                                </button>
                            )}
                        </div>
                    )}
                    {!error && !captured && !isStarting && !stream && (
                        <p className="text-xs text-slate">Allow camera access when your browser asks. Camera access is needed only while recording.</p>
                    )}

                    <div className="flex flex-wrap justify-end gap-2">
                        {captured ? (
                            <>
                                <button type="button" onClick={retake} className="inline-flex items-center gap-2 rounded-md border border-slate-border px-3 py-2 text-sm text-ink hover:bg-paper">
                                    <RotateCcw className="h-4 w-4" /> Retake
                                </button>
                                <button type="button" onClick={acceptRecording} className="inline-flex items-center gap-2 rounded-md bg-verify-teal px-3 py-2 text-sm font-medium text-white hover:bg-verify-teal-hover">
                                    <Check className="h-4 w-4" /> Use this video
                                </button>
                            </>
                        ) : isRecording ? (
                            <button type="button" onClick={stopRecording} className="inline-flex items-center gap-2 rounded-md bg-red-600 px-3 py-2 text-sm font-medium text-white hover:bg-red-700">
                                <Square className="h-4 w-4 fill-current" /> Stop recording
                            </button>
                        ) : (
                            <button type="button" onClick={startRecording} disabled={!stream || isStarting} className="inline-flex items-center gap-2 rounded-md bg-verify-teal px-3 py-2 text-sm font-medium text-white hover:bg-verify-teal-hover disabled:cursor-not-allowed disabled:opacity-50">
                                <span className="relative flex h-4 w-4 items-center justify-center"><Circle className="h-4 w-4" /><span className="absolute h-2 w-2 rounded-full bg-current" /></span>
                                Start recording
                            </button>
                        )}
                    </div>
                </div>
            </section>
        </div>
    );
}
