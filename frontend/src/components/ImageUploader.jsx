import React, { useState } from 'react';
import { UploadCloud, CheckCircle, Loader2 } from 'lucide-react';

export const ImageUploader = ({ onUpload, isProcessing }) => {
    const [dragOver, setDragOver] = useState(false);
    const [preview, setPreview] = useState(null);

    const handleFileChange = (file) => {
        if (!file) return;
        const url = URL.createObjectURL(file);
        setPreview(url);
        if (onUpload) {
            onUpload(file);
        }
    };

    const handleDrop = (e) => {
        e.preventDefault();
        setDragOver(false);
        if (e.dataTransfer.files && e.dataTransfer.files[0]) {
            handleFileChange(e.dataTransfer.files[0]);
        }
    };

    return (
        <div
            onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
            onDragLeave={() => setDragOver(false)}
            onDrop={handleDrop}
            className={`border border-dashed rounded-md p-5 text-center transition-colors ${
                dragOver
                    ? 'border-verify-teal bg-verify-teal-light'
                    : 'border-slate-border bg-paper hover:border-slate'
            }`}
        >
            {isProcessing ? (
                <div className="flex flex-col items-center justify-center py-4 gap-2.5">
                    <Loader2 className="w-6 h-6 animate-spin text-verify-teal" />
                    <div>
                        <p className="text-sm font-medium text-ink">Analyzing evidence file</p>
                        <p className="text-xs text-slate mt-0.5">Validating image integrity and claim defect evidence</p>
                    </div>
                </div>
            ) : preview ? (
                <div className="flex flex-col items-center gap-2.5">
                    <div className="relative rounded-md overflow-hidden border border-slate-border max-h-48 w-full">
                        <img src={preview} alt="Selected evidence" className="object-cover h-40 w-full" />
                        <div className="absolute top-2 right-2 bg-verify-teal text-white rounded p-1">
                            <CheckCircle className="w-3.5 h-3.5" />
                        </div>
                    </div>
                    <span className="text-xs text-slate">Evidence file attached for verification</span>
                </div>
            ) : (
                <label className="cursor-pointer flex flex-col items-center justify-center gap-2 py-2">
                    <div className="w-9 h-9 rounded-md bg-surface border border-slate-border flex items-center justify-center text-verify-teal">
                        <UploadCloud className="w-4 h-4" />
                    </div>
                    <div>
                        <p className="text-sm font-medium text-ink">
                            Click to upload defect image or drag and drop
                        </p>
                        <p className="text-xs text-slate mt-0.5">
                            JPEG, PNG, WEBP — preserves original metadata
                        </p>
                    </div>
                    <input
                        type="file"
                        accept="image/*"
                        className="hidden"
                        onChange={(e) => e.target.files && handleFileChange(e.target.files[0])}
                    />
                </label>
            )}
        </div>
    );
};
