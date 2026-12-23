"use client";

import { useCallback, useEffect, useState } from "react";

import { useStaff } from "@/components/StaffContext";
import AnswersTab from "@/components/training/AnswersTab";
import DocumentsTab from "@/components/training/DocumentsTab";
import GapsTab from "@/components/training/GapsTab";
import InstructionsTab from "@/components/training/InstructionsTab";
import type { AnswerPrefill, Gap, TestOptions } from "@/components/training/shared";
import TestTab from "@/components/training/TestTab";
import { api } from "@/lib/api";

type Tab = "answers" | "gaps" | "documents" | "instructions" | "test";

const TABS: { id: Tab; label: string }[] = [
  { id: "documents", label: "Documents" },
  { id: "answers", label: "Approved answers" },
  { id: "gaps", label: "Unanswered" },
  { id: "instructions", label: "Instructions" },
  { id: "test", label: "Test the bot" },
];

export default function TrainingPage() {
  const staff = useStaff();
  const [tab, setTab] = useState<Tab>("documents");
  const [prefill, setPrefill] = useState<AnswerPrefill | null>(null);
  const [gaps, setGaps] = useState<Gap[] | null>(null);
  const [gapsError, setGapsError] = useState<string | null>(null);
  const [testOptions, setTestOptions] = useState<TestOptions>({ useDrafts: false });

  const loadGaps = useCallback(() => {
    api<{ gaps: Gap[] }>("/staff/training/gaps")
      .then((r) => {
        setGaps(r.gaps);
        setGapsError(null);
      })
      .catch((e) => setGapsError((e as Error).message));
  }, []);

  useEffect(() => {
    if (staff.role === "admin") loadGaps();
  }, [staff.role, loadGaps]);

  if (staff.role !== "admin") {
    return <p className="text-slate-600">Only admins can train the bot.</p>;
  }

  return (
    <div className="max-w-5xl">
      <h1 className="text-2xl font-bold text-brand">Train the bot</h1>
      <p className="mt-1 max-w-3xl text-slate-600">
        Teach the assistant about your company. Upload your policy documents, company information and investor documents (such as annual reports) as PDFs; the bot
        answers customers, prospects and investors only from what you publish and from your approved answers, and says it can&apos;t confirm
        anything else. Every change is recorded in the audit log.
      </p>

      <div role="tablist" className="mt-6 flex flex-wrap gap-1 rounded-xl bg-slate-100 p-1">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition ${
              tab === t.id ? "bg-white text-brand shadow-sm" : "text-slate-600 hover:text-brand"
            }`}
          >
            {t.label}
            {t.id === "gaps" && gaps && gaps.length > 0 && (
              <span className="rounded-full bg-amber-500 px-1.5 text-xs font-bold text-white">{gaps.length}</span>
            )}
          </button>
        ))}
      </div>

      <div className="mt-6">
        {tab === "answers" && (
          <AnswersTab
            key={prefill?.source_message_id ?? "new"}
            prefill={prefill}
            onSaved={() => {
              setPrefill(null);
              loadGaps();
            }}
          />
        )}
        {tab === "gaps" && (
          <GapsTab
            gaps={gaps}
            error={gapsError}
            onChanged={loadGaps}
            onAnswer={(g) => {
              setPrefill({ question: g.question, source_message_id: g.message_id });
              setTab("answers");
            }}
          />
        )}
        {tab === "documents" && (
          <DocumentsTab
            onTestDrafts={() => {
              setTestOptions({ ...testOptions, useDrafts: true });
              setTab("test");
            }}
          />
        )}
        {tab === "instructions" && (
          <InstructionsTab
            onTest={(text) => {
              setTestOptions({ ...testOptions, instructions: text });
              setTab("test");
            }}
          />
        )}
        {tab === "test" && <TestTab options={testOptions} setOptions={setTestOptions} />}
      </div>
    </div>
  );
}
