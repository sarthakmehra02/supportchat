import React from 'react';
import { FileText, ShieldCheck, CheckCircle2 } from 'lucide-react';

const STEPS = [
    { icon: FileText, label: 'Claim Details' },
    { icon: ShieldCheck, label: 'Verification' },
    { icon: CheckCircle2, label: 'Resolution' },
];

export const StateProgressBar = ({ currentState = 'GREETING' }) => {
    let step = 1;
    if (['REQUEST_PHOTO', 'POLICY_CHECK'].includes(currentState)) step = 2;
    if (['RESOLUTION'].includes(currentState)) step = 3;

    return (
        <div className="bg-surface border-b border-slate-border px-6 py-2.5">
            <div className="max-w-2xl mx-auto flex items-center justify-between">
                {STEPS.map((s, idx) => {
                    const stepNum = idx + 1;
                    const isActive = stepNum <= step;
                    const isCurrent = stepNum === step;
                    const Icon = s.icon;

                    return (
                        <React.Fragment key={s.label}>
                            <div className="flex items-center gap-2">
                                <div className={`w-6 h-6 rounded flex items-center justify-center shrink-0 border transition-all ${
                                    isActive
                                        ? 'bg-verify-teal border-verify-teal text-white'
                                        : 'bg-paper border-slate-border text-slate'
                                }`}>
                                    <Icon className="w-3.5 h-3.5" />
                                </div>
                                <span className={`text-xs ${
                                    isCurrent 
                                        ? 'font-medium text-ink' 
                                        : isActive 
                                            ? 'text-slate' 
                                            : 'text-slate/60'
                                }`}>
                                    {s.label}
                                </span>
                            </div>
                            {idx < STEPS.length - 1 && (
                                <div className={`flex-1 h-px mx-4 ${
                                    step > stepNum ? 'bg-verify-teal' : 'bg-slate-border'
                                }`} />
                            )}
                        </React.Fragment>
                    );
                })}
            </div>
        </div>
    );
};
