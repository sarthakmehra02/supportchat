import React, { useState, useEffect, useRef } from 'react';
import { api } from '../services/api';
import { MessageBubble } from './MessageBubble';
import { ChatInput } from './ChatInput';
import { ImageUploader } from './ImageUploader';
import { StateProgressBar } from './StateProgressBar';
import {
    X,
    ShieldAlert,
    UserCheck,
    Bot,
    FileCheck2,
    AlertTriangle,
    RotateCcw,
    Package
} from 'lucide-react';

export const ReturnClaimModal = ({
    isOpen,
    onClose,
    orderId = null,
    productName = null,
    orderAmount = null,
    customerEmail = 'customer@example.com',
    onClaimCreated = null
}) => {
    const [sessionId, setSessionId] = useState(null);
    const [messages, setMessages] = useState([]);
    const [currentState, setCurrentState] = useState('GREETING');
    const [mode, setMode] = useState('bot'); // 'bot' or 'human'
    const [isProcessing, setIsProcessing] = useState(false);
    const [claimResolution, setClaimResolution] = useState(null);
    const [showPhotoUploader, setShowPhotoUploader] = useState(false);
    const chatBottomRef = useRef(null);

    // Initialize session whenever modal opens with new order data
    useEffect(() => {
        if (!isOpen) {
            setSessionId(null);
            setMessages([]);
            setClaimResolution(null);
            return;
        }

        const startSession = async () => {
            try {
                setIsProcessing(true);
                const custId = `cust_${Math.floor(1000 + Math.random() * 9000)}`;
                const res = await api.startChat(
                    custId,
                    customerEmail,
                    orderId,
                    productName,
                    orderAmount
                );
                setSessionId(res.session_id);
                setCurrentState(res.current_state);
                setMode(res.mode || 'bot');
                setClaimResolution(null);
                setMessages([
                    {
                        sender: 'bot',
                        text: res.bot_message,
                        timestamp: new Date().toISOString()
                    }
                ]);
            } catch (err) {
                console.error('Error starting return claim session:', err);
            } finally {
                setIsProcessing(false);
            }
        };

        startSession();
    }, [isOpen, orderId, productName, orderAmount, customerEmail]);

    // Close on Escape key press
    useEffect(() => {
        const handleKeyDown = (e) => {
            if (e.key === 'Escape' && isOpen) {
                onClose();
            }
        };
        window.addEventListener('keydown', handleKeyDown);
        return () => window.removeEventListener('keydown', handleKeyDown);
    }, [isOpen, onClose]);

    // Auto scroll chat to bottom
    useEffect(() => {
        chatBottomRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, [messages, isProcessing]);

    // Polling for live agent messages or claim adjudication
    useEffect(() => {
        if (!sessionId || !isOpen) return;
        if (mode !== 'human' && (!claimResolution || claimResolution.status !== 'flagged')) return;

        const interval = setInterval(async () => {
            try {
                const history = await api.getChatHistory(sessionId);
                if (history && history.messages && history.messages.length > messages.length) {
                    setMessages(history.messages);
                    if (history.mode) setMode(history.mode);
                    if (history.current_state) setCurrentState(history.current_state);
                }
            } catch (_) {}
        }, 2500);

        return () => clearInterval(interval);
    }, [sessionId, mode, messages.length, claimResolution, isOpen]);

    if (!isOpen) return null;

    const handleSendMessage = async (text) => {
        if (!sessionId || isProcessing) return;

        const userMsg = { sender: 'customer', text, timestamp: new Date().toISOString() };
        setMessages((prev) => [...prev, userMsg]);
        setIsProcessing(true);

        try {
            const res = await api.sendMessage(sessionId, text);
            setCurrentState(res.current_state);
            if (res.mode) setMode(res.mode);

            setMessages((prev) => [
                ...prev,
                { sender: 'bot', text: res.bot_message, timestamp: new Date().toISOString() }
            ]);

            if (res.current_state === 'REQUEST_PHOTO') {
                setShowPhotoUploader(true);
            }
            if (res.claim_id) {
                setClaimResolution({ claim_id: res.claim_id, status: res.metadata?.status || 'flagged' });
                if (onClaimCreated) onClaimCreated(res);
            }
        } catch (err) {
            console.error('Error sending message:', err);
            setMessages((prev) => [
                ...prev,
                {
                    sender: 'bot',
                    text: 'Temporary network notice. Please try sending again.',
                    timestamp: new Date().toISOString()
                }
            ]);
        } finally {
            setIsProcessing(false);
        }
    };

    const handleImageUpload = async (file) => {
        if (!sessionId) return;
        setIsProcessing(true);
        setShowPhotoUploader(false);

        const previewUrl = URL.createObjectURL(file);
        setMessages((prev) => [
            ...prev,
            {
                sender: 'customer',
                text: 'Attached defect evidence photo.',
                imageUrl: previewUrl,
                timestamp: new Date().toISOString()
            }
        ]);

        try {
            const res = await api.uploadImage(sessionId, file);
            setCurrentState(res.current_state || 'RESOLUTION');
            if (res.mode) setMode(res.mode);
            setClaimResolution(res);
            setMessages((prev) => [
                ...prev,
                { sender: 'bot', text: res.bot_message, timestamp: new Date().toISOString() }
            ]);
            if (onClaimCreated) onClaimCreated(res);
        } catch (err) {
            console.error('Error uploading image:', err);
            setMessages((prev) => [
                ...prev,
                {
                    sender: 'bot',
                    text: 'Image upload failed. Please verify format (JPEG/PNG/WebP, max 8MB) and try again.',
                    timestamp: new Date().toISOString()
                }
            ]);
        } finally {
            setIsProcessing(false);
        }
    };

    const getQuickReplies = () => {
        if (currentState === 'GREETING') {
            return [
                { label: 'ORD-2026-100001', text: 'ORD-2026-100001' },
                { label: 'ORD-2026-100002', text: 'ORD-2026-100002' },
                { label: 'What is return window?', text: 'What is the return window for my product?' },
                { label: 'Speak with Agent', text: 'I want to speak with a human agent' }
            ];
        }
        if (currentState === 'COLLECT_DEFECT') {
            return [
                { label: 'Screen is cracked', text: 'The screen is physically cracked' },
                { label: 'Won\'t turn on / Dead', text: 'The device does not turn on' },
                { label: 'Damaged packaging', text: 'Product packaging was damaged and item broken' },
                { label: 'Speak with Agent', text: 'Can I speak with a human agent?' }
            ];
        }
        if (currentState === 'REQUEST_PHOTO') {
            return [
                { label: 'Why is photo needed?', text: 'Why is a photo required for this claim?' },
                { label: 'Speak with Specialist', text: 'I want to speak with a live specialist' }
            ];
        }
        if (currentState === 'RESOLUTION' || currentState === 'ESCALATED') {
            return [
                { label: 'What are next steps?', text: 'What are the next steps for my refund?' },
                { label: 'Close Window', text: 'Thank you' }
            ];
        }
        return [];
    };

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-6 bg-ink/40 backdrop-blur-sm animate-in fade-in duration-150">
            {/* Modal Window Container */}
            <div className="bg-surface border border-slate-border rounded-xl shadow-2xl max-w-2xl w-full h-[660px] max-h-[92vh] flex flex-col overflow-hidden">
                {/* Window Header */}
                <div className="bg-paper border-b border-slate-border px-5 py-3.5 flex items-center justify-between shrink-0">
                    <div className="flex items-center gap-3 min-w-0">
                        <div className="w-8 h-8 rounded-lg bg-surface border border-slate-border flex items-center justify-center text-verify-teal shrink-0">
                            {mode === 'human' ? (
                                <UserCheck className="w-4 h-4 text-agent-blue" />
                            ) : (
                                <RotateCcw className="w-4 h-4 text-verify-teal" />
                            )}
                        </div>
                        <div className="min-w-0">
                            <div className="flex items-center gap-2">
                                <h2 className="font-serif text-sm font-semibold text-ink truncate">
                                    Return & Claim Resolution Window
                                </h2>
                                {mode === 'human' ? (
                                    <span className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-blue-100 text-agent-blue border border-blue-200">
                                        LIVE SPECIALIST
                                    </span>
                                ) : (
                                    <span className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-emerald-50 text-verify-teal border border-emerald-200">
                                        AUTOMATED FSM
                                    </span>
                                )}
                            </div>

                            <div className="flex items-center gap-2 mt-0.5 text-[11px] text-slate truncate">
                                {orderId && (
                                    <span className="font-mono font-medium text-ink bg-surface px-1.5 py-0.2 rounded border border-slate-border">
                                        {orderId}
                                    </span>
                                )}
                                {productName && (
                                    <span className="truncate max-w-xs">{productName}</span>
                                )}
                            </div>
                        </div>
                    </div>

                    {/* Window Controls */}
                    <div className="flex items-center gap-2 shrink-0">
                        <button
                            onClick={onClose}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs text-slate hover:text-ink bg-surface border border-slate-border rounded hover:bg-paper transition-colors"
                            title="Close Return Window (Esc)"
                        >
                            <X className="w-3.5 h-3.5" />
                            <span>Close</span>
                        </button>
                    </div>
                </div>

                {/* State Progress Stepper */}
                <StateProgressBar currentState={currentState} />

                {/* Handover Notice Banner */}
                {mode === 'human' && (
                    <div className="bg-blue-50 border-b border-blue-200 px-4 py-2 flex items-center justify-between text-xs text-agent-blue shrink-0">
                        <div className="flex items-center gap-2">
                            <UserCheck className="w-4 h-4 shrink-0" />
                            <span>
                                <strong>Live Support Agent Handover Active —</strong> A specialist is reviewing your claim and chatting with you live.
                            </span>
                        </div>
                        <a
                            href="/agent"
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-agent-blue text-white text-[11px] font-medium hover:bg-blue-700 transition-colors shrink-0 ml-2"
                            title="Open Agent Desk in a new tab to see agent perspective"
                        >
                            Open Agent Desk ↗
                        </a>
                    </div>
                )}


                {/* Review Flag Notice */}
                {claimResolution && claimResolution.status === 'flagged' && mode !== 'human' && (
                    <div className="bg-amber-50 border-b border-amber-200 px-4 py-2 flex items-center gap-2 text-xs text-amber-800 shrink-0">
                        <AlertTriangle className="w-4 h-4 shrink-0" />
                        <span>
                            Case queued for specialist verification. You will receive an update shortly.
                        </span>
                    </div>
                )}

                {/* Messages Body */}
                <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-3 bg-paper">
                    {messages.map((msg, idx) => (
                        <MessageBubble key={idx} message={msg} />
                    ))}

                    {isProcessing && (
                        <div className="flex items-center gap-2">
                            <div className="w-6 h-6 rounded bg-paper border border-slate-border flex items-center justify-center shrink-0">
                                <span className="text-[10px] font-mono text-slate">AI</span>
                            </div>
                            <div className="bg-surface border border-slate-border rounded-md px-3 py-2 flex items-center gap-1.5">
                                <span className="typing-dot w-1.5 h-1.5 rounded-full bg-slate inline-block"></span>
                                <span className="typing-dot w-1.5 h-1.5 rounded-full bg-slate inline-block"></span>
                                <span className="typing-dot w-1.5 h-1.5 rounded-full bg-slate inline-block"></span>
                            </div>
                        </div>
                    )}
                    <div ref={chatBottomRef} />
                </div>

                {/* Quick Reply Chips */}
                {getQuickReplies().length > 0 && !isProcessing && (
                    <div className="px-4 py-2 bg-surface border-t border-slate-border flex items-center gap-2 overflow-x-auto no-scrollbar shrink-0">
                        {getQuickReplies().map((qr, i) => (
                            <button
                                key={i}
                                onClick={() => handleSendMessage(qr.text)}
                                className="whitespace-nowrap px-3 py-1 text-xs font-medium text-slate hover:text-ink bg-paper hover:bg-surface border border-slate-border hover:border-slate rounded transition-colors"
                            >
                                {qr.label}
                            </button>
                        ))}
                    </div>
                )}

                {/* Evidence Photo Uploader Drawer */}
                {(currentState === 'REQUEST_PHOTO' || showPhotoUploader) && (
                    <div className="px-4 py-3 bg-paper border-t border-slate-border shrink-0">
                        <div className="flex items-center justify-between mb-2">
                            <span className="text-xs font-semibold text-ink flex items-center gap-1.5">
                                <FileCheck2 className="w-3.5 h-3.5 text-verify-teal" />
                                Photographic Evidence Required (Max 8MB, JPEG/PNG/WebP)
                            </span>
                            {showPhotoUploader && currentState !== 'REQUEST_PHOTO' && (
                                <button
                                    onClick={() => setShowPhotoUploader(false)}
                                    className="text-[11px] text-slate hover:text-ink"
                                >
                                    Cancel
                                </button>
                            )}
                        </div>
                        <ImageUploader onUpload={handleImageUpload} isProcessing={isProcessing} />
                    </div>
                )}

                {/* Chat Input Bar */}
                <div className="shrink-0 bg-surface">
                    <ChatInput
                        onSend={handleSendMessage}
                        disabled={isProcessing}
                        showUploadOption={true}
                        onTriggerUpload={() => setShowPhotoUploader(!showPhotoUploader)}
                    />
                </div>
            </div>
        </div>
    );
};

export default ReturnClaimModal;
