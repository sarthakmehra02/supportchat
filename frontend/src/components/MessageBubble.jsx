import React from 'react';
import { Bot, User, ShieldCheck, Video } from 'lucide-react';
import { EvidenceImage, useEvidenceUrl } from './EvidenceImage';

function MessageVideo({ src, sessionId }) {
    const { url } = useEvidenceUrl(src, { sessionId });
    return <video src={url || undefined} controls className="max-h-48 w-full object-contain" />;
}

export const MessageBubble = ({ message, sessionId }) => {
    const isCustomer = message.sender === 'customer';
    const isAgent = message.sender === 'agent';

    return (
        <div className={`flex items-end gap-2.5 mb-4 ${isCustomer ? 'justify-end' : 'justify-start'}`}>
            {/* Bot / Agent Avatar */}
            {!isCustomer && (
                <div className={`w-6 h-6 rounded flex items-center justify-center shrink-0 border ${
                    isAgent 
                        ? 'bg-agent-blue text-white border-agent-blue' 
                        : 'bg-paper text-ink border-slate-border'
                }`}>
                    {isAgent ? <ShieldCheck className="w-3.5 h-3.5" /> : <Bot className="w-3.5 h-3.5" />}
                </div>
            )}

            {/* Bubble */}
            <div className={`max-w-sm md:max-w-md rounded-md px-4 py-3 text-sm leading-relaxed border ${
                isCustomer
                    ? 'bg-ink text-white border-ink'
                    : isAgent
                        ? 'bg-agent-blue-light border-agent-blue-border text-ink'
                        : 'bg-surface border-slate-border text-ink'
            }`}>
                {/* Sender identifier */}
                {!isCustomer && (
                    <div className={`text-xs font-medium mb-1 ${isAgent ? 'text-agent-blue' : 'text-slate'}`}>
                        {isAgent ? 'Support Agent' : 'Claims Assistant'}
                    </div>
                )}

                {/* Text */}
                <p className="whitespace-pre-wrap">{message.text}</p>

                {/* Inline Image Preview */}
                {message.imageUrl && (
                    <div className="mt-2.5 rounded-md overflow-hidden border border-slate-border">
                        <EvidenceImage
                            src={message.imageUrl}
                            sessionId={sessionId}
                            alt="Uploaded defect evidence"
                            className="max-h-56 w-full object-cover"
                        />
                    </div>
                )}
                {(message.imageUrls || message.image_urls)?.length > 0 && (
                    <div className="mt-2.5 grid grid-cols-3 gap-1.5">
                        {(message.imageUrls || message.image_urls).map((url, index) => <EvidenceImage key={`${url}-${index}`} src={url} sessionId={sessionId} alt={`Captured evidence photo ${index + 1}`} className="aspect-square w-full rounded border border-slate-border object-cover" />)}
                    </div>
                )}

                {/* Inline Video Previews */}
                {message.videoUrls && message.videoUrls.length > 0 && (
                    <div className="mt-2.5 space-y-2">
                        {message.videoUrls.map((vUrl, i) => (
                            <div key={i} className="rounded-md overflow-hidden border border-slate-border bg-black/30">
                                <MessageVideo src={vUrl} sessionId={sessionId} />
                            </div>
                        ))}
                    </div>
                )}

                {/* Timestamp */}
                <div className={`text-[11px] font-mono mt-1.5 text-right ${isCustomer ? 'text-white/60' : 'text-slate'}`}>
                    {message.timestamp
                        ? new Date(message.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
                        : 'Just now'}
                </div>
            </div>

            {/* Customer Avatar */}
            {isCustomer && (
                <div className="w-6 h-6 rounded bg-paper border border-slate-border text-slate flex items-center justify-center shrink-0">
                    <User className="w-3.5 h-3.5" />
                </div>
            )}
        </div>
    );
};
