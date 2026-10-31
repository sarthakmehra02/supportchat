import React from 'react';
import { StatusBadge } from './StatusBadge';
import { ShoppingBag, AlertTriangle } from 'lucide-react';

export const ClaimCard = ({ claim, isSelected, onClick }) => {
    const isFraudHigh = claim.fraud_score > 50;

    return (
        <div
            onClick={onClick}
            className={`p-3.5 rounded-md cursor-pointer transition-colors border relative ${
                isSelected
                    ? 'bg-surface border-agent-blue text-ink'
                    : 'bg-surface border-slate-border hover:bg-slate-hover text-ink'
            }`}
        >
            {/* Left accent indicator for selected */}
            {isSelected && (
                <div className="absolute left-0 top-2 bottom-2 w-1 rounded-r bg-agent-blue" />
            )}

            <div className="flex flex-col gap-2 mb-1.5 pl-1.5 min-w-0">
                <span className="text-xs font-mono text-slate break-all" title={claim.id}>
                    #{claim.id}
                </span>
                <div className="flex flex-wrap items-center gap-1.5">
                    {(claim.video_evidence || (claim.videos && claim.videos.length > 0)) && (
                        <span className="inline-flex items-center gap-1 text-[10px] font-mono text-verify-teal bg-teal-50 px-1.5 py-0.5 rounded border border-teal-200" title="Includes multi-video evidence frames">
                            📹 Video
                        </span>
                    )}
                    {claim.locked_by && (
                        <span className="inline-flex items-center gap-1 text-[10px] font-mono px-1.5 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200" title={`Locked by ${claim.locked_by}`}>
                            🔒 {claim.locked_by.split(' ')[0]}
                        </span>
                    )}
                    <StatusBadge status={claim.status} />
                </div>
            </div>


            <h3 className="text-sm font-medium text-ink line-clamp-1 mb-1.5 pl-1.5">
                {claim.product_name || 'Product Refund Claim'}
            </h3>

            <div className="flex items-center gap-1.5 text-xs text-slate mb-2.5 pl-1.5">
                <ShoppingBag className="w-3 h-3 text-slate/70 shrink-0" />
                <span className="font-mono text-[11px] min-w-0 break-all" title={claim.order_id}>{claim.order_id}</span>
            </div>

            <div className="flex items-center justify-between text-xs pt-2 border-t border-slate-border pl-1.5">
                <div className="flex items-center gap-1">
                    <AlertTriangle className={`w-3 h-3 ${isFraudHigh ? 'text-status-rejected' : 'text-slate'}`} />
                    <span className={`text-[11px] font-mono ${isFraudHigh ? 'text-status-rejected font-medium' : 'text-slate'}`}>
                        Risk: {claim.fraud_score}/100
                    </span>
                </div>
                <span className="font-mono text-xs font-medium text-ink">
                    ₹{claim.refund_amount ? Number(claim.refund_amount).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '14,999.00'}
                </span>
            </div>
        </div>
    );
};
