import React from 'react';

export default function ChatBubble({ message, isBuyer }) {
  return (
    <div className={`flex w-full mb-4 ${isBuyer ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-[70%] rounded-2xl px-4 py-3 text-sm ${
        isBuyer 
          ? 'bg-indigo-600 text-white rounded-tr-none' 
          : 'bg-slate-700 text-slate-100 rounded-tl-none border border-slate-600'
      }`}>
        <p className="font-medium text-[11px] opacity-75 mb-1">
          {isBuyer ? 'You' : 'Haggle Agent'}
        </p>
        <p className="whitespace-pre-wrap leading-relaxed">{message}</p>
      </div>
    </div>
  );
}
