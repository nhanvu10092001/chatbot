/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useEffect } from 'react';
import { X, Sliders, HelpCircle } from 'lucide-react';
import { ModelConfig } from '../types';

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  config: ModelConfig;
  onSaveConfig: (newConfig: ModelConfig) => void;
}

export default function SettingsModal({
  isOpen,
  onClose,
  config,
  onSaveConfig,
}: SettingsModalProps) {
  const [systemInstruction, setSystemInstruction] = useState(config.systemInstruction);
  const [temperature, setTemperature] = useState(config.temperature);
  const [topP, setTopP] = useState(config.topP || 0.95);
  const [topK, setTopK] = useState(config.topK || 40);

  useEffect(() => {
    if (isOpen) {
      setSystemInstruction(config.systemInstruction);
      setTemperature(config.temperature);
      setTopP(config.topP || 0.95);
      setTopK(config.topK || 40);
    }
  }, [isOpen, config]);

  if (!isOpen) return null;

  const handleSave = () => {
    onSaveConfig({
      systemInstruction: systemInstruction.trim(),
      temperature,
      topP,
      topK,
    });
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#141413]/35 backdrop-blur-[2px] transition-opacity duration-200 font-sans">
      <div
        className="relative w-full max-w-xl bg-[#FAF9F5] border border-[#DCD4C2] rounded-2xl shadow-[0_16px_48px_rgba(20,20,19,0.16)] overflow-hidden flex flex-col max-h-[90vh] text-[#141413]"
        id="settings-modal"
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 bg-[#F5F4ED] border-b border-[#E5E0D6]">
          <div className="flex items-center gap-2.5">
            <Sliders className="w-4 h-4 text-[#c96442]" />
            <h2 className="font-serif text-lg font-medium text-[#141413]">
              Settings &amp; Model Preferences
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-[#5b5950] hover:text-[#141413] hover:bg-[#EAE4D3] p-1.5 rounded-lg transition cursor-pointer"
            id="close-settings-btn"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Scrollable Content */}
        <div className="p-6 overflow-y-auto space-y-6 flex-1 bg-[#FAF9F5]">
          {/* Section 1: System Instruction */}
          <div className="space-y-2.5 pb-6 border-b border-[#E5E0D6]">
            <div className="flex items-center justify-between text-[#141413] font-medium text-sm">
              <h3>Custom System Instructions</h3>
              <span title="Defines the role, response style, and answer format for Claude.">
                <HelpCircle className="w-4 h-4 text-[#8a8780] hover:text-[#141413] transition cursor-help" />
              </span>
            </div>

            <p className="text-xs text-[#5b5950]">
              What would you like Claude to know about you or how it should format its responses?
            </p>

            <textarea
              placeholder="Example: Write concise, well-structured answers with clear examples..."
              value={systemInstruction}
              onChange={(e) => setSystemInstruction(e.target.value)}
              className="w-full h-28 bg-white border border-[#E5E0D6] focus:border-[#c96442] rounded-xl px-3.5 py-2.5 text-sm text-[#141413] placeholder:text-[#8a8780] focus:outline-none transition resize-none leading-relaxed"
              id="system-instruction-textarea"
            />
          </div>

          {/* Section 2: Hyperparameters */}
          <div className="space-y-4">
            <h3 className="text-sm font-medium text-[#141413]">Sampling Parameters</h3>

            {/* Temperature */}
            <div className="space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="text-[#3d3a35] font-medium">
                  Temperature: {temperature.toFixed(1)}
                </span>
                <span className="text-[#8a8780]">Precise (0.0) — Creative (2.0)</span>
              </div>
              <input
                type="range"
                min="0"
                max="2"
                step="0.1"
                value={temperature}
                onChange={(e) => setTemperature(parseFloat(e.target.value))}
                className="w-full cursor-pointer"
                id="temperature-slider"
              />
            </div>

            {/* Top P and Top K */}
            <div className="grid grid-cols-2 gap-4 pt-2">
              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-[#3d3a35] font-medium">Top P: {topP.toFixed(2)}</span>
                </div>
                <input
                  type="range"
                  min="0"
                  max="1"
                  step="0.05"
                  value={topP}
                  onChange={(e) => setTopP(parseFloat(e.target.value))}
                  className="w-full cursor-pointer"
                  id="topp-slider"
                />
              </div>

              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-[#3d3a35] font-medium">Top K: {topK}</span>
                </div>
                <input
                  type="range"
                  min="1"
                  max="100"
                  step="1"
                  value={topK}
                  onChange={(e) => setTopK(parseInt(e.target.value))}
                  className="w-full cursor-pointer"
                  id="topk-slider"
                />
              </div>
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="flex justify-end gap-2.5 px-6 py-4 bg-[#F5F4ED] border-t border-[#E5E0D6]">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 bg-white hover:bg-[#EAE4D3]/60 border border-[#DCD4C2] text-[#3d3a35] text-xs font-medium rounded-xl transition cursor-pointer"
            id="cancel-settings-btn"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={handleSave}
            className="px-4 py-2 bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium rounded-xl transition cursor-pointer"
            id="save-settings-btn"
          >
            Save changes
          </button>
        </div>
      </div>
    </div>
  );
}
