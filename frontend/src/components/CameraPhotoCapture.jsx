import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Camera, Check, Loader2, RotateCcw, X } from 'lucide-react';

const REQUIRED_PHOTOS = 3;

export function CameraPhotoCapture({ onCaptured, onClose }) {
    const videoRef = useRef(null);
    const streamRef = useRef(null);
    const photosRef = useRef([]);
    const [stream, setStream] = useState(null);
    const [photos, setPhotos] = useState([]);
    const [error, setError] = useState('');
    const [starting, setStarting] = useState(true);

    const stopCamera = useCallback(() => {
        streamRef.current?.getTracks().forEach(track => track.stop());
        streamRef.current = null;
        setStream(null);
    }, []);

    const openCamera = useCallback(async () => {
        setStarting(true);
        setError('');
        try {
            if (!navigator.mediaDevices?.getUserMedia) throw new Error('Camera capture requires a current browser on HTTPS or localhost.');
            const next = await navigator.mediaDevices.getUserMedia({
                audio: false,
                video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280, max: 1920 }, height: { ideal: 720, max: 1080 } }
            });
            streamRef.current = next;
            setStream(next);
        } catch (e) {
            setError(e?.name === 'NotAllowedError' ? 'Allow camera access in your browser settings, then try again.' : e?.message || 'Could not open the camera.');
        } finally {
            setStarting(false);
        }
    }, []);

    useEffect(() => {
        openCamera();
        return () => {
            streamRef.current?.getTracks().forEach(track => track.stop());
            photosRef.current.forEach(photo => URL.revokeObjectURL(photo.url));
        };
    }, [openCamera]);

    useEffect(() => {
        if (videoRef.current && stream) {
            videoRef.current.srcObject = stream;
            videoRef.current.play().catch(() => {});
        }
    }, [stream]);

    const capture = () => {
        const video = videoRef.current;
        if (!video || !video.videoWidth || photos.length >= REQUIRED_PHOTOS) return;
        const canvas = document.createElement('canvas');
        const scale = Math.min(1, 1280 / video.videoWidth);
        canvas.width = Math.round(video.videoWidth * scale);
        canvas.height = Math.round(video.videoHeight * scale);
        canvas.getContext('2d', { alpha: false }).drawImage(video, 0, 0, canvas.width, canvas.height);
        canvas.toBlob(blob => {
            if (!blob) return setError('Could not capture that photo. Please try again.');
            const file = new File([blob], `claim-photo-${photos.length + 1}.jpg`, { type: 'image/jpeg' });
            if (file.size > 8 * 1024 * 1024) return setError('That photo is too large. Retake it closer to the product.');
            setPhotos(current => {
                const updated = [...current, { file, url: URL.createObjectURL(file) }];
                photosRef.current = updated;
                return updated;
            });
            setError('');
        }, 'image/jpeg', 0.88);
    };

    const retakeLast = () => setPhotos(current => {
        const last = current[current.length - 1];
        if (last) URL.revokeObjectURL(last.url);
        const updated = current.slice(0, -1);
        photosRef.current = updated;
        return updated;
    });

    const finish = () => {
        if (photos.length !== REQUIRED_PHOTOS) return;
        const files = photos.map(photo => photo.file);
        photosRef.current = [];
        stopCamera();
        onCaptured(files);
        onClose();
    };

    return <div className="fixed inset-0 z-[120] flex items-center justify-center bg-black/70 p-3 sm:p-6">
        <section role="dialog" aria-modal="true" aria-labelledby="photo-capture-title" className="w-full max-w-2xl overflow-hidden rounded-xl border border-slate-border bg-surface shadow-2xl">
            <header className="flex items-center justify-between border-b border-slate-border px-4 py-3">
                <div><h2 id="photo-capture-title" className="font-semibold text-ink">Capture 3 evidence photos</h2><p className="text-xs text-slate">Use the camera in this page. Follow the claim’s photo instructions.</p></div>
                <button type="button" onClick={onClose} aria-label="Close camera" className="rounded p-2 text-slate hover:bg-paper"><X className="h-4 w-4" /></button>
            </header>
            <div className="space-y-3 p-4">
                <div className="relative aspect-video overflow-hidden rounded-lg bg-black">
                    <video ref={videoRef} autoPlay muted playsInline className="h-full w-full object-contain" />
                    {starting && <div className="absolute inset-0 flex items-center justify-center gap-2 bg-black/70 text-white"><Loader2 className="h-5 w-5 animate-spin" />Opening camera…</div>}
                </div>
                <div className="flex items-center justify-between gap-3">
                    <span className="text-sm text-slate">Photo {Math.min(photos.length + 1, REQUIRED_PHOTOS)} of {REQUIRED_PHOTOS}</span>
                    <div className="flex gap-2">
                        {photos.length > 0 && <button type="button" onClick={retakeLast} className="inline-flex items-center gap-1 rounded border border-slate-border px-3 py-2 text-sm"><RotateCcw className="h-4 w-4" /> Retake last</button>}
                        {photos.length < REQUIRED_PHOTOS && <button type="button" onClick={capture} disabled={!stream || starting} className="inline-flex items-center gap-1 rounded bg-verify-teal px-3 py-2 text-sm text-white disabled:opacity-50"><Camera className="h-4 w-4" /> Take photo</button>}
                        {photos.length === REQUIRED_PHOTOS && <button type="button" onClick={finish} className="inline-flex items-center gap-1 rounded bg-verify-teal px-3 py-2 text-sm text-white"><Check className="h-4 w-4" /> Use 3 photos</button>}
                    </div>
                </div>
                {error && <p role="alert" className="rounded border border-red-200 bg-red-50 p-2 text-sm text-red-700">{error} {!stream && !starting && <button type="button" onClick={openCamera} className="underline">Try again</button>}</p>}
                {photos.length > 0 && <div className="grid grid-cols-3 gap-2">{photos.map((photo, index) => <img key={photo.url} src={photo.url} alt={`Captured evidence photo ${index + 1}`} className="aspect-video w-full rounded border border-slate-border object-cover" />)}</div>}
            </div>
        </section>
    </div>;
}
