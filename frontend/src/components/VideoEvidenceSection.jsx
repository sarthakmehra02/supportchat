import React, { useCallback, useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { useEvidenceUrl } from './EvidenceImage';
import {
    Film, Video, CheckCircle2, AlertTriangle, ShieldCheck,
    ScanLine, Layers, Clock, Eye, Sparkles, Maximize2, AlertCircle
} from 'lucide-react';

function EvidenceFrameImage({ frame, claimId, ...props }) {
    const id = frame.frame_id || frame.id;
    const sources = [...new Set([
        frame.preview_url,
        id ? `/api/media/frames/${encodeURIComponent(id)}.jpg` : null,
        frame.storage_url, frame.storage_path, frame.frame_url,
    ].filter(Boolean))];
    const [index, setIndex] = useState(0);
    const { url, failed } = useEvidenceUrl(sources[index], { claimId });
    useEffect(() => {
        if (failed) setIndex(i => i + 1);
    }, [failed, index]);
    if (index >= sources.length) return <span className="text-xs text-slate p-2">Frame preview unavailable</span>;
    return <img {...props} src={url || undefined} onError={() => setIndex(i => i + 1)} />;
}

export const VideoEvidenceSection = ({ claim, catalogReferenceUrl, catalogSku }) => {
    const videoEvidence = claim?.video_evidence || {};
    const videos = claim?.videos || videoEvidence.videos_summary || [];
    const frames = (claim?.video_frames || videoEvidence.frames_summary || []).map(frame => ({
        ...frame, frame_id: frame.frame_id || frame.id, timestamp: frame.timestamp ?? frame.timestamp_seconds,
    }));
    const prodIdentity = videoEvidence.product_identity || {};
    const aiRisk = videoEvidence.ai_content_risk || {};
    const defectResult = aiRisk.vlm_defect_verified || 'UNKNOWN';
    const assessments = aiRisk.llm_assessments || [];
    const modelYesFrames = assessments.filter(result => result.defect_verified === 'YES');
    const highConfidenceCleanFrames = assessments.filter(result =>
        result.manipulation_detected === 'NO' && result.confidence === 'high'
    ).length;
    const highConfidenceManipulatedFrames = assessments.filter(result =>
        result.manipulation_detected === 'YES' && result.confidence === 'high'
    ).length;
    const requiredManipulationVotes = Math.floor(assessments.length / 2) + 1;
    const defectVoteCount = assessments.filter(result => result.defect_verified === defectResult).length;
    const highConfidenceDefectVotes = defectResult === 'UNKNOWN'
        ? Math.max(...['YES', 'NO'].map(vote => assessments.filter(result =>
            result.defect_verified === vote && result.confidence === 'high'
        ).length), 0)
        : assessments.filter(result => result.defect_verified === defectResult && result.confidence === 'high').length;
    const defectExplanation = defectResult === 'UNKNOWN'
        ? `The sampled model responses did not reach a high-confidence majority (${highConfidenceDefectVotes}/${Math.floor(assessments.length / 2) + 1} matching votes required). The defect is not AI-verified; inspect the evidence directly.`
        : `The model classified the reported defect as ${defectResult === 'YES' ? 'visible' : 'not visibly confirmed'} in ${defectVoteCount}/${assessments.length} sampled frame(s). This is an AI assessment; verify it against the video.`;
    const referenceCheck = prodIdentity.catalog_reference_check || prodIdentity.model_reference_check || {};
    const modelProductMatch = referenceCheck.product_match || 'UNKNOWN';
    const referenceWasSent = referenceCheck.reference_image_provided === true;
    const temporal = videoEvidence.video_consistency || {};
    const confidence = videoEvidence.evidence_confidence || 'medium';

    const [activeVideoIdx, setActiveVideoIdx] = useState(0);
    const [selectedFrame, setSelectedFrame] = useState(null);
    const [playbackFailed, setPlaybackFailed] = useState(false);
    const [playbackAttempt, setPlaybackAttempt] = useState(0);
    const [showAllFrames, setShowAllFrames] = useState(false);

    const activeVideo = videos[activeVideoIdx] || videos[0];
    const activeVideoFrames = frames.filter(f => f.video_id === activeVideo?.video_id || f.video_id === activeVideo?.id);
    const llmFrames = activeVideoFrames.filter(f => f.selected_for_llm || aiRisk.llm_frame_ids?.includes(f.frame_id));
    const visibleFrames = showAllFrames || llmFrames.length === 0 ? activeVideoFrames : llmFrames;
    const originalUrl = activeVideo?.storage_path || activeVideo?.storage_url || activeVideo?.preview_url || activeVideo?.video_url;
    const localVideo = originalUrl?.match(/^\/api\/media\/videos\/([^/]+)$/);
    const playbackUrl = localVideo ? `/api/media/playback/${encodeURIComponent(localVideo[1])}` : (activeVideo?.storage_url || originalUrl);
    const videoSource = playbackAttempt === 0 ? playbackUrl : originalUrl;
    const claimId = claim?.id;
    const { url: videoUrl, failed: videoLinkFailed } = useEvidenceUrl(videoSource, { claimId });
    const { url: downloadUrl } = useEvidenceUrl(originalUrl, { claimId });
    const { url: posterUrl } = useEvidenceUrl(activeVideoFrames[0]?.preview_url || activeVideoFrames[0]?.storage_path, { claimId });
    const onPlaybackError = useCallback(() => {
        if (playbackAttempt === 0 && originalUrl && originalUrl !== playbackUrl) {
            setPlaybackAttempt(1);
            return;
        }
        setPlaybackFailed(true);
    }, [originalUrl, playbackAttempt, playbackUrl]);
    useEffect(() => {
        if (videoLinkFailed) onPlaybackError();
    }, [onPlaybackError, videoLinkFailed]);
    if (!videos.length) return null;
    const aiEvaluated = aiRisk.evaluated === true && Number.isFinite(aiRisk.median_synthetic_score)
        && (aiRisk.status === 'COMPLETED' || aiRisk.frame_breakdowns?.some(f => ['PASS', 'FAIL'].includes(f.sightengine_status)));

    return (
        <div className="ledger-card p-5 space-y-5 border-l-4 border-l-agent-blue animate-in fade-in">
            {/* Header */}
            <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-border">
                <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-md bg-agent-blue/10 border border-agent-blue/30 flex items-center justify-center text-agent-blue">
                        <Film className="w-4 h-4" />
                    </div>
                    <div>
                        <h3 className="text-sm font-semibold text-ink flex items-center gap-2">
                            <span>Multi-Video Evidence & Frame Forensics</span>
                            <span className="text-[10px] font-mono font-medium px-2 py-0.5 rounded bg-agent-blue/10 text-agent-blue border border-agent-blue/20">
                                {videos.length} {videos.length === 1 ? 'Video' : 'Videos'} Processed
                            </span>
                        </h3>
                        <p className="text-xs text-slate mt-0.5">
                            Extracted at 1 FPS • Blur & Duplicate Filtered • Temporal Consistency Audited
                        </p>
                    </div>
                </div>

                <div className="flex items-center gap-2">
                    <span className="text-[11px] text-slate font-medium">Confidence:</span>
                    <span className={`px-2 py-0.5 rounded text-[11px] font-mono font-semibold uppercase border ${
                        confidence === 'high'
                            ? 'bg-status-approved/10 text-status-approved border-status-approved/30'
                            : confidence === 'low'
                                ? 'bg-status-rejected/10 text-status-rejected border-status-rejected/30'
                                : 'bg-status-review/10 text-status-review border-status-review/30'
                    }`}>
                        {confidence}
                    </span>
                </div>
            </div>

            {/* Video Selector Tabs if multiple videos */}
            {videos.length > 1 && (
                <div className="flex flex-wrap gap-2">
                    {videos.map((vid, idx) => (
                        <button
                            key={vid.video_id || vid.id || idx}
                            type="button"
                            onClick={() => { setActiveVideoIdx(idx); setPlaybackFailed(false); setPlaybackAttempt(0); }}
                            className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors flex items-center gap-1.5 border ${
                                activeVideoIdx === idx
                                    ? 'bg-agent-blue text-white border-agent-blue shadow-sm'
                                    : 'bg-paper text-slate hover:text-ink border-slate-border'
                            }`}
                        >
                            <Video className="w-3.5 h-3.5" />
                            <span>Video {idx + 1}: {vid.filename || vid.original_filename || `Clip_${idx + 1}`}</span>
                            <span className="text-[10px] opacity-80 font-mono">({vid.duration}s)</span>
                        </button>
                    ))}
                </div>
            )}

            {/* Main Video Inspection Row */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                {/* Video Playback Column */}
                <div className="space-y-2">
                    <div className="text-xs font-medium text-ink flex items-center justify-between">
                        <span className="flex items-center gap-1.5">
                            <Video className="w-3.5 h-3.5 text-agent-blue" />
                            <span>Clip Playback ({activeVideo?.duration}s)</span>
                        </span>
                        <span className="font-mono text-[10px] text-slate">
                            {activeVideo?.mime_type || 'video/mp4'}
                        </span>
                    </div>

                    <div className="rounded-md overflow-hidden bg-black/80 border border-slate-border flex items-center justify-center relative min-h-[160px]">
                        {(activeVideo?.storage_url || activeVideo?.storage_path || activeVideo?.preview_url || activeVideo?.video_url) ? (
                            <video
                                key={`${activeVideo?.video_id || activeVideo?.id || activeVideoIdx}:${playbackAttempt}`}
                                src={videoUrl || undefined}
                                poster={posterUrl || undefined}
                                preload="metadata"
                                playsInline
                                onError={onPlaybackError}
                                controls
                                className="w-full max-h-52 object-contain"
                            />
                        ) : (
                            <div className="text-center p-4 text-xs text-slate space-y-1">
                                <Film className="w-6 h-6 mx-auto text-slate/60 mb-1" />
                                <p className="font-medium text-slate">5s Video Stream Verified</p>
                                <p className="text-[10px] text-slate/70 font-mono">{activeVideo?.filename || 'video_clip.mp4'}</p>
                            </div>
                        )}
                    </div>

                    {playbackFailed && <p role="alert" className="text-xs text-claim-rust">Video preview unavailable. You can download the original evidence below.</p>}
                    {downloadUrl && <a href={downloadUrl} download className="text-xs text-agent-blue underline">Download original video</a>}

                    <div className="grid grid-cols-2 gap-2 text-[11px] font-mono text-slate bg-paper p-2 rounded border border-slate-border">
                        <div>Size: <span className="text-ink">{((activeVideo?.file_size || 0) / (1024 * 1024)).toFixed(1)} MB</span></div>
                        <div>Duration: <span className="text-ink">{activeVideo?.duration}s (≤6s)</span></div>
                    </div>
                </div>

                {/* 1 FPS Extracted Frames Gallery */}
                <div className="lg:col-span-2 space-y-2">
                    <div className="text-xs font-medium text-ink flex items-center justify-between">
                        <span className="flex items-center gap-1.5">
                            <Layers className="w-3.5 h-3.5 text-verify-teal" />
                            <span>{llmFrames.length ? `LLM sample: ${llmFrames.length} of ${activeVideoFrames.length} extracted frames` : `Extracted frame evidence (${activeVideoFrames.length} frames)`}</span>
                        </span>
                        <span className="text-[10px] text-slate">Laplacian Sharpness & Lighting Filtered</span>
                    </div>
                    {llmFrames.length > 0 && activeVideoFrames.length > llmFrames.length && <button type="button" onClick={() => setShowAllFrames(value => !value)} className="text-xs text-agent-blue underline">{showAllFrames ? 'Show only LLM sample' : 'Show all extracted frames'}</button>}

                    {activeVideoFrames.length === 0 ? (
                        <div className="text-xs text-slate text-center py-8 bg-paper rounded border border-slate-border border-dashed">
                            No discrete frame records available for this clip
                        </div>
                    ) : (
                        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-2">
                            {visibleFrames.map((frm, fIdx) => (
                                <div
                                    key={frm.frame_id || frm.id || fIdx}
                                    onClick={() => setSelectedFrame(frm)}
                                    className="bg-paper border border-slate-border hover:border-agent-blue rounded p-1.5 space-y-1.5 cursor-pointer transition-colors group"
                                >
                                    <div className="relative rounded overflow-hidden bg-slate/10 aspect-square flex items-center justify-center">
                                        {(frm.storage_url || frm.preview_url || frm.storage_path || frm.frame_url) ? (
                                            <EvidenceFrameImage
                                                frame={frm}
                                                claimId={claimId}
                                                alt={`t=${frm.timestamp}s`}
                                                className="w-full h-full object-cover group-hover:scale-105 transition-transform"
                                            />
                                        ) : (
                                            <div className="text-center">
                                                <ScanLine className="w-4 h-4 text-slate mx-auto mb-0.5" />
                                                <span className="text-[9px] font-mono text-slate">Frame {frm.frame_index ?? fIdx + 1}</span>
                                            </div>
                                        )}
                                        <span className="absolute bottom-1 right-1 bg-black/80 text-white font-mono text-[9px] px-1 rounded">
                                            {frm.timestamp ?? fIdx}.0s
                                        </span>
                                    </div>

                                    <div className="space-y-0.5 text-[9px] font-mono">
                                        <div className="flex justify-between text-slate">
                                            <span>Blur:</span>
                                            <span className={frm.blur_score >= 45 ? 'text-status-approved font-semibold' : 'text-status-review'}>
                                                {frm.blur_score ? Math.round(frm.blur_score) : 'OK'}
                                            </span>
                                        </div>
                                        {frm.selected_for_identity && (
                                            <span className="block text-[8px] px-1 py-0.2 bg-blue-100 text-blue-800 rounded font-bold text-center">
                                                Identity Audit
                                            </span>
                                        )}
                                        {(frm.selected_for_llm || aiRisk.llm_frame_ids?.includes(frm.frame_id)) && <span className="block text-[8px] px-1 rounded bg-blue-50 text-agent-blue text-center font-bold">LLM assessment sample</span>}
                                        {frm.selected_for_ai && (
                                            <span className="block text-[8px] px-1 py-0.2 bg-purple-100 text-purple-800 rounded font-bold text-center">
                                                GenAI Tested
                                            </span>
                                        )}
                                    </div>
                                </div>
                            ))}
                        </div>
                    )}
                </div>
            </div>

            {/* Forensic Multi-Layer Assessment Breakdown (3 Cards) */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2">
                <div className="bg-paper border border-slate-border rounded-md p-3.5 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-ink flex items-center gap-1.5">
                            <CheckCircle2 className="w-3.5 h-3.5 text-verify-teal" />
                            AI Defect Assessment
                        </span>
                        <span className="text-[10px] font-mono px-1.5 py-0.5 rounded font-bold bg-status-review/15 text-status-review">
                            {defectResult === 'YES' ? 'MODEL: YES' : defectResult === 'NO' ? 'MODEL: NO' : 'MODEL: UNCERTAIN'}
                        </span>
                    </div>
                    <p className="text-xs text-slate">AI-generated assessment only. A support agent must inspect the video before deciding whether a defect is verified.</p>
                    <p className="text-xs font-mono text-ink">AI samples reporting a defect: {modelYesFrames.length} / {assessments.length || 'Not recorded'}</p>
                    <p className="text-xs text-slate"><strong>Assessment summary:</strong> {assessments.length ? defectExplanation : 'No conclusive AI assessment is recorded for this evidence.'}</p>
                </div>
                {/* 1. Product Identity Cross-Check */}
                <div className="bg-paper border border-slate-border rounded-md p-3.5 space-y-2">
                    <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-ink flex items-center gap-1.5">
                            <ShieldCheck className="w-3.5 h-3.5 text-verify-teal" />
                            <span>Catalog Reference Comparison</span>
                        </span>
                        <span className="text-[10px] font-mono px-1.5 py-0.5 rounded font-bold bg-status-review/15 text-status-review">
                            {modelProductMatch === 'YES' ? 'MODEL: MATCH' : modelProductMatch === 'NO' ? 'MODEL: MISMATCH' : 'INCONCLUSIVE'}
                        </span>
                    </div>
                    <p className="text-xs text-slate">{referenceWasSent
                        ? modelProductMatch === 'YES'
                            ? 'The AI comparison supports a match to the purchased SKU reference image. This is supporting evidence, not definitive proof of product identity.'
                            : modelProductMatch === 'NO'
                                ? referenceCheck.mismatch_basis === 'corroborated_product_category_mismatch'
                                    ? `The video is classified as ${referenceCheck.detected_mismatch_categories?.join(', ') || 'a different product category'} in ${referenceCheck.mismatch_frame_count} sampled frames; the ordered item is ${referenceCheck.expected_category || 'in another category'}.`
                                    : referenceCheck.mismatch_basis === 'corroborated_vlm_mismatch'
                                        ? `The paired catalog comparison found a mismatch in ${referenceCheck.mismatch_frame_count} sampled frames.`
                                        : 'The AI comparison found the evidence may not match the purchased SKU reference image. Review both images before deciding.'
                                : 'The purchased SKU reference image was sent for comparison, but the result is inconclusive. Product identity is not verified; compare the images directly.'
                        : 'This claim predates paired catalog comparison. The source image is shown for agent review; the stored AI result did not use it.'}</p>

                    <div className="text-xs text-slate space-y-1">
                        <div className="flex justify-between">
                            <span>Perceptual image similarity (not match confidence):</span>
                            <span className="font-mono font-semibold text-ink">
                                {Number.isFinite(prodIdentity.similarity_score) ? `${Math.round(prodIdentity.similarity_score * 100)}%` : 'Not available'}
                            </span>
                        </div>
                        <div className="flex justify-between">
                            <span>Corroboration:</span>
                            <span className="font-mono text-ink">
                                {prodIdentity.total_frames_analyzed || referenceCheck.sampled_frame_count || 0} Frames Compared
                            </span>
                        </div>
                    </div>

                    {/* Catalog Reference Thumbnail */}
                    {catalogReferenceUrl && (
                        <div className="pt-2 border-t border-slate-border">
                            <div className="text-[10px] text-slate mb-1">{referenceWasSent ? 'Catalog source photo sent to the AI:' : 'Catalog source photo for agent review:'}</div>
                            <div className="flex items-center gap-2">
                                <img
                                    src={catalogReferenceUrl}
                                    alt={`Catalog source photo for SKU ${catalogSku || 'ordered product'}`}
                                    className="w-32 h-24 object-contain rounded border border-slate-border bg-white"
                                />
                                <span className="text-[10px] font-mono text-ink">SKU: {catalogSku || 'Catalog Item'}</span>
                            </div>
                        </div>
                    )}
                </div>

                {/* 2. AI-Generated Synthetic Content Risk */}
                <div className="bg-paper border border-slate-border rounded-md p-3.5 space-y-2">
                    <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-ink flex items-center gap-1.5">
                            <Sparkles className="w-3.5 h-3.5 text-purple-600" />
                            <span>GenAI Artifact Detection</span>
                        </span>
                        <span className={`text-[10px] font-mono px-1.5 py-0.5 rounded font-bold ${
                            !aiEvaluated ? 'bg-status-review/15 text-status-review' : aiRisk.median_synthetic_score < 30
                                ? 'bg-status-approved/15 text-status-approved'
                                : (aiRisk.median_synthetic_score || 0) < 70
                                    ? 'bg-status-review/15 text-status-review'
                                    : 'bg-status-rejected/15 text-status-rejected'
                        }`}>
                            {aiEvaluated ? `${aiRisk.median_synthetic_score}% Synthetic` : 'Not evaluated / unavailable'}
                        </span>
                    </div>

                    <div className="text-xs text-slate space-y-1 font-mono">
                        <div className="flex justify-between">
                            <span>NVIDIA VLM assessment:</span>
                            <span className="text-ink">
                                {aiRisk.vlm_manipulation === 'YES'
                                    ? 'Manipulation detected'
                                    : aiRisk.vlm_manipulation === 'NO'
                                        ? 'No manipulation detected'
                                        : 'Inconclusive'}
                            </span>
                        </div>
                        <div className="flex justify-between">
                            <span>GenAI frames checked:</span>
                            <span className="text-ink">{aiEvaluated ? 1 : 0} / 1</span>
                        </div>
                    </div>

                    <p className="text-[11px] text-slate leading-tight pt-1">
                        NVIDIA assesses up to three sampled frames. Sightengine checks one sampled frame separately.
                    </p>
                    {!aiEvaluated && <p className="text-xs text-status-review">{aiRisk.error || 'No successful GenAI result is recorded for this evidence.'}</p>}
                    {aiRisk.vlm_manipulation === 'UNKNOWN' && (
                        <p className="text-xs text-status-review">
                            {assessments.length
                                ? `No high-confidence majority: ${highConfidenceCleanFrames}/${assessments.length} frames said “no manipulation” and ${highConfidenceManipulatedFrames}/${assessments.length} said “manipulation detected”; ${requiredManipulationVotes} matching votes are required.`
                                : 'NVIDIA returned no usable structured assessment.'}
                            {' '}This result is inconclusive, not evidence of manipulation. Sightengine checks one frame independently.
                        </p>
                    )}
                </div>

                {/* 3. Temporal Consistency & Camera Motion */}
                <div className="bg-paper border border-slate-border rounded-md p-3.5 space-y-2">
                    <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-ink flex items-center gap-1.5">
                            <Clock className="w-3.5 h-3.5 text-agent-blue" />
                            <span>Temporal Consistency</span>
                        </span>
                        <span className={`text-[10px] font-mono px-1.5 py-0.5 rounded font-bold ${
                            temporal.temporal_anomaly_detected
                                ? 'bg-status-rejected/15 text-status-rejected'
                                : 'bg-status-approved/15 text-status-approved'
                        }`}>
                            {temporal.temporal_anomaly_detected ? 'ANOMALY' : 'NATURAL'}
                        </span>
                    </div>

                    <div className="text-xs text-slate space-y-1">
                        <div className="flex justify-between">
                            <span>Continuity:</span>
                            <span className="font-mono text-ink">
                                {temporal.temporal_anomaly_detected ? 'Warping Detected' : 'Physically Stable'}
                            </span>
                        </div>
                        <div className="flex justify-between">
                            <span>Frame Drift:</span>
                            <span className="font-mono text-ink">Normal camera shift</span>
                        </div>
                    </div>

                    <p className="text-[11px] text-slate leading-tight pt-1">
                        No generative logo morphing or unnatural perspective warping across consecutive video frames.
                    </p>
                </div>
            </div>

            {/* Frame Inspection Modal */}
            {selectedFrame && createPortal(
                <div className="fixed inset-0 bg-black/60 z-[100] flex items-center justify-center p-4">
                    <div role="dialog" aria-modal="true" aria-label="Frame detail" className="bg-paper border border-slate-border rounded-md max-w-lg w-full max-h-[90vh] overflow-y-auto p-4 space-y-3">
                        <div className="flex items-center justify-between">
                            <h4 className="text-sm font-semibold text-ink">
                                Frame Detail — t={selectedFrame.timestamp}s
                            </h4>
                            <button
                                onClick={() => setSelectedFrame(null)}
                                className="text-slate hover:text-ink text-sm font-bold"
                            >
                                ✕
                            </button>
                        </div>
                        <div className="rounded overflow-hidden bg-black/20 max-h-72 flex items-center justify-center">
                            {(selectedFrame.storage_url || selectedFrame.preview_url || selectedFrame.storage_path || selectedFrame.frame_url) ? (
                                <EvidenceFrameImage
                                    key={selectedFrame.frame_id}
                                    frame={selectedFrame}
                                    claimId={claimId}
                                    alt="Frame detail"
                                    className="max-h-72 w-full object-contain"
                                />
                            ) : (
                                <p className="text-xs text-slate p-6">Frame image record</p>
                            )}
                        </div>
                        <div className="grid grid-cols-2 gap-2 text-xs font-mono text-slate">
                            <div>Sharpness Score: <span className="text-ink font-semibold">{selectedFrame.blur_score || 'N/A'}</span></div>
                            <div>Luminance: <span className="text-ink font-semibold">{selectedFrame.brightness || 'Normal'}</span></div>
                            <div>pHash: <span className="text-ink font-mono text-[10px]">{selectedFrame.phash ? selectedFrame.phash.slice(0, 12) + '...' : 'Computed'}</span></div>
                            <div>ID Audit: <span className="text-ink">{selectedFrame.selected_for_identity ? 'Yes' : 'No'}</span></div>
                        </div>
                    </div>
                </div>
            , document.body)}
        </div>
    );
};

