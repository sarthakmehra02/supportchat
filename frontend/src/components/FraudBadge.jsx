import React from 'react';
import { ShieldAlert, ShieldCheck, Camera, ScanLine, AlertCircle } from 'lucide-react';

export const FraudBadge = ({ score = 0, vision = {}, exif = {}, flags = [], videoEvidence = null }) => {
    const isVideo = Boolean(videoEvidence || vision.video_verified);
    const frames = videoEvidence?.frames_summary || [];
    const risk = videoEvidence?.ai_content_risk || {};
    const metadataSources = exif.Videos?.length ? exif.Videos : [exif];
    const successfulVideoAI = risk.evaluated === true && Number.isFinite(risk.median_synthetic_score)
        && (risk.status === 'COMPLETED' || risk.frame_breakdowns?.some(f => ['PASS', 'FAIL'].includes(f.sightengine_status)));
    const average = (key) => {
        const values = frames.map(f => f[key]).filter(v => typeof v === 'number' && Number.isFinite(v));
        return values.length ? (values.reduce((a, b) => a + b, 0) / values.length).toFixed(1) : 'Not recorded';
    };
    let riskLevel = 'LOW';
    let scoreStyles = 'bg-status-approved/10 text-status-approved border-status-approved/25';
    let barColor = 'bg-status-approved';

    if (score >= 30 && score <= 70) {
        riskLevel = 'MEDIUM';
        scoreStyles = 'bg-status-review/10 text-status-review border-status-review/25';
        barColor = 'bg-status-review';
    } else if (score > 70) {
        riskLevel = 'HIGH';
        scoreStyles = 'bg-status-rejected/10 text-status-rejected border-status-rejected/25';
        barColor = 'bg-status-rejected';
    }

    return (
        <div className="ledger-card p-5 space-y-4">
            {/* Header */}
            <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                    <ShieldAlert className="w-4 h-4 text-slate" />
                    <h4 className="text-sm font-medium text-ink">Risk & Forensics Assessment</h4>
                </div>
                <div className={`px-2 py-0.5 rounded text-xs font-mono font-medium border flex items-center gap-1.5 ${scoreStyles}`}>
                    {score > 70 ? <ShieldAlert className="w-3 h-3" /> : <ShieldCheck className="w-3 h-3" />}
                    <span>{riskLevel} RISK</span>
                    <span>{score}/100</span>
                </div>
            </div>

            {/* Score Progress Bar */}
            <div className="space-y-1">
                <div className="w-full h-1.5 bg-paper border border-slate-border rounded overflow-hidden">
                    <div
                        className={`h-full transition-all ${barColor}`}
                        style={{ width: `${score}%` }}
                    />
                </div>
                <div className="flex justify-between text-[11px] font-mono text-slate">
                    <span>0 (nominal)</span>
                    <span>100 (high risk)</span>
                </div>
            </div>

            {/* Analysis Layers Grid */}
            {isVideo ? (
                <div className="bg-paper border border-slate-border p-3 rounded-md space-y-2 text-xs">
                    <div className="font-medium text-ink">Video evidence assessment</div>
                    <p className="text-slate">Camera metadata comes from the original upload. Missing camera or GPS metadata is not treated as evidence of fraud for video.</p>
                    <dl className="grid grid-cols-2 gap-2 font-mono">
                        <div><dt>Frames extracted</dt><dd>{frames.length}</dd></div>
                        <div><dt>Average sharpness</dt><dd>{average('blur_score')}</dd></div>
                        <div><dt>Average brightness</dt><dd>{average('brightness')}</dd></div>
                        <div><dt>Evidence confidence</dt><dd>{videoEvidence?.evidence_confidence || vision.confidence || 'Unknown'}</dd></div>
                        <div><dt>AI defect assessment</dt><dd>MODEL: {risk.vlm_defect_verified || 'UNKNOWN'}</dd></div>
                        <div><dt>NVIDIA VLM assessment</dt><dd>{risk.vlm_manipulation === 'YES' ? 'Manipulation detected' : risk.vlm_manipulation === 'NO' ? 'No manipulation detected' : 'Inconclusive'}</dd></div>
                    </dl>
                    {metadataSources.map((metadata, index) => (
                        <div key={metadata.video_id || index} className="border-t border-slate-border pt-2 space-y-1">
                            <div className="font-medium text-ink">Original video metadata{metadataSources.length > 1 ? ` — ${index + 1}` : ''}</div>
                            <div className="break-words">Device: {[metadata.Make, metadata.Model].filter(Boolean).join(' ') || 'Not recorded'}</div>
                            <div className="break-words">Recorded: {metadata.DateTime || 'Not recorded'}</div>
                            <div>GPS: {metadata.HasGPS ? 'Present in original metadata' : 'Not recorded'}</div>
                            {metadata.Status && <div className="text-slate">Metadata status: {metadata.Status}</div>}
                        </div>
                    ))}
                </div>
            ) : <div className="grid grid-cols-2 gap-3">
                {/* Layer 1 - EXIF */}
                <div className="bg-paper border border-slate-border p-3 rounded-md space-y-1">
                    <div className="flex items-center gap-1.5 text-slate text-xs font-medium">
                        <Camera className="w-3 h-3 text-slate" />
                        <span>EXIF Metadata</span>
                    </div>
                    <div className="text-xs text-slate space-y-0.5 font-mono">
                        <div>Device: <span className="text-ink">{exif?.Make || 'N/A'} {exif?.Model || ''}</span></div>
                        <div>Date: <span className="text-ink">{exif?.DateTime || 'Missing'}</span></div>
                        <div>GPS: <span className={exif?.HasGPS ? 'text-status-approved' : 'text-status-review'}>{exif?.HasGPS ? 'Present' : 'None'}</span></div>
                    </div>
                </div>

                {/* Layer 2 - Vision */}
                <div className="bg-paper border border-slate-border p-3 rounded-md space-y-1">
                    <div className="flex items-center gap-1.5 text-slate text-xs font-medium">
                        <ScanLine className="w-3 h-3 text-slate" />
                        <span>Visual Analysis</span>
                    </div>
                    <div className="grid grid-cols-2 gap-x-2 gap-y-0.5 text-xs text-slate font-mono">
                        <div>Light: <span className="text-ink">{vision?.lighting_score !== undefined ? `${vision.lighting_score}` : 'N/A'}</span></div>
                        <div>Texture: <span className="text-ink">{vision?.texture_score !== undefined ? `${vision.texture_score}` : 'N/A'}</span></div>
                        <div>Edge: <span className="text-ink">{vision?.edge_score !== undefined ? `${vision.edge_score}` : 'N/A'}</span></div>
                        <div>BG: <span className="text-ink">{vision?.background_score !== undefined ? `${vision.background_score}` : 'N/A'}</span></div>
                    </div>
                </div>
            </div>}

            {metadataSources.some(metadata => Object.keys(metadata.RawTags || {}).length > 0) && (
                <details className="bg-paper border border-slate-border p-3 rounded-md text-xs">
                    <summary className="cursor-pointer font-medium text-ink">View retained {isVideo ? 'video metadata' : 'EXIF tags'}</summary>
                    {metadataSources.map((metadata, index) => (
                        <div key={metadata.video_id || index} className="mt-2">
                            {metadata.filename && <div className="font-medium break-all">{metadata.filename}</div>}
                            <dl className="space-y-1 mt-1">
                                {Object.entries(metadata.RawTags || {}).map(([key, value]) => (
                                    <div key={key} className="grid grid-cols-2 gap-2 font-mono">
                                        <dt className="text-slate break-all">{key}</dt>
                                        <dd className="text-ink break-all">{String(value)}</dd>
                                    </div>
                                ))}
                            </dl>
                        </div>
                    ))}
                </details>
            )}

            {/* Layer 3 - AI Generation Detection */}
            {vision?.sightengine && vision.sightengine.success && (!isVideo || successfulVideoAI) && (
                <div className="bg-paper border border-slate-border p-3 rounded-md space-y-2">
                    <div className="flex items-center justify-between">
                        <div className="flex items-center gap-1.5 text-xs font-medium text-ink">
                            <ShieldAlert className="w-3.5 h-3.5 text-claim-rust" />
                            <span>Synthetic Generation Inspection</span>
                        </div>
                        <span className={`px-2 py-0.5 rounded text-xs font-mono border ${
                            vision.sightengine.percentage >= 60
                                ? 'bg-status-rejected/10 text-status-rejected border-status-rejected/25'
                                : vision.sightengine.percentage >= 30
                                    ? 'bg-status-review/10 text-status-review border-status-review/25'
                                    : 'bg-status-approved/10 text-status-approved border-status-approved/25'
                        }`}>
                            {vision.sightengine.percentage}% Synthetic Confidence
                        </span>
                    </div>

                    {/* Breakdown */}
                    {vision.sightengine.generators && Object.keys(vision.sightengine.generators).length > 0 && (
                        <div className="text-[11px] text-slate space-y-1 pt-1 border-t border-slate-border">
                            <span>Generator Confidence:</span>
                            <div className="grid grid-cols-3 gap-2 font-mono text-[11px]">
                                {Object.entries(vision.sightengine.generators).map(([gen, val]) => (
                                    <div key={gen} className="bg-surface px-2 py-1 rounded border border-slate-border flex justify-between">
                                        <span className="capitalize">{gen}:</span>
                                        <span className="text-ink font-medium">{Math.round(val * 100)}%</span>
                                    </div>
                                ))}
                            </div>
                        </div>
                    )}
                </div>
            )}

            {/* Anomaly Flags */}
            {flags && flags.length > 0 && (
                <div className="space-y-1.5">
                    <div className="text-xs font-medium text-slate flex items-center gap-1.5">
                        <AlertCircle className="w-3.5 h-3.5 text-status-review" />
                        <span>Flags Recorded ({flags.length})</span>
                    </div>
                    <ul className="space-y-1 bg-amber-50/60 border border-status-review/25 p-2.5 rounded-md">
                        {flags.map((flag, idx) => (
                            <li key={idx} className="flex items-start gap-2 text-xs text-ink">
                                <span className="text-status-review font-bold">•</span>
                                <span>{typeof flag === 'string' ? flag.replace(/Sightengine\s*/gi, '') : flag}</span>
                            </li>
                        ))}
                    </ul>
                </div>
            )}
        </div>
    );
};
