import React, { useEffect, useRef } from 'react';
import { MessageBubble } from './MessageBubble';
import { FileCheck2 } from 'lucide-react';

export const ChatWindow = ({ messages = [], isTyping = false, sessionId }) => {
    const bottomRef = useRef(null);

    useEffect(() => {
        bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, [messages, isTyping]);

    return (
        <div className="flex-1 overflow-y-auto px-4 md:px-8 py-6 space-y-2 bg-paper">
            {messages.length === 0 ? (
                <div className="h-full flex flex-col items-center justify-center text-center p-8 space-y-4">
                    <div className="w-10 h-10 rounded-md bg-surface border border-slate-border flex items-center justify-center text-verify-teal">
                        <FileCheck2 className="w-5 h-5" />
                    </div>

                    <div className="space-y-1.5 max-w-sm">
                        <h3 className="font-serif text-lg font-medium text-ink">Claims Resolution Assistant</h3>
                        <p className="text-xs text-slate leading-relaxed">
                            Provide your order identifier and issue description to file a return or claim. All steps are logged to your verification record.
                        </p>
                    </div>

                    {/* Sample starting prompts */}
                    <div className="flex flex-wrap justify-center gap-2 pt-2">
                        {[
                            'Order received with broken display',
                            'Check status of refund #claim-4091',
                            'Request return for unopened item',
                        ].map((prompt) => (
                            <div
                                key={prompt}
                                className="px-3 py-1.5 rounded-md bg-surface border border-slate-border text-xs text-slate hover:text-ink hover:border-slate transition-colors cursor-default select-none"
                            >
                                {prompt}
                            </div>
                        ))}
                    </div>
                </div>
            ) : (
                messages.map((msg, idx) => (
                    <MessageBubble key={idx} message={msg} sessionId={sessionId} />
                ))
            )}

            {/* Typing Indicator */}
            {isTyping && (
                <div className="flex items-center gap-2.5">
                    <div className="w-6 h-6 rounded bg-paper border border-slate-border flex items-center justify-center shrink-0">
                        <span className="text-[10px] font-mono text-slate">AI</span>
                    </div>
                    <div className="bg-surface border border-slate-border rounded-md px-3.5 py-2.5 flex items-center gap-1.5">
                        <span className="typing-dot w-1.5 h-1.5 rounded-full bg-slate inline-block"></span>
                        <span className="typing-dot w-1.5 h-1.5 rounded-full bg-slate inline-block"></span>
                        <span className="typing-dot w-1.5 h-1.5 rounded-full bg-slate inline-block"></span>
                    </div>
                </div>
            )}

            <div ref={bottomRef} />
        </div>
    );
};
