import React, { useState, useRef } from 'react';
import { Send, Paperclip, Loader2 } from 'lucide-react';

export const ChatInput = ({
    onSend,
    disabled,
    isProcessing = disabled,
    placeholder,
    showUploadOption,
    onTriggerUpload,
    onUploadVideos,
    onUploadPhoto
}) => {
    const [input, setInput] = useState('');
    const fileInputRef = useRef(null);

    const handleSubmit = (e) => {
        e.preventDefault();
        if (!input.trim() || disabled) return;
        onSend(input.trim());
        setInput('');
    };

    const handleKeyDown = (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            handleSubmit(e);
        }
    };

    const handleAttachmentClick = (e) => {
        if (disabled) {
            e.preventDefault();
            return;
        }

        // Notify parent to reveal/scroll Evidence Box if present
        if (onTriggerUpload) {
            try {
                onTriggerUpload();
            } catch (_) {}
        }
    };

    const handleFileChange = (e) => {
        if (!e.target.files || e.target.files.length === 0) return;
        const files = Array.from(e.target.files);
        // Reset input value so selecting the same file again triggers onChange
        e.target.value = '';

        const videoFiles = files.filter(f => f.type.startsWith('video/') || f.name.match(/\.(mp4|mov)$/i));
        const imageFiles = files.filter(f => f.type.startsWith('image/') || f.name.match(/\.(jpe?g|png|webp)$/i));

        if (videoFiles.length > 0 && onUploadVideos) {
            onUploadVideos(videoFiles, input.trim());
            setInput('');
        } else if (imageFiles.length > 0 && onUploadPhoto) {
            onUploadPhoto(imageFiles[0], input.trim());
            setInput('');
        } else if (files.length > 0) {
            if (files[0].name.match(/\.(mp4|mov)$/i) && onUploadVideos) {
                onUploadVideos([files[0]], input.trim());
                setInput('');
            } else if (onUploadPhoto) {
                onUploadPhoto(files[0], input.trim());
                setInput('');
            }
        }
    };

    return (
        <div className="relative px-4 md:px-6 py-3.5 bg-surface border-t border-slate-border">
            {/* Native file input bound to attachment label */}
            <input
                id="chat-native-file-input"
                ref={fileInputRef}
                type="file"
                accept="video/mp4,video/quicktime,video/*,image/jpeg,image/png,image/webp,image/*"
                multiple
                disabled={disabled}
                className="hidden"
                onChange={handleFileChange}
            />

            <form onSubmit={handleSubmit} className="flex items-end gap-2.5">
                {/* Native Attachment Label Button — 100% reliable OS file dialog trigger */}
                <label
                    htmlFor="chat-native-file-input"
                    onClick={handleAttachmentClick}
                    title="Attach defect video (≤ 6s) or photo evidence"
                    aria-label="Attach defect video or photo evidence"
                    className={`p-2 rounded-md border transition-colors shrink-0 cursor-pointer select-none inline-flex items-center justify-center ${
                        disabled
                            ? 'opacity-40 pointer-events-none cursor-not-allowed border-slate-border text-slate bg-paper'
                            : showUploadOption
                            ? 'border-verify-teal text-white bg-verify-teal hover:bg-verify-teal-hover shadow-sm'
                            : 'border-slate-border text-slate hover:text-verify-teal hover:border-verify-teal hover:bg-paper bg-surface'
                    }`}
                >
                    <Paperclip className="w-4 h-4" />
                </label>

                {/* Text Input */}
                <div className="flex-1 relative">
                    <textarea
                        rows={1}
                        value={input}
                        onChange={(e) => {
                            setInput(e.target.value);
                            e.target.style.height = 'auto';
                            e.target.style.height = Math.min(e.target.scrollHeight, 120) + 'px';
                        }}
                        onKeyDown={handleKeyDown}
                        disabled={disabled}
                        placeholder={placeholder || (isProcessing ? 'Processing request...' : 'Enter message or order details…')}
                        className="w-full bg-paper border border-slate-border rounded-md px-3.5 py-2 text-sm text-ink placeholder-slate/50 focus:outline-none focus:border-verify-teal resize-none disabled:opacity-50 disabled:cursor-not-allowed"
                        style={{ minHeight: '38px', maxHeight: '120px' }}
                    />
                </div>

                {/* Send Button */}
                <button
                    type="submit"
                    disabled={!input.trim() || disabled}
                    className="p-2 rounded-md bg-verify-teal hover:bg-verify-teal-hover text-white transition-colors disabled:opacity-40 disabled:cursor-not-allowed shrink-0 cursor-pointer"
                >
                    {isProcessing
                        ? <Loader2 className="w-4 h-4 animate-spin" />
                        : <Send className="w-4 h-4" />
                    }
                </button>
            </form>
        </div>
    );
};
