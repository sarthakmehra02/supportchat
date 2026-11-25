import React, { useState, useEffect, useRef } from 'react';
import { api } from '../services/api';
import { MessageBubble } from './MessageBubble';
import { ChatInput } from './ChatInput';
import { ImageUploader } from './ImageUploader';
import { StateProgressBar } from './StateProgressBar';
import {
    MessageSquare,
    X,
    Minimize2,
    Maximize2,
    AlertTriangle,
    Shield,
    UserCheck,
    Bot,
    Plus,
    FileCheck2
} from 'lucide-react';

export const FloatingChatWidget = ({
    initialOrderId = null,
    initialProductName = null,
    initialOrderAmount = null,
    autoOpen = false
}) => {
    const [isOpen, setIsOpen] = useState(autoOpen);
    const [isMinimized, setIsMinimized] = useState(false);
    const [sessionId, setSessionId] = useState(null);
    const [messages, setMessages] = useState([]);
    const [currentState, setCurrentState] = useState('GREETING');
    const [mode, setMode] = useState('bot'); // 'bot' or 'human'
    const [isProcessing, setIsProcessing] = useState(false);
    const [claimResolution, setClaimResolution] = useState(null);
    const [showPhotoUploader, setShowPhotoUploader] = useState(false);
    const chatBottomRef = useRef(null);

    // Initialize or re-initialize chat session
    const startNewSession = async (orderId = null, productName = null, amount = null) => {
        try {
            setIsProcessing(true);
            const custId = `cust_${Math.floor(1000 + Math.random() * 9000)}`;
            const res = await api.startChat(
                custId,
                'customer@example.com',
                orderId || initialOrderId,
                productName || initialProductName,
                amount || initialOrderAmount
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
            console.error('Error starting chat widget session:', err);
        } finally {
            setIsProcessing(false);
        }
    };

    useEffect(() => {
        if (isOpen && !sessionId) {
            startNewSession();
        }
    }, [isOpen]);

    useEffect(() => {
        const handleOpenWidget = (e) => {
            const { orderId, productName, orderAmount } = e?.detail || {};
            setIsOpen(true);
            setIsMinimized(false);
            startNewSession(orderId, productName, orderAmount);
        };
        window.addEventListener('openClaimWidget', handleOpenWidget);
        return () => window.removeEventListener('openClaimWidget', handleOpenWidget);
    }, []);

    useEffect(() => {
        chatBottomRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, [messages, isProcessing]);

    // Live sync for human agent messages or claim updates
    useEffect(() => {
        if (!sessionId) return;
        if (mode !== 'human' && (!claimResolution || claimResolution.status !== 'flagged')) return;

        const interval = setInterval(async () => {
            try {
                const history = await api.getChatHistory(sessionId);
                if (history && history.messages && history.messages.length > messages.length) {
                    setMessages(history.messages);
                    if (history.mode) setMode(history.mode);
                    if (history.current_state) setCurrentState(history.current_state);
                }
            } catch (err) {
                if (err.status === 404) {
                    clearInterval(interval);
                    setSessionId(null);
                    setMessages(prev => [...prev, { sender: 'bot', text: 'This chat session has expired. Reopen support to start a new inquiry. Your claim history is preserved.', timestamp: new Date().toISOString() }]);
                }
            }
        }, 2500);

        return () => clearInterval(interval);
    }, [sessionId, mode, messages.length, claimResolution]);

    // Handle Text Submit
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
            }
        } catch (err) {
            console.error('Widget send message error:', err);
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

    // Handle Image Upload
    const handlePhotoUpload = async (files) => {
        if (!sessionId || files?.length !== 3) return;
        setIsProcessing(true);
        setShowPhotoUploader(false);

        const previewUrls = files.map(file => URL.createObjectURL(file));
        setMessages((prev) => [
            ...prev,
            {
                sender: 'customer',
                text: 'Captured and attached 3 defect evidence photos.',
                imageUrls: previewUrls,
                timestamp: new Date().toISOString()
            }
        ]);

        try {
            const res = await api.uploadPhotos(sessionId, files);
            setCurrentState(res.current_state || 'RESOLUTION');
            if (res.mode) setMode(res.mode);
            setClaimResolution(res);
            setMessages((prev) => [
                ...prev,
                { sender: 'bot', text: res.bot_message, timestamp: new Date().toISOString() }
            ]);
        } catch (err) {
            console.error('Widget photo verification error:', err);
            setMessages((prev) => [
                ...prev,
                {
                    sender: 'bot',
                    text: `Photo verification failed: ${err.message || 'Please capture all three photos and retry.'}`,
                    timestamp: new Date().toISOString()
                }
            ]);
        } finally {
            setIsProcessing(false);
        }
    };

    const handleVideoUpload = async (files, defectDescription = '') => {
        if (!sessionId || !files?.length || isProcessing) return;
        setIsProcessing(true);
        setShowPhotoUploader(false);
        const videoUrls = files.map(file => URL.createObjectURL(file));
        setMessages(current => [...current, {
            sender: 'customer',
            text: `Recorded and attached ${files.length} defect evidence video${files.length > 1 ? 's' : ''}.`,
            videoUrls,
            timestamp: new Date().toISOString()
        }]);
        try {
            const result = await api.uploadVideos(sessionId, files, true, defectDescription);
            setCurrentState(result.current_state || 'RESOLUTION');
            setMode(result.mode || 'bot');
            setClaimResolution(result);
            if (result.messages) setMessages(result.messages);
            else setMessages(current => [...current, { sender: 'bot', text: result.bot_message, timestamp: new Date().toISOString() }]);
        } catch (err) {
            console.error('Widget video verification error:', err);
            setMessages(current => [...current, { sender: 'bot', text: `Video verification failed: ${err.message || 'Please record the evidence again.'}`, timestamp: new Date().toISOString() }]);
        } finally {
            setIsProcessing(false);
        }
    };

    // Quick Reply Action
    const handleQuickReply = (text) => {
        handleSendMessage(text);
    };

    // Context-dependent Quick Reply Chips
    const getQuickReplies = () => {
        if (currentState === 'GREETING') {
            return [
                { label: 'ORD-SW003 (Sony Headphones)', text: 'ORD-SW003' },
                { label: 'ORD-98765 (Apple Watch)', text: 'ORD-98765' },
                { label: 'What is your refund policy?', text: 'What is your refund policy and window?' },
                { label: 'Speak with Specialist', text: 'I want to speak with a human agent' }
            ];
        }
        if (currentState === 'COLLECT_DEFECT') {
            return [
                { label: 'Screen is cracked', text: 'The screen is physically cracked' },
                { label: 'Won\'t turn on / Dead', text: 'The device does not turn on' },
                { label: 'Sound distortion', text: 'Audio is distorted and crackling' },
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
                { label: 'What are next steps?', text: 'What are the next steps for my claim?' },
                { label: 'Start New Claim', text: 'New claim' }
            ];
        }
        return [];
    };

    return (
        <div className="fixed bottom-5 right-5 z-50 font-sans">
            {/* Collapsed Floating Pill / Launcher Button */}
            {!isOpen && (
                <button
                    onClick={() => setIsOpen(true)}
                    className="inline-flex items-center gap-2.5 px-4 py-3 bg-verify-teal hover:bg-verify-teal-hover text-surface rounded-full shadow-md border border-verify-teal transition-all duration-200 group hover:scale-[1.02]"
                    title="Open Claims Resolution Assistant"
                >
                    <MessageSquare className="w-5 h-5 text-surface group-hover:rotate-6 transition-transform" />
                    <span className="text-xs font-semibold tracking-wide">Claims Assistant</span>
                    <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
                </button>
            )}

            {/* Expanded Ledger Chat Window */}
            {isOpen && (
                <div
                    className={`bg-surface border border-slate-border rounded-lg shadow-xl flex flex-col transition-all duration-200 overflow-hidden ${
                        isMinimized
                            ? 'w-80 h-14'
                            : 'w-[92vw] sm:w-[420px] md:w-[460px] h-[580px] max-h-[85vh]'
                    }`}
                >
                    {/* Header */}
                    <div className="bg-paper border-b border-slate-border px-4 py-3 flex items-center justify-between shrink-0">
                        <div className="flex items-center gap-2.5">
                            <div className="w-7 h-7 rounded-md bg-surface border border-slate-border flex items-center justify-center text-verify-teal">
                                {mode === 'human' ? (
                                    <UserCheck className="w-4 h-4 text-agent-blue" />
                                ) : (
                                    <Bot className="w-4 h-4 text-verify-teal" />
                                )}
                            </div>
                            <div>
                                <div className="flex items-center gap-2">
                                    <h3 className="font-serif text-xs font-semibold text-ink">
                                        Claims Resolution Assistant
                                    </h3>
                                    {mode === 'human' ? (
                                        <span className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-blue-100 text-agent-blue border border-blue-200">
                                            SPECIALIST REVIEW
                                        </span>
                                    ) : (
                                        <span className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-emerald-50 text-verify-teal border border-emerald-200">
                                            AI LEDGER
                                        </span>
                                    )}
                                </div>
                                <p className="text-[10px] text-slate font-mono">
                                    {sessionId ? sessionId.slice(0, 16) : 'Initializing...'}
                                </p>
                            </div>
                        </div>

                        {/* Controls */}
                        <div className="flex items-center gap-1">
                            <button
                                onClick={() => startNewSession()}
                                title="Reset / New Claim"
                                className="p-1.5 text-slate hover:text-ink hover:bg-surface rounded border border-transparent hover:border-slate-border transition-colors"
                            >
                                <Plus className="w-3.5 h-3.5" />
                            </button>
                            <button
                                onClick={() => setIsMinimized(!isMinimized)}
                                title={isMinimized ? 'Expand' : 'Minimize'}
                                className="p-1.5 text-slate hover:text-ink hover:bg-surface rounded border border-transparent hover:border-slate-border transition-colors"
                            >
                                {isMinimized ? (
                                    <Maximize2 className="w-3.5 h-3.5" />
                                ) : (
                                    <Minimize2 className="w-3.5 h-3.5" />
                                )}
                            </button>
                            <button
                                onClick={() => setIsOpen(false)}
                                title="Close"
                                className="p-1.5 text-slate hover:text-claim-rust hover:bg-surface rounded border border-transparent hover:border-slate-border transition-colors"
                            >
                                <X className="w-3.5 h-3.5" />
                            </button>
                        </div>
                    </div>

                    {!isMinimized && (
                        <>
                            {/* State Progress Bar */}
                            <StateProgressBar currentState={currentState} />

                            {/* Review Flag Notice */}
                            {claimResolution && claimResolution.status === 'flagged' && mode !== 'human' && (
                                <div className="bg-amber-50 border-b border-amber-200 px-4 py-2 flex items-center gap-2 text-xs text-status-review">
                                    <AlertTriangle className="w-4 h-4 shrink-0" />
                                    <span>
                                        Case queued for specialist verification.
                                    </span>
                                </div>
                            )}

                            {/* Message Feed */}
                            <div className="flex-1 overflow-y-auto p-4 space-y-2.5 bg-paper">
                                {messages.map((msg, idx) => (
                                    <MessageBubble key={idx} message={msg} sessionId={sessionId} />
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

                            {/* Quick Replies Row */}
                            {getQuickReplies().length > 0 && !isProcessing && (
                                <div className="px-3 py-2 bg-surface border-t border-slate-border flex items-center gap-1.5 overflow-x-auto no-scrollbar">
                                    {getQuickReplies().map((qr, i) => (
                                        <button
                                            key={i}
                                            onClick={() => handleQuickReply(qr.text)}
                                            className="whitespace-nowrap px-2.5 py-1 text-[11px] font-medium text-slate hover:text-ink bg-paper hover:bg-surface border border-slate-border hover:border-slate rounded transition-colors"
                                        >
                                            {qr.label}
                                        </button>
                                    ))}
                                </div>
                            )}

                            {/* Photo Upload Container */}
                            {(currentState === 'REQUEST_PHOTO' || showPhotoUploader) && (
                                <div className="px-4 py-3 bg-paper border-t border-slate-border">
                                    <div className="flex items-center justify-between mb-2">
                                        <span className="text-xs font-semibold text-ink flex items-center gap-1.5">
                                            <FileCheck2 className="w-3.5 h-3.5 text-verify-teal" />
                                            Evidence Photo Required
                                        </span>
                                        {showPhotoUploader && currentState !== 'REQUEST_PHOTO' && (
                                            <button
                                                onClick={() => setShowPhotoUploader(false)}
                                                className="text-[10px] text-slate hover:text-ink"
                                            >
                                                Hide
                                            </button>
                                        )}
                                    </div>
                                    <ImageUploader onUploadPhotos={handlePhotoUpload} onUploadVideos={handleVideoUpload} isProcessing={isProcessing} />
                                </div>
                            )}

                            {/* Chat Input */}
                            <ChatInput
                                onSend={handleSendMessage}
                                disabled={isProcessing}
                                showUploadOption={showPhotoUploader}
                                onTriggerUpload={() => setShowPhotoUploader(prev => !prev)}
                            />
                        </>
                    )}
                </div>
            )}
        </div>
    );
};
