import React from 'react';
import { CheckCircle2, XCircle, AlertTriangle, Clock } from 'lucide-react';

export const StatusBadge = ({ status }) => {
    switch (status) {
        case 'auto_approved':
        case 'agent_approved':
        case 'approved':
            return (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-[#1F6F64]/10 text-[#1F6F64] border border-[#1F6F64]/25">
                    <CheckCircle2 className="w-3 h-3" />
                    {status === 'auto_approved' ? 'Auto-Approved' : 'Approved'}
                </span>
            );
        case 'auto_rejected':
        case 'agent_rejected':
        case 'rejected':
            return (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-[#8B3A3A]/10 text-[#8B3A3A] border border-[#8B3A3A]/25">
                    <XCircle className="w-3 h-3" />
                    {status === 'auto_rejected' ? 'Auto-Rejected' : 'Rejected'}
                </span>
            );
        case 'flagged':
            return (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-[#B8860B]/10 text-[#B8860B] border border-[#B8860B]/25">
                    <AlertTriangle className="w-3 h-3" />
                    In Review
                </span>
            );
        default:
            return (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-[#8A8578]/10 text-[#8A8578] border border-[#8A8578]/25">
                    <Clock className="w-3 h-3" />
                    Pending
                </span>
            );
    }
};
