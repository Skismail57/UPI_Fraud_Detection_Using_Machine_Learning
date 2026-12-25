"use client";

import { useState } from "react";
import { AlertTriangle, Loader2, ScanSearch, ShieldCheck } from "lucide-react";
import { useScamCheck } from "@/lib/hooks";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { Badge, type Tone } from "@/components/ui/Badge";
import { cn, riskTone } from "@/lib/utils";

const EXAMPLES: { label: string; text: string }[] = [
  {
    label: "English · digital arrest",
    text: "This is CBI Cyber Cell. A parcel in your name was seized with illegal items. To avoid immediate arrest you must transfer ₹50,000 to the verification account below and share the OTP. Do not inform anyone or legal action will follow.",
  },
  {
    label: "Hindi · KYC expiry",
    text: "प्रिय ग्राहक, आपका बैंक KYC आज समाप्त हो गया है। खाता बंद होने से बचाने के लिए तुरंत इस लिंक पर क्लिक करके अपना KYC अपडेट करें और OTP साझा करें।",
  },
  {
    label: "Hinglish · scan to receive",
    text: "Congratulations! Aapka ₹10,000 cashback ready hai. Paise receive karne ke liye ye QR code scan karo aur apna UPI PIN daalo. Jaldi karo, offer sirf aaj ke liye hai.",
  },
  {
    label: "English · refund link",
    text: "Dear user, your UPI account will be blocked today. Click http://bit.ly/upi-verify-now to complete verification and re-enter your UPI PIN to receive the refund.",
  },
];

const VERDICT_TONE: Record<string, Tone> = {
  safe: "success",
  suspicious: "warning",
  scam: "danger",
};

const LANG_LABEL: Record<string, string> = {
  en: "English",
  hi: "Hindi (Devanagari)",
  hinglish: "Hinglish (romanised)",
};

export default function ScamCheckerPage() {
  const [text, setText] = useState("");
  const check = useScamCheck();
  const result = check.data;

  const run = () => {
    if (text.trim()) check.mutate(text.trim());
  };

  return (
    <>
      <PageHeader
        eyebrow="Investigate"
        title="Scam Checker"
        description="Paste a suspicious SMS, payment note or chat message — the checker detects fraud intent across English, Hindi and Hinglish."
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card title="Message to analyse">
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Paste the SMS / WhatsApp message / payment note here…"
            rows={8}
            className="input min-h-[180px] resize-y"
          />

          <div className="mt-3 flex flex-wrap gap-2">
            {EXAMPLES.map((ex) => (
              <button
                key={ex.label}
                type="button"
                onClick={() => setText(ex.text)}
                className="btn btn-ghost px-2.5 py-1 text-[11px]"
              >
                {ex.label}
              </button>
            ))}
          </div>

          <div className="mt-4 flex items-center gap-3">
            <button
              type="button"
              className={cn("btn btn-primary", check.isPending && "opacity-70")}
              disabled={check.isPending || !text.trim()}
              onClick={run}
            >
              {check.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <ScanSearch className="h-4 w-4" />
              )}
              Check message
            </button>
            {text && (
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => {
                  setText("");
                  check.reset();
                }}
              >
                Clear
              </button>
            )}
            {check.isError && (
              <span className="text-xs text-danger">Backend unreachable.</span>
            )}
          </div>
        </Card>

        <Card title="Verdict">
          {!result ? (
            <div className="flex flex-col items-center justify-center gap-2 py-16 text-center">
              <ShieldCheck className="h-8 w-8 text-faint" />
              <p className="text-sm text-muted">No message analysed yet.</p>
              <p className="text-xs text-faint">
                Paste a message and run the checker to see the verdict.
              </p>
            </div>
          ) : (
            <div className="space-y-5">
              <div className="flex flex-wrap items-center gap-3">
                <Badge tone={VERDICT_TONE[result.verdict] ?? "muted"} icon={AlertTriangle}>
                  {result.verdict}
                </Badge>
                <Badge tone="muted">
                  language: {LANG_LABEL[result.language] ?? result.language}
                </Badge>
                <span className="ml-auto font-mono text-lg text-ink">
                  {(result.risk * 100).toFixed(0)}%
                </span>
              </div>

              <div>
                <div className="mb-1.5 flex justify-between text-[11px]">
                  <span className="eyebrow">Risk score</span>
                  <span className="text-faint">0 – 100%</span>
                </div>
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-line/5">
                  <div
                    className={cn(
                      "h-full rounded-full transition-all duration-500",
                      result.risk >= 0.7
                        ? "bg-danger"
                        : result.risk >= 0.4
                          ? "bg-warning"
                          : "bg-success",
                    )}
                    style={{ width: `${Math.round(result.risk * 100)}%` }}
                  />
                </div>
                <p className="mt-1 text-[11px] text-faint">
                  {riskTone(result.risk) === "danger"
                    ? "High risk — treat as a scam."
                    : riskTone(result.risk) === "warning"
                      ? "Elevated risk — verify before acting."
                      : "Low risk — no strong fraud signals."}
                </p>
              </div>

              <div>
                <p className="eyebrow mb-2">Detected signals</p>
                {result.signals.length === 0 ? (
                  <p className="text-sm text-faint">No fraud signals detected.</p>
                ) : (
                  <ul className="flex flex-wrap gap-2">
                    {result.signals.map((s) => (
                      <li
                        key={s.code}
                        className="chip border-warning/25 bg-warning/10 text-warning"
                        title={s.code}
                      >
                        <AlertTriangle className="h-3 w-3" />
                        {s.label}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div>
                <p className="eyebrow mb-2">Matched tokens</p>
                {result.matched.length === 0 ? (
                  <p className="text-sm text-faint">—</p>
                ) : (
                  <ul className="flex flex-wrap gap-1.5">
                    {result.matched.map((m) => (
                      <li
                        key={m}
                        className="chip border-line/10 bg-line/5 font-mono text-muted"
                      >
                        {m}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}
        </Card>
      </div>
    </>
  );
}
