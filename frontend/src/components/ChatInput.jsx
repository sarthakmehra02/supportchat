import React, { useState } from 'react';
import { Send, Paperclip, Loader2 } from 'lucide-react';

export const ChatInput = ({ onSend, disabled, showUploadOption, onTriggerUpload }) => {
    const [input, setInput] = useState('');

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

    return (
        <div className="px-4 md:px-6 py-3.5 bg-surface border-t border-slate-border">
            <form onSubmit={handleSubmit} className="flex items-end gap-2.5">
                {/* Attachment button */}
                <button
                    type="button"
                    onClick={showUploadOption ? onTriggerUpload : undefined}
                    disabled={disabled || !showUploadOption}
                    title={showUploadOption ? 'Upload defect photo' : 'Defect photo upload enabled when requested'}
                    className={`p-2 rounded-md border transition-colors shrink-0 ${
                        showUploadOption
                            ? 'border-verify-teal text-verify-teal bg-verify-teal-light hover:bg-verify-teal hover:text-white'
                            : 'border-slate-border text-slate/40 cursor-not-allowed bg-paper'
                    }`}
                >
                    <Paperclip className="w-4 h-4" />
                </button>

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
                        placeholder={disabled ? 'Processing request...' : 'Enter message or order details…'}
                        className="w-full bg-paper border border-slate-border rounded-md px-3.5 py-2 text-sm text-ink placeholder-slate/50 focus:outline-none focus:border-verify-teal resize-none disabled:opacity-50 disabled:cursor-not-allowed"
                        style={{ minHeight: '38px', maxHeight: '120px' }}
                    />
                </div>

                {/* Send Button */}
                <button
                    type="submit"
                    disabled={!input.trim() || disabled}
                    className="p-2 rounded-md bg-verify-teal hover:bg-verify-teal-hover text-white transition-colors disabled:opacity-40 disabled:cursor-not-allowed shrink-0"
                >
                    {disabled
                        ? <Loader2 className="w-4 h-4 animate-spin" />
                        : <Send className="w-4 h-4" />
                    }
                </button>
            </form>
        </div>
    );
};
