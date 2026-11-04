import React, { useState } from 'react';
import { Camera, Film, Loader2, ShieldCheck, Trash2, Video, AlertCircle } from 'lucide-react';
import { CameraVideoRecorder } from './CameraVideoRecorder';
import { CameraPhotoCapture } from './CameraPhotoCapture';

export const ImageUploader = ({ onUploadPhotos, onUploadVideos, isProcessing, processingStatus, processingStep, processingProgress = 0 }) => {
    const [videos, setVideos] = useState([]);
    const [photos, setPhotos] = useState([]);
    const [error, setError] = useState('');
    const [showVideoCamera, setShowVideoCamera] = useState(false);
    const [showPhotoCamera, setShowPhotoCamera] = useState(false);

    const addVideo = (file) => {
        if (!file) return;
        const url = URL.createObjectURL(file);
        const video = document.createElement('video');
        video.preload = 'metadata';
        video.onloadedmetadata = () => {
            const duration = video.duration || 0;
            if (duration > 6.08 || file.size > 25 * 1024 * 1024) {
                URL.revokeObjectURL(url);
                setError(duration > 6.08 ? 'Video must be 6 seconds or less. Retake it.' : 'Video is too large (25 MB maximum). Retake at a lower resolution.');
                return;
            }
            setVideos(current => [...current, { file, url, duration: duration.toFixed(1) }]);
            setError('');
        };
        video.onerror = () => { URL.revokeObjectURL(url); setError('The browser could not preview the camera recording. Please record it again.'); };
        video.src = url;
    };

    const addPhotos = files => {
        setPhotos(files.map(file => ({ file, url: URL.createObjectURL(file) })));
        setError('');
    };

    const clearEvidence = () => {
        [...videos, ...photos].forEach(item => URL.revokeObjectURL(item.url));
        setVideos([]);
        setPhotos([]);
        setError('');
    };

    const submit = () => {
        if (videos.length && onUploadVideos) onUploadVideos(videos.map(item => item.file));
        else if (photos.length === 3 && onUploadPhotos) onUploadPhotos(photos.map(item => item.file));
    };

    return <div className="space-y-3">
        <div className="flex items-start gap-2.5 rounded-md border border-verify-teal-border bg-verify-teal-light/60 px-3.5 py-2.5 text-xs text-verify-teal">
            <Film className="mt-0.5 h-4 w-4 shrink-0" />
            <div className="leading-relaxed"><p className="font-semibold text-ink">Capture evidence with your camera in this page.</p><p className="mt-0.5 text-[11px] text-slate">Record a clip up to 6 seconds, or take exactly 3 photos. Follow the claim’s specific evidence instructions.</p></div>
        </div>
        {error && <div role="alert" className="flex items-start gap-2 rounded-md border border-red-200 bg-red-50 p-3 text-xs text-red-700"><AlertCircle className="h-4 w-4 shrink-0" />{error}</div>}
        {isProcessing ? <div className="space-y-3 rounded-md border border-verify-teal bg-verify-teal-light/40 p-6 text-center"><Loader2 className="mx-auto h-7 w-7 animate-spin text-verify-teal" /><p className="text-sm font-semibold text-ink">{processingStatus || 'Analyzing evidence'}</p><p className="text-xs text-slate">{processingStep || 'Checking the captured evidence and product identity…'}</p>{processingProgress > 0 && <div className="mx-auto h-1.5 max-w-xs overflow-hidden rounded bg-paper"><div className="h-full bg-verify-teal" style={{ width: `${processingProgress}%` }} /></div>}</div> : <div className="flex flex-wrap justify-center gap-3 rounded-md border border-dashed border-slate-border bg-paper p-4">
            <button type="button" onClick={() => setShowVideoCamera(true)} disabled={photos.length > 0 || videos.length >= 3} className="inline-flex items-center gap-2 rounded-md bg-verify-teal px-3.5 py-2 text-xs font-medium text-white disabled:opacity-50"><Video className="h-4 w-4" />Record Video (≤6s)</button>
            <button type="button" onClick={() => setShowPhotoCamera(true)} disabled={videos.length > 0} className="inline-flex items-center gap-2 rounded-md border border-slate-border bg-surface px-3.5 py-2 text-xs font-medium text-ink disabled:opacity-50"><Camera className="h-4 w-4" />Capture 3 Photos</button>
            <p className="w-full text-center text-[11px] text-slate">File selection is disabled. Camera access requires permission and HTTPS or localhost.</p>
        </div>}

        {photos.length > 0 && !isProcessing && <div className="grid grid-cols-3 gap-2">{photos.map((photo, index) => <div key={photo.url} className="relative"><img src={photo.url} alt={`Evidence photo ${index + 1}`} className="aspect-video w-full rounded border border-slate-border object-cover"/><span className="absolute bottom-1 left-1 rounded bg-black/70 px-1.5 py-0.5 text-[10px] text-white">Photo {index + 1}</span></div>)}</div>}
        {videos.length > 0 && !isProcessing && <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">{videos.map((item, index) => <div key={item.url} className="rounded border border-slate-border bg-surface p-2"><video src={item.url} controls playsInline className="h-28 w-full rounded bg-black object-contain"/><p className="mt-1 text-xs text-slate">Camera clip · {item.duration}s</p><button type="button" onClick={() => { URL.revokeObjectURL(item.url); setVideos(current => current.filter((_, i) => i !== index)); }} className="mt-1 inline-flex items-center gap-1 text-xs text-red-700"><Trash2 className="h-3 w-3"/>Remove</button></div>)}</div>}

        {!isProcessing && (photos.length > 0 || videos.length > 0) && <div className="flex justify-end gap-2"><button type="button" onClick={clearEvidence} className="px-3 py-2 text-xs text-slate">Clear</button><button type="button" onClick={submit} disabled={videos.length === 0 && photos.length !== 3} className="inline-flex items-center gap-2 rounded-md bg-verify-teal px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"><ShieldCheck className="h-4 w-4"/>{videos.length ? `Verify ${videos.length} Video${videos.length > 1 ? 's' : ''}` : 'Verify 3 Photos'}</button></div>}

        {showVideoCamera && <CameraVideoRecorder onRecorded={addVideo} onClose={() => setShowVideoCamera(false)} />}
        {showPhotoCamera && <CameraPhotoCapture onCaptured={addPhotos} onClose={() => setShowPhotoCamera(false)} />}
    </div>;
};
