import { useAuth } from '../context/AuthContext';
import React, { useState, useEffect, useRef } from 'react';
import { waitForVideoTask } from '../services/videoPolling';
import { api } from '../services/api';
import { ChatWindow } from '../components/ChatWindow';
import { ChatInput } from '../components/ChatInput';
import { isClaimClosed } from '../services/claimStatus';
import { ImageUploader } from '../components/ImageUploader';
import { StateProgressBar } from '../components/StateProgressBar';
import { Header } from '../components/common/Header';
import {
    Plus, AlertTriangle, FileCheck2, Star
} from 'lucide-react';

// ── Star Rating Widget ────────────────────────────────────────────────────────
function StarRating({ value, onChange, disabled }) {
    const [hover, setHover] = useState(0);
    return (
        <div className="flex items-center gap-1">
            {[1, 2, 3, 4, 5].map(star => (
                <button
                    key={star}
                    type="button"
                    disabled={disabled}
                    onClick={() => onChange && onChange(star)}
                    onMouseEnter={() => !disabled && setHover(star)}
                    onMouseLeave={() => !disabled && setHover(0)}
                    className="p-0.5 transition-transform hover:scale-110 disabled:cursor-not-allowed"
                >
                    <Star
                        className="w-6 h-6"
                        fill={(hover || value) >= star ? '#F59E0B' : 'none'}
                        stroke={(hover || value) >= star ? '#F59E0B' : '#9CA3AF'}
                    />
                </button>
            ))}
        </div>
    );
}

export const CustomerChat = () => {
    const [sessionId, setSessionId] = useState(null);
    const [messages, setMessages] = useState([]);
    const [currentState, setCurrentState] = useState('GREETING');
    const [isProcessing, setIsProcessing] = useState(false);
    const [showImageUploadModal, setShowImageUploadModal] = useState(false);
    const [claimResolution, setClaimResolution] = useState(null);
    const claimClosed = currentState === 'RESOLUTION' || isClaimClosed(claimResolution?.status);
    const [processingStatus, setProcessingStatus] = useState('');
    const [processingStep, setProcessingStep] = useState('');
    const [processingProgress, setProcessingProgress] = useState(0);

    // Rating state
    const [showRating, setShowRating] = useState(false);
    const [ratingValue, setRatingValue] = useState(0);
    const [ratingComment, setRatingComment] = useState('');
    const [ratingSubmitted, setRatingSubmitted] = useState(false);
    const [ratingSubmitting, setRatingSubmitting] = useState(false);

    const { user, profile } = useAuth();
    const videoJobRef = useRef(null);
    useEffect(() => () => videoJobRef.current?.abort(), []);

    // Initialize Chat Session on Mount
    useEffect(() => {
        async function initSession() {
            try {
                setIsProcessing(true);
                const userEmail = user?.email || profile?.email || 'customer1@example.com';
                const custId = user?.id || `cust_${Math.floor(1000 + Math.random() * 9000)}`;
                const res = await api.startChat(custId, userEmail);
                setSessionId(res.session_id);
                setCurrentState(res.current_state);
                if (res.messages && res.messages.length > 0) {
                    setMessages(res.messages);
                } else {
                    setMessages([
                        {
                            sender: 'bot',
                            text: res.bot_message,
                            timestamp: new Date().toISOString()
                        }
                    ]);
                }
                if (res.mode) setMode(res.mode);
            } catch (err) {
                console.error('Error starting session:', err);
            } finally {
                setIsProcessing(false);
            }
        }
        initSession();
    }, []);

    const [mode, setMode] = useState('bot');

    // Continuously poll for live agent messages and session updates
    useEffect(() => {
        if (!sessionId) return;

        const interval = setInterval(async () => {
            try {
                const history = await api.getChatHistory(sessionId);
                if (history?.messages && history.messages.length > 0) {
                    setMessages(prev => {
                        if (history.messages.length !== prev.length) {
                            return history.messages;
                        }
                        return prev;
                    });
                }
                if (history?.mode) setMode(history.mode);
                if (history?.current_state) setCurrentState(history.current_state);
                if (history?.claim_status) setClaimResolution(prev => ({ ...(prev || {}), status: history.claim_status }));
                if (history?.claim_id && (!claimResolution || !claimResolution.claim_id)) {
                    setClaimResolution(prev => ({ ...(prev || {}), claim_id: history.claim_id }));
                }
            } catch (err) {
                if (err.status === 404) {
                    clearInterval(interval);
                    setSessionId(null);
                    setMessages(prev => [...prev, { sender: 'bot', text: 'This chat session has expired. Reload this page to start a new chat. Your claim history is preserved.', timestamp: new Date().toISOString() }]);
                }
            }
        }, 2500);

        return () => clearInterval(interval);
    }, [sessionId, claimResolution]);

    // Poll for Live Agent Resolution Updates on Flagged Claims
    useEffect(() => {
        if (!claimResolution || !claimResolution.claim_id) return;
        const currentSt = claimResolution.status;
        if (currentSt !== 'flagged' && currentSt !== 'in_review') return;

        let resolved = false;

        const interval = setInterval(async () => {
            if (resolved) return;
            try {
                const ctx = await api.getCustomerClaim(claimResolution.claim_id);
                const latestStatus = ctx.claim?.status;

                if (latestStatus && latestStatus !== 'flagged' && latestStatus !== 'in_review' && !resolved) {
                    resolved = true;
                    setClaimResolution((prev) => ({ ...prev, status: latestStatus, agent_id: ctx.claim?.agent_id }));

                    let updateText = '';
                    if (latestStatus === 'agent_approved' || latestStatus === 'approved' || latestStatus === 'auto_approved') {
                        updateText = `CLAIM STATUS UPDATE: Your refund claim has been verified and APPROVED by a Support Specialist. Refund credit will post in 3-5 business days.`;
                    } else if (latestStatus === 'agent_rejected' || latestStatus === 'rejected' || latestStatus === 'auto_rejected') {
                        const notes = ctx.claim?.agent_notes ? ` Reason: ${ctx.claim.agent_notes}` : '';
                        updateText = `CLAIM STATUS UPDATE: Your refund claim was reviewed and DECLINED by a Support Specialist.${notes}`;
                    }

                    if (updateText) {
                        setMessages((prev) => [
                            ...prev,
                            { sender: 'bot', text: updateText, timestamp: new Date().toISOString() }
                        ]);
                    }

                    // Show rating widget when agent resolves
                    if (ctx.claim?.agent_id) {
                        setTimeout(() => setShowRating(true), 1500);
                    }

                    clearInterval(interval);
                }
            } catch (err) {
                console.error('Error polling claim status:', err);
            }
        }, 3000);

        return () => clearInterval(interval);
    }, [claimResolution]);

    const handleSubmitRating = async () => {
        if (!ratingValue || ratingSubmitting) return;
        setRatingSubmitting(true);
        try {
            await api.rateAgent(
                claimResolution?.claim_id || 'unknown',
                claimResolution?.agent_id || 'unknown',
                sessionId || 'anonymous',
                ratingValue,
                ratingComment
            );
            setRatingSubmitted(true);
            setShowRating(false);
            setMessages(prev => [
                ...prev,
                { sender: 'bot', text: '⭐ Thank you for your rating! Your feedback helps us improve our support quality.', timestamp: new Date().toISOString() }
            ]);
        } catch (err) {
            console.error('Rating error:', err);
        } finally {
            setRatingSubmitting(false);
        }
    };

    // Handle Text Message Submit
    const handleSendMessage = async (text) => {
        if (!sessionId || isProcessing || claimClosed) return;

        const userMsg = { sender: 'customer', text, timestamp: new Date().toISOString() };
        setMessages((prev) => [...prev, userMsg]);
        setIsProcessing(true);

        try {
            const res = await api.sendMessage(sessionId, text);
            setCurrentState(res.current_state);
            setMessages((prev) => [
                ...prev,
                { sender: 'bot', text: res.bot_message, timestamp: new Date().toISOString() }
            ]);

            if (res.claim_id && res.current_state === 'RESOLUTION' && res.metadata?.status === 'flagged') {
                setClaimResolution({ claim_id: res.claim_id, status: 'flagged' });
            }
            if (res.current_state === 'REQUEST_PHOTO') {
                setShowImageUploadModal(true);
            }
        } catch (err) {
            if (err.status === 409) {
                setMessages(prev => prev.filter(message => message !== userMsg));
                setCurrentState('RESOLUTION');
                setMode('bot');
                setShowImageUploadModal(false);
                return;
            }
            console.error('Send message error:', err);
            setMessages((prev) => [
                ...prev,
                {
                    sender: 'bot',
                    text: 'Temporary communication error. Please try submitting again.',
                    timestamp: new Date().toISOString()
                }
            ]);
        } finally {
            setIsProcessing(false);
        }
    };

    // Handle Video Upload & Background Verification
    const handleVideoUpload = async (files, defectDescription = '') => {
        if (!sessionId || claimClosed || !files || files.length === 0 || videoJobRef.current) return;
        const controller = new AbortController();
        videoJobRef.current = controller;
        setIsProcessing(true);
        setShowImageUploadModal(false);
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
                onProgress: status => { setProcessingStatus(status.status); setProcessingStep(status.step); setProcessingProgress(status.progress || 0); }
            });
            const nextState = finalRes.current_state || (finalRes.status === 'flagged' ? 'ESCALATED' : 'RESOLUTION');
            setCurrentState(nextState);
            setMode(finalRes.mode || (nextState === 'ESCALATED' ? 'human' : 'bot'));
            setClaimResolution(finalRes);
            const history = finalRes.messages ? finalRes : await api.getChatHistory(sessionId);
            if (history.messages) setMessages(history.messages);

        } catch (err) {
            if (err.name === 'AbortError') return;
            console.error('Video upload error:', err);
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

    // Handle Image Upload & Verification
    const handlePhotoUpload = async (files, defectDescription = '') => {
        if (!sessionId || claimClosed || files?.length !== 3) return;
        setIsProcessing(true);
        setShowImageUploadModal(false);

        const imageUrls = files.map(file => URL.createObjectURL(file));
        setMessages((prev) => [
            ...prev,
            {
                sender: 'customer',
                text: 'Captured and attached 3 defect evidence photos.',
                imageUrls,
                timestamp: new Date().toISOString()
            }
        ]);

        try {
            const res = await api.uploadPhotos(sessionId, files, defectDescription);
            setCurrentState(res.current_state || 'RESOLUTION');
            setMode(res.mode || 'bot');
            setClaimResolution(res);
            setMessages((prev) => [
                ...prev,
                { sender: 'bot', text: res.bot_message, timestamp: new Date().toISOString() }
            ]);
        } catch (err) {
            console.error('Photo capture verification error:', err);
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

    return (
        <div className="flex flex-col min-h-screen bg-paper text-ink">
            <Header />

            {/* Sub-bar / Session Ledger info */}
            <div className="border-b border-slate-border bg-surface px-4 sm:px-6 py-2">
                <div className="max-w-5xl mx-auto flex items-center justify-between">
                    <div className="flex items-center gap-3">
                        <span className="text-xs font-medium text-ink">Active Session:</span>
                        <span className="text-xs font-mono text-slate">
                            {sessionId ? sessionId.slice(0, 18) : 'Initializing...'}
                        </span>
                    </div>

                    <button
                        onClick={() => window.location.reload()}
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-medium text-verify-teal hover:bg-verify-teal-light border border-verify-teal-border rounded-md transition-colors"
                    >
                        <Plus className="w-3.5 h-3.5" />
                        New Claim
                    </button>
                </div>
            </div>

            {/* Main Chat Ledger */}
            <main className="flex-1 flex flex-col max-w-5xl w-full mx-auto p-4 sm:p-6 min-h-0">
                <div className="ledger-card flex-1 flex flex-col min-h-[520px] overflow-hidden">
                    {/* Progress Bar */}
                    <StateProgressBar currentState={currentState} />

                    {/* Messages Container */}
                    <ChatWindow messages={messages} isTyping={isProcessing} sessionId={sessionId} />

                    {/* Review Flag Notice */}
                    {claimResolution && claimResolution.status === 'flagged' && (
                        <div className="bg-amber-50 border-t border-b border-status-review/30 px-5 py-3 flex items-center gap-2.5 text-xs text-status-review">
                            <AlertTriangle className="w-4 h-4 shrink-0" />
                            <span>
                                <strong>Transferred for Manual Verification —</strong> Claim <span className="font-mono">#{claimResolution.claim_id?.slice(0, 8)}</span> has been queued for specialist review. Updates will appear in this thread.
                            </span>
                        </div>
                    )}

                    {/* ── Agent Rating Widget ───────────────────────────────────── */}
                    {showRating && !ratingSubmitted && (
                        <div className="bg-amber-50 border-t border-amber-200 px-5 py-4 space-y-3">
                            <div className="flex items-center gap-2">
                                <Star className="w-4 h-4 text-amber-500" />
                                <h4 className="text-xs font-semibold text-ink">Rate Your Support Experience</h4>
                            </div>
                            <p className="text-[11px] text-slate">How would you rate the support specialist who handled your case?</p>
                            <StarRating value={ratingValue} onChange={setRatingValue} disabled={ratingSubmitting} />
                            <textarea
                                value={ratingComment}
                                onChange={e => setRatingComment(e.target.value)}
                                placeholder="Optional: share any feedback about your experience..."
                                maxLength={500}
                                rows={2}
                                className="w-full text-xs bg-white border border-slate-200 rounded px-3 py-2 resize-none focus:outline-none focus:ring-1 focus:ring-amber-400"
                                style={{ color: '#1C2321' }}
                            />
                            <div className="flex items-center gap-3">
                                <button
                                    onClick={handleSubmitRating}
                                    disabled={!ratingValue || ratingSubmitting}
                                    className="px-4 py-1.5 text-xs font-medium text-white rounded-md disabled:opacity-50 hover:opacity-90 transition-opacity"
                                    style={{ background: '#1F6F64' }}
                                >
                                    {ratingSubmitting ? 'Submitting...' : 'Submit Rating'}
                                </button>
                                <button
                                    onClick={() => setShowRating(false)}
                                    className="text-xs text-slate hover:text-ink transition-colors"
                                >
                                    Skip
                                </button>
                            </div>
                        </div>
                    )}

                    {/* Evidence Upload Panel */}
                    {!claimClosed && (currentState === 'REQUEST_PHOTO' || showImageUploadModal || isProcessing) && (
                        <div className="px-5 py-4 bg-paper border-t border-slate-border animate-in fade-in">
                            <div className="flex items-center justify-between mb-2.5">
                                <div className="flex items-center gap-2">
                                    <FileCheck2 className="w-4 h-4 text-verify-teal" />
                                    <h4 className="text-xs font-medium text-ink">
                                        Capture Evidence — Record Video (≤6s) or Take 3 Photos
                                    </h4>
                                </div>
                                {currentState !== 'REQUEST_PHOTO' && !isProcessing && (
                                    <button
                                        type="button"
                                        onClick={() => setShowImageUploadModal(false)}
                                        className="text-xs text-slate hover:text-ink font-medium px-2 py-0.5 rounded hover:bg-slate-hover transition-colors"
                                    >
                                        ✕ Close
                                    </button>
                                )}
                            </div>
                            <ImageUploader
                                onUploadPhotos={handlePhotoUpload}
                                onUploadVideos={handleVideoUpload}
                                isProcessing={isProcessing}
                                processingStatus={processingStatus}
                                processingStep={processingStep}
                                processingProgress={processingProgress}
                            />
                        </div>
                    )}

                    {/* Input Composer */}
                    {claimClosed ? (
                        <p className="px-5 py-4 text-sm text-slate border-t border-slate-border">
                            This claim is closed. Start a new claim from My Orders if you need further help.
                        </p>
                    ) : <ChatInput
                        onSend={handleSendMessage}
                        disabled={isProcessing}
                        showUploadOption={currentState === 'REQUEST_PHOTO' || showImageUploadModal}
                        onTriggerUpload={() => {
                            setShowImageUploadModal(prev => !prev);
                            setTimeout(() => {
                                chatBottomRef.current?.scrollIntoView({ behavior: 'smooth' });
                            }, 50);
                        }}
                        onUploadVideos={handleVideoUpload}
                    />}
                </div>
            </main>
        </div>
    );
};
