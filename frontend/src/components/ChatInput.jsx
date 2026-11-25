import React, { useState } from 'react';
import { Send, Paperclip, Loader2 } from 'lucide-react';

export const ChatInput = ({ onSend, disabled, isProcessing = disabled, placeholder, showUploadOption, onTriggerUpload }) => {
    const [input, setInput] = useState('');
    const handleSubmit = event => {
        event.preventDefault();
        if (!input.trim() || disabled) return;
        onSend(input.trim());
        setInput('');
    };
    const handleKeyDown = event => {
        if (event.key === 'Enter' && !event.shiftKey) {
            event.preventDefault();
            handleSubmit(event);
        }
    };

    return <div className="relative border-t border-slate-border bg-surface px-4 py-3.5 md:px-6">
        <form onSubmit={handleSubmit} className="flex items-end gap-2.5">
            <button type="button" onClick={() => !disabled && onTriggerUpload?.()} title="Open in-site camera" aria-label="Open camera evidence capture" className={`inline-flex shrink-0 items-center justify-center rounded-md border p-2 transition-colors ${disabled ? 'cursor-not-allowed border-slate-border bg-paper text-slate opacity-40' : showUploadOption ? 'border-verify-teal bg-verify-teal text-white' : 'border-slate-border bg-surface text-slate hover:border-verify-teal hover:text-verify-teal'}`}>
                <Paperclip className="h-4 w-4" />
            </button>
            <div className="relative flex-1">
                <textarea rows={1} maxLength={2000} value={input} onChange={event => { setInput(event.target.value); event.target.style.height = 'auto'; event.target.style.height = `${Math.min(event.target.scrollHeight, 120)}px`; }} onKeyDown={handleKeyDown} disabled={disabled} placeholder={placeholder || (isProcessing ? 'Processing request...' : 'Enter message or order details…')} className="w-full resize-none rounded-md border border-slate-border bg-paper px-3.5 py-2 text-sm text-ink placeholder-slate/50 focus:border-verify-teal focus:outline-none disabled:cursor-not-allowed disabled:opacity-50" style={{ minHeight: 38, maxHeight: 120 }} />
            </div>
            <button type="submit" disabled={!input.trim() || disabled} className="shrink-0 rounded-md bg-verify-teal p-2 text-white transition-colors hover:bg-verify-teal-hover disabled:cursor-not-allowed disabled:opacity-40">
                {isProcessing ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            </button>
        </form>
    </div>;
};
