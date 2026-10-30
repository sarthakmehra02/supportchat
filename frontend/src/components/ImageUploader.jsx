import React, { useState, useEffect, useRef } from 'react';
import {
    UploadCloud, CheckCircle, Loader2, Video, Image as ImageIcon,
    Trash2, AlertCircle, Play, Film, ShieldCheck
} from 'lucide-react';

export const ImageUploader = ({
    onUpload,
    onUploadVideos,
    isProcessing,
    processingStatus,
    processingStep,
    processingProgress = 0
}) => {
    const [dragOver, setDragOver] = useState(false);
    const [selectedImage, setSelectedImage] = useState(null);
    const [selectedVideos, setSelectedVideos] = useState([]);
    const [errorMsg, setErrorMsg] = useState('');
    const [validatingVideo, setValidatingVideo] = useState(false);

    const imageInputRef = useRef(null);
    const videoInputRef = useRef(null);
    const uploaderEndRef = useRef(null);

    useEffect(() => {
        if (selectedVideos.length > 0 || selectedImage) {
            uploaderEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
    }, [selectedVideos.length, selectedImage]);

    // Read video duration using standard HTML5 Video element
    const probeVideoMetadata = (file) => {
        return new Promise((resolve) => {
            const tempVideo = document.createElement('video');
            tempVideo.preload = 'metadata';
            const objectUrl = URL.createObjectURL(file);

            tempVideo.onloadedmetadata = () => {
                const dur = tempVideo.duration || 0;
                resolve({ duration: dur, error: null });
            };

            tempVideo.onerror = () => {
                resolve({ duration: 0, error: 'Could not inspect video format. Ensure file is MP4 or QuickTime MOV.' });
            };

            tempVideo.src = objectUrl;
        });
    };

    // Handle single image selection (Preserves existing image-upload behavior)
    const handleImageSelect = (file) => {
        if (!file) return;
        setErrorMsg('');
        const url = URL.createObjectURL(file);
        setSelectedImage({ file, previewUrl: url, name: file.name, size: (file.size / (1024 * 1024)).toFixed(2) });
    };

    // Handle adding multiple videos without overwriting previously selected ones
    const handleVideosSelect = async (fileList) => {
        if (!fileList || fileList.length === 0) return;
        setErrorMsg('');
        setValidatingVideo(true);

        const newFiles = Array.from(fileList);
        const updatedList = [...selectedVideos];

        for (const file of newFiles) {
            // Check video limit (max 3 videos)
            if (updatedList.length >= 3) {
                setErrorMsg('Maximum 3 videos permitted per claim. You can remove an existing video to add another.');
                break;
            }

            // Probe duration
            const meta = await probeVideoMetadata(file);
            const duration = meta.duration;

            // Reject videos > 5s with clear validation message (Do not silently trim!)
            if (duration > 6.08) {
                setErrorMsg(`Video "${file.name}" is ${duration.toFixed(1)}s long. Videos must be 6 seconds or less.`);
                continue;
            }

            if (file.size > 25 * 1024 * 1024) {
                setErrorMsg(`Video "${file.name}" is too large. Maximum size is 25MB per video.`);
                continue;
            }

            const videoUrl = URL.createObjectURL(file);
            updatedList.push({
                file,
                previewUrl: videoUrl,
                name: file.name,
                duration: Number(duration.toFixed(1)),
                sizeMb: (file.size / (1024 * 1024)).toFixed(1),
                status: 'Ready to submit'
            });
        }

        // Check total claim duration limit (max 18s)
        const totalDur = updatedList.reduce((sum, v) => sum + v.duration, 0);
        if (totalDur > 18.15) {
            setErrorMsg(`Total video duration (${totalDur.toFixed(1)}s) exceeds the 18-second claim limit. Please remove a video.`);
        }

        setSelectedVideos(updatedList);
        setValidatingVideo(false);
    };

    // Remove individual video
    const handleRemoveVideo = (indexToRemove) => {
        const item = selectedVideos[indexToRemove];
        if (item?.previewUrl) URL.revokeObjectURL(item.previewUrl);
        const updated = selectedVideos.filter((_, idx) => idx !== indexToRemove);
        setSelectedVideos(updated);
        setErrorMsg('');
    };

    // Remove selected image
    const handleRemoveImage = () => {
        if (selectedImage?.previewUrl) URL.revokeObjectURL(selectedImage.previewUrl);
        setSelectedImage(null);
        setErrorMsg('');
    };

    // Drag and drop handler
    const handleDrop = async (e) => {
        e.preventDefault();
        setDragOver(false);
        if (!e.dataTransfer.files) return;

        const files = Array.from(e.dataTransfer.files);
        const videoFiles = files.filter(f => f.type.startsWith('video/') || f.name.match(/\.(mp4|mov)$/i));
        const imageFiles = files.filter(f => f.type.startsWith('image/'));

        if (videoFiles.length > 0) {
            await handleVideosSelect(videoFiles);
        } else if (imageFiles.length > 0) {
            handleImageSelect(imageFiles[0]);
        } else {
            setErrorMsg('Unsupported file format. Please upload JPEG, PNG, MP4, or MOV files.');
        }
    };

    // Submission trigger
    const handleSubmit = () => {
        if (selectedVideos.length > 0 && onUploadVideos) {
            const files = selectedVideos.map(v => v.file);
            onUploadVideos(files);
        } else if (selectedImage && onUpload) {
            onUpload(selectedImage.file);
        }
    };

    return (
        <div className="space-y-3">
            {/* Informative Guidance Banner */}
            <div className="bg-verify-teal-light/60 border border-verify-teal-border rounded-md px-3.5 py-2.5 flex items-start gap-2.5 text-xs text-verify-teal">
                <Film className="w-4 h-4 shrink-0 mt-0.5 text-verify-teal" />
                <div className="leading-relaxed">
                    <p className="font-semibold text-ink">Upload videos up to 6 seconds each (max 18s total across 3 videos).</p>
                    <p className="text-slate text-[11px] mt-0.5">
                        You can upload multiple videos (up to 3, max 25MB each) to show different product angles, or attach a clear defect photo.
                    </p>
                </div>
            </div>

            {/* Error Message Box */}
            {errorMsg && (
                <div className="bg-red-50 border border-red-200 rounded-md p-3 flex items-start gap-2 text-xs text-red-700 animate-in fade-in">
                    <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-red-600" />
                    <div className="flex-1">{errorMsg}</div>
                    <button
                        onClick={() => setErrorMsg('')}
                        className="text-red-400 hover:text-red-700 font-bold ml-1 text-xs"
                    >
                        ✕
                    </button>
                </div>
            )}

            {/* Processing Indicator */}
            {isProcessing ? (
                <div className="border border-verify-teal bg-verify-teal-light/40 rounded-md p-6 text-center space-y-3">
                    <div className="flex flex-col items-center justify-center gap-2">
                        <Loader2 className="w-7 h-7 animate-spin text-verify-teal" />
                        <div>
                            <p className="text-sm font-semibold text-ink">
                                {processingStatus ? `Processing: ${processingStatus}` : 'Analyzing Evidence'}
                            </p>
                            <p className="text-xs text-slate mt-1 max-w-md mx-auto">
                                {processingStep || 'Inspecting video frames, verifying product identity, and auditing authenticity...'}
                            </p>
                        </div>
                    </div>

                    {/* Progress Bar */}
                    {processingProgress > 0 && (
                        <div className="max-w-xs mx-auto space-y-1">
                            <div className="w-full h-1.5 bg-paper rounded-full overflow-hidden border border-slate-border">
                                <div
                                    className="h-full bg-verify-teal transition-all duration-300"
                                    style={{ width: `${processingProgress}%` }}
                                />
                            </div>
                            <div className="text-[10px] font-mono text-slate text-right">
                                {processingProgress}% Complete
                            </div>
                        </div>
                    )}
                </div>
            ) : (
                /* Interactive Upload Area */
                <div
                    onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
                    onDragLeave={() => setDragOver(false)}
                    onDrop={handleDrop}
                    className={`border border-dashed rounded-md p-4 transition-all ${
                        dragOver
                            ? 'border-verify-teal bg-verify-teal-light'
                            : 'border-slate-border bg-paper hover:border-slate'
                    }`}
                >
                    {/* Action Buttons to Choose Media */}
                    <div className="flex flex-wrap items-center justify-center gap-3 py-2">
                        <button
                            type="button"
                            onClick={() => videoInputRef.current?.click()}
                            disabled={selectedVideos.length >= 3 || validatingVideo}
                            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md bg-verify-teal text-white text-xs font-medium hover:bg-verify-teal-hover transition-colors disabled:opacity-50 disabled:cursor-not-allowed shadow-sm"
                        >
                            <Video className="w-4 h-4" />
                            <span>Upload Video (≤6s)</span>
                        </button>

                        <button
                            type="button"
                            onClick={() => imageInputRef.current?.click()}
                            disabled={selectedVideos.length > 0}
                            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md bg-surface text-ink border border-slate-border text-xs font-medium hover:bg-slate-hover transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
                        >
                            <ImageIcon className="w-4 h-4 text-slate" />
                            <span>Upload Photo</span>
                        </button>

                        <input
                            ref={videoInputRef}
                            type="file"
                            accept="video/mp4,video/quicktime,video/*"
                            multiple
                            className="hidden"
                            onChange={(e) => {
                                if (e.target.files) handleVideosSelect(e.target.files);
                                e.target.value = '';
                            }}
                        />

                        <input
                            ref={imageInputRef}
                            type="file"
                            accept="image/jpeg,image/png,image/webp,image/*"
                            className="hidden"
                            onChange={(e) => {
                                if (e.target.files && e.target.files[0]) handleImageSelect(e.target.files[0]);
                                e.target.value = '';
                            }}
                        />
                    </div>

                    <p className="text-center text-[11px] text-slate mt-1">
                        Drag and drop MP4 / MOV videos (up to 6s each, 18s max total) or JPEG / PNG images
                    </p>

                    {validatingVideo && (
                        <div className="flex items-center justify-center gap-1.5 text-xs text-verify-teal mt-2">
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                            <span>Inspecting video duration...</span>
                        </div>
                    )}
                </div>
            )}

            {/* Selected Image Preview */}
            {selectedImage && !isProcessing && (
                <div className="bg-surface border border-slate-border rounded-md p-3 flex items-center justify-between gap-3">
                    <div className="flex items-center gap-3 min-w-0">
                        <img
                            src={selectedImage.previewUrl}
                            alt="Selected"
                            className="w-16 h-14 object-cover rounded border border-slate-border shrink-0"
                        />
                        <div className="min-w-0">
                            <div className="text-xs font-medium text-ink truncate">{selectedImage.name}</div>
                            <div className="text-[11px] font-mono text-slate mt-0.5">{selectedImage.size} MB • Photo Evidence</div>
                        </div>
                    </div>
                    <button
                        type="button"
                        onClick={handleRemoveImage}
                        className="p-1.5 rounded text-slate hover:text-red-600 hover:bg-red-50 transition-colors"
                        title="Remove photo"
                    >
                        <Trash2 className="w-4 h-4" />
                    </button>
                </div>
            )}

            {/* Selected Videos List */}
            {selectedVideos.length > 0 && !isProcessing && (
                <div className="space-y-2">
                    <div className="flex items-center justify-between text-xs text-slate px-1">
                        <span className="font-medium text-ink">
                            Selected Videos ({selectedVideos.length}/3)
                        </span>
                        <span className="font-mono text-[11px]">
                            Total Duration: {selectedVideos.reduce((sum, v) => sum + v.duration, 0).toFixed(1)}s / 18s
                        </span>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2.5 max-h-64 overflow-y-auto custom-scrollbar p-1">
                        {selectedVideos.map((video, idx) => (
                            <div
                                key={idx}
                                className="bg-surface border border-slate-border rounded-md p-2.5 flex flex-col justify-between space-y-2 relative group hover:border-slate transition-colors"
                            >
                                <div className="relative rounded overflow-hidden bg-black/40 border border-slate-border flex items-center justify-center">
                                    <video
                                        src={video.previewUrl}
                                        controls
                                        className="h-28 w-full object-cover"
                                    />
                                    <span className="absolute bottom-1 right-1 bg-black/80 text-white font-mono text-[10px] px-1.5 py-0.5 rounded">
                                        {video.duration}s
                                    </span>
                                </div>

                                <div className="space-y-0.5 min-w-0">
                                    <div className="text-xs font-medium text-ink truncate" title={video.name}>
                                        {video.name}
                                    </div>
                                    <div className="flex items-center justify-between text-[10px] font-mono text-slate">
                                        <span>{video.sizeMb} MB</span>
                                        <span className="text-verify-teal font-medium">Ready</span>
                                    </div>
                                </div>

                                <button
                                    type="button"
                                    onClick={() => handleRemoveVideo(idx)}
                                    className="w-full py-1 text-[11px] font-medium text-red-600 hover:bg-red-50 border border-red-200 rounded flex items-center justify-center gap-1 transition-colors"
                                >
                                    <Trash2 className="w-3 h-3" />
                                    <span>Remove</span>
                                </button>
                            </div>
                        ))}
                    </div>
                </div>
            )}

            {/* Action Bar when files are ready to submit */}
            {(selectedVideos.length > 0 || selectedImage) && !isProcessing && (
                <div className="flex items-center justify-end gap-3 pt-1">
                    <button
                        type="button"
                        onClick={() => {
                            setSelectedVideos([]);
                            setSelectedImage(null);
                            setErrorMsg('');
                        }}
                        className="px-3 py-1.5 text-xs text-slate hover:text-ink transition-colors"
                    >
                        Clear All
                    </button>

                    <button
                        type="button"
                        onClick={handleSubmit}
                        disabled={isProcessing}
                        className="px-4 py-2 bg-verify-teal hover:bg-verify-teal-hover text-white rounded-md text-xs font-semibold flex items-center gap-2 transition-colors shadow-sm"
                    >
                        <ShieldCheck className="w-4 h-4" />
                        <span>
                            {selectedVideos.length > 0
                                ? `Verify ${selectedVideos.length} Video${selectedVideos.length > 1 ? 's' : ''}`
                                : 'Verify Defect Photo'
                            }
                        </span>
                    </button>
                </div>
            )}
            <div ref={uploaderEndRef} />
        </div>
    );
};
