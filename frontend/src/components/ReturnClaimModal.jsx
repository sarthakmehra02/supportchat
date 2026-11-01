import React, { useState, useEffect, useRef } from 'react';
import { api } from '../services/api';
import { waitForVideoTask } from '../services/videoPolling';
import { isClaimClosed } from '../services/claimStatus';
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
    eligibleProducts = [],
    customerEmail = 'customer1@example.com',
    existingClaim = null,
    onClaimCreated = null
}) => {
    const [sessionId, setSessionId] = useState(null);
    const [sessionExpired, setSessionExpired] = useState(false);
    const [messages, setMessages] = useState([]);
    const [currentState, setCurrentState] = useState('GREETING');
    const [mode, setMode] = useState('bot'); // 'bot' or 'human'
    const [isProcessing, setIsProcessing] = useState(false);
    const [claimResolution, setClaimResolution] = useState(null);
    const [showPhotoUploader, setShowPhotoUploader] = useState(false);
    const [processingStatus, setProcessingStatus] = useState('');
    const [processingStep, setProcessingStep] = useState('');
    const [processingProgress, setProcessingProgress] = useState(0);
    const claimClosed = currentState === 'RESOLUTION' || isClaimClosed(claimResolution?.status);
    const chatBottomRef = useRef(null);
    const videoJobRef = useRef(null);
    useEffect(() => () => videoJobRef.current?.abort(), []);

    const startSession = async (forceReset = false, selectedItem = null) => {
        try {
            setSessionExpired(false);
            setIsProcessing(true);

            // If we have an existing claim and not explicitly forcing reset, load it directly
            if (existingClaim && !forceReset) {
                const sId = existingClaim.session_id || `sess_${existingClaim.id}`;
                setSessionId(sId);
                const isEscalated = existingClaim.status === 'flagged' || existingClaim.status === 'in_review';
                const isResolved = isClaimClosed(existingClaim.status);
                setCurrentState(isEscalated ? 'ESCALATED' : (isResolved ? 'RESOLUTION' : 'REQUEST_PHOTO'));
                setMode(isEscalated ? 'human' : 'bot');
                setClaimResolution(existingClaim);

                const msgs = existingClaim.messages && existingClaim.messages.length > 0
                    ? existingClaim.messages
                    : [
                        { sender: 'customer', text: existingClaim.defect_description || 'Defect reported.', timestamp: existingClaim.created_at || new Date().toISOString() },
                        { sender: 'bot', text: existingClaim.resolution || 'Your claim has been logged and is under specialist review.', timestamp: existingClaim.updated_at || new Date().toISOString() }
                    ];
                setMessages(msgs);

                // Fetch latest live conversation transcript from backend
                try {
                    const fresh = await api.getChatHistory(sId);
                    if (fresh?.messages && fresh.messages.length > 0) {
                        setMessages(fresh.messages);
                    }
                    if (fresh.current_state) setCurrentState(fresh.current_state);
                    if (fresh.mode) setMode(fresh.mode);
                    if (fresh.claim_status) setClaimResolution(prev => ({ ...(prev || {}), status: fresh.claim_status }));
                } catch (err) {
                    if (err.status === 404) { setSessionExpired(true); setSessionId(null); }
                }
                return;
            }

            const custId = `cust_${Math.floor(1000 + Math.random() * 9000)}`;
            const res = await api.startChat(
                custId,
                customerEmail,
                selectedItem?.orderId || orderId,
                selectedItem?.productName || productName,
                selectedItem?.amount ?? orderAmount,
                forceReset
            );
            setSessionId(res.session_id);
            setCurrentState(res.current_state);
            setMode(res.mode || 'bot');

            if (res.claim_id) {
                setClaimResolution({
                    id: res.claim_id,
                    status: res.metadata?.status || 'flagged',
                    resolution: res.bot_message
                });
            } else {
                setClaimResolution(null);
            }

            if (!orderId && !selectedItem && res.current_state === 'GREETING') {
                setMessages([{ sender: 'bot', text: 'Choose an order below to start your claim. Availability is based on its delivery date and return window.', timestamp: new Date().toISOString() }]);
            } else if (res.messages && res.messages.length > 0) {
                const eligiblePrompt = !orderId && !selectedItem && eligibleProducts.length > 0
                    ? {
                        sender: 'bot',
                        text: [
                            'Please choose one of these eligible products by entering its Order ID:',
                            ...eligibleProducts.map((item, index) =>
                                `${index + 1}. ${item.productName} | Order: ${item.orderId} | ₹${Number(item.amount || 0).toLocaleString('en-IN')} | ${item.eligibility}`
                            )
                        ].join('\n'),
                        timestamp: new Date().toISOString()
                    }
                    : null;
                setMessages(eligiblePrompt ? [...res.messages, eligiblePrompt] : res.messages);
            } else {
                setMessages([
                    {
                        sender: 'bot',
                        text: res.bot_message,
                        timestamp: new Date().toISOString()
                    }
                ]);
            }
        } catch (err) {
            console.error('Error starting return claim session:', err);
        } finally {
            setIsProcessing(false);
        }
    };

    // Initialize or resume session whenever modal opens
    useEffect(() => {
        if (!isOpen) {
            videoJobRef.current?.abort();
            videoJobRef.current = null;
            setSessionId(null);
            setMessages([]);
            setClaimResolution(null);
            return;
        }

        startSession(false);
    }, [isOpen, orderId, productName, orderAmount, customerEmail, existingClaim?.id]);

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
        if (claimClosed || (mode !== 'human' && (!claimResolution || claimResolution.status !== 'flagged'))) return;

        const interval = setInterval(async () => {
            try {
                const history = await api.getChatHistory(sessionId);
                if (history?.messages && history.messages.length > messages.length) setMessages(history.messages);
                if (history?.mode) setMode(history.mode);
                if (history?.current_state) setCurrentState(history.current_state);
                if (history?.claim_status) setClaimResolution(prev => ({ ...(prev || {}), status: history.claim_status }));
            } catch (err) {
                if (err.status === 404) { setSessionExpired(true); setSessionId(null); clearInterval(interval); }
            }
        }, 2500);

        return () => clearInterval(interval);
    }, [sessionId, mode, messages.length, claimResolution?.status, claimClosed, isOpen]);

    if (!isOpen) return null;

    const handleSendMessage = async (text) => {
        if (!sessionId || isProcessing || claimClosed) return;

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
            if (err.status === 409) {
                setMessages(prev => prev.filter(message => message !== userMsg));
                setCurrentState('RESOLUTION');
                setMode('bot');
                setShowPhotoUploader(false);
                return;
            }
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

    const handleVideoUpload = async (files, defectDescription = '') => {
        if (!sessionId || claimClosed || !files || files.length === 0 || videoJobRef.current) return;
        const controller = new AbortController();
        videoJobRef.current = controller;
        setIsProcessing(true);
        setShowPhotoUploader(false);
        setProcessingStatus('UPLOADED');
        setProcessingStep('Transmitting video evidence...');
        setProcessingProgress(10);

        const videoUrls = files.map(f => URL.createObjectURL(f));
        setMessages((prev) => [
            ...prev,
            {
                sender: 'customer',
                text: `Attached ${files.length} defect evidence video${files.length > 1 ? "s" : ""}.`,
                videoUrls,
                timestamp: new Date().toISOString()
            }
        ]);

        try {
            const uploadRes = await api.uploadVideos(sessionId, files, false, defectDescription);
            const taskId = uploadRes.task_id;

            const finalRes = await waitForVideoTask(signal => api.getVideoStatus(taskId, signal), {
                signal: controller.signal,
                onProgress: status => {
                    setProcessingStatus(status.status); setProcessingStep(status.step); setProcessingProgress(status.progress || 0);
                }
            });
            const nextState = finalRes.current_state || (finalRes.status === 'flagged' ? 'ESCALATED' : 'RESOLUTION');
            setCurrentState(nextState);
            setMode(finalRes.mode || (nextState === 'ESCALATED' ? 'human' : 'bot'));
            setClaimResolution(finalRes);
            const history = finalRes.messages ? finalRes : await api.getChatHistory(sessionId);
            if (history.messages) setMessages(history.messages);
            if (onClaimCreated) onClaimCreated(finalRes);

        } catch (err) {
            if (err.name === 'AbortError') return;
            console.error('Error uploading video in modal:', err);
            setIsProcessing(false);
            setMessages((prev) => [
                ...prev,
                {
                    sender: 'bot',
                    text: `Video submission could not be processed: ${err.message || "Please check the file format and duration, then retry."}`,
                    timestamp: new Date().toISOString()
                }
            ]);
        } finally {
            if (videoJobRef.current === controller) { videoJobRef.current = null; setIsProcessing(false); }
        }
    };

    const handleImageUpload = async (file, defectDescription = '') => {
        if (!sessionId || claimClosed) return;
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
            const res = await api.uploadImage(sessionId, file, defectDescription);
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
        if (claimClosed) return [];
        if (currentState === 'GREETING') {
            return [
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
        if (currentState === 'ESCALATED') {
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
                            {mode === 'human' && !claimClosed ? (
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
                                {sessionExpired ? (
                                    <span className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-paper text-slate border border-slate-border">ARCHIVED TRANSCRIPT</span>
                                ) : mode === 'human' && !claimClosed ? (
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
                            onClick={() => startSession(true)}
                            disabled={isProcessing}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs text-slate hover:text-ink bg-surface border border-slate-border rounded hover:bg-paper transition-colors disabled:opacity-50"
                            title="Start New Conversation / Reset Chat"
                        >
                            <RotateCcw className="w-3.5 h-3.5" />
                            <span className="hidden sm:inline">New Inquiry</span>
                        </button>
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
                {mode === 'human' && !claimClosed && !sessionExpired && (
                    <div className="bg-blue-50 border-b border-blue-200 px-4 py-2 flex items-center justify-between text-xs text-agent-blue shrink-0">
                        <div className="flex items-center gap-2">
                            <UserCheck className="w-4 h-4 shrink-0" />
                            <span>
                                <strong>Live Support Agent Handover Active —</strong> A specialist is reviewing your claim and chatting with you live.
                            </span>
                        </div>
                        <a
                            href={`/agent?claim_id=${claimResolution?.claim_id || claimResolution?.id || existingClaim?.id || ''}`}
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

                {/* Main Scrollable Center with visible vertical scrollbar slider */}
                <div className="flex-1 overflow-y-scroll p-4 sm:p-5 space-y-3 bg-paper custom-scrollbar">
                    {sessionExpired && <div role="alert" className="rounded border border-amber-300 bg-amber-50 p-3 text-sm">This chat session has expired. Your claim history is preserved. Choose New Inquiry to continue.</div>}
                    {messages.map((msg, idx) => (
                        <MessageBubble key={idx} message={msg} />
                    ))}
                    {!orderId && currentState === 'GREETING' && !sessionExpired && (
                        <div className="bg-white border border-verify-teal/30 rounded-lg p-3 space-y-2">
                            <div className="text-xs font-semibold text-ink">Choose an order item</div>
                            <div className="text-[11px] text-slate">Select an eligible item to continue. Unavailable items show the reason below.</div>
                            {eligibleProducts.length === 0 && <p className="text-sm text-slate">No order items are available.</p>}
                            <div className="space-y-1.5">
                                {eligibleProducts.map((item, index) => (
                                    <button
                                        key={`${item.orderId}-${item.itemId || item.sku || index}`}
                                        type="button"
                                        onClick={() => startSession(false, item)}
                                        disabled={isProcessing || !sessionId || !item.canClaim}
                                        className="w-full text-left rounded-md border border-slate-border bg-paper px-2.5 py-2 hover:border-verify-teal hover:bg-verify-teal-light transition-colors disabled:opacity-50"
                                    >
                                        <div className="text-xs font-medium text-ink">{index + 1}. {item.productName}</div>
                                        <div className="text-[11px] font-mono text-slate mt-0.5">
                                            {item.orderId} · ₹{Number(item.amount || 0).toLocaleString('en-IN')} · {item.eligibility}
                                        </div>
                                    </button>
                                ))}
                            </div>
                        </div>
                    )}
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

                    {/* Evidence Photo/Video Uploader inside scrollable body so it naturally scrolls without clipping */}
                    {!claimClosed && (currentState === 'REQUEST_PHOTO' || showPhotoUploader || (isProcessing && processingStep)) && (
                        <div className="p-3.5 bg-surface border border-slate-border rounded-lg shadow-sm space-y-2 mt-2">
                            <div className="flex items-center justify-between mb-1">
                                <span className="text-xs font-semibold text-ink flex items-center gap-1.5">
                                    <FileCheck2 className="w-3.5 h-3.5 text-verify-teal" />
                                    Evidence Required — Attach Video (≤6s, up to 18s total) or Photo
                                </span>
                                {showPhotoUploader && currentState !== 'REQUEST_PHOTO' && !isProcessing && (
                                    <button
                                        type="button"
                                        onClick={() => setShowPhotoUploader(false)}
                                        className="text-[11px] text-slate hover:text-ink font-medium px-2 py-0.5 rounded hover:bg-slate-hover transition-colors"
                                    >
                                        ✕ Cancel
                                    </button>
                                )}
                            </div>
                            <ImageUploader
                                onUpload={handleImageUpload}
                                onUploadVideos={handleVideoUpload}
                                isProcessing={isProcessing}
                                processingStatus={processingStatus}
                                processingStep={processingStep}
                                processingProgress={processingProgress}
                            />
                        </div>
                    )}

                    <div ref={chatBottomRef} />
                </div>

                {/* Quick Reply Chips */}
                {getQuickReplies().length > 0 && !isProcessing && !sessionExpired && !claimClosed && (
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

                {/* Chat Input Bar */}
                <div className="shrink-0 bg-surface">
                    {claimClosed ? (
                        <p className="px-5 py-4 text-sm text-slate border-t border-slate-border">
                            This claim is closed. Choose New Inquiry to start another conversation.
                        </p>
                    ) : <ChatInput
                        onSend={handleSendMessage}
                        disabled={isProcessing || !sessionId || sessionExpired}
                        isProcessing={isProcessing}
                        placeholder={sessionExpired ? 'Archived chat. Choose New Inquiry to continue.' : undefined}
                        showUploadOption={showPhotoUploader}
                        onTriggerUpload={() => {
                            setShowPhotoUploader(prev => !prev);
                            setTimeout(() => {
                                chatBottomRef.current?.scrollIntoView({ behavior: 'smooth' });
                            }, 50);
                        }}
                        onUploadVideos={handleVideoUpload}
                        onUploadPhoto={handleImageUpload}
                    />}
                </div>
            </div>
        </div>
    );
};

export default ReturnClaimModal;
