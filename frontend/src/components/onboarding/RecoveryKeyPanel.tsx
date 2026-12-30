import { useState } from "react";
import { Icon } from "../Icon";
import { Button } from "../Button";

export function RecoveryKeyPanel({
  recoveryKey,
  onContinue,
  continueLabel = "I've saved it — Continue",
  title = "Save your recovery key",
  subtitle = "This key is shown only once. Store it somewhere safe in case you forget your local password or PIN.",
  requireAck = true,
  compact = false,
}: {
  recoveryKey: string;
  onContinue?: () => void;
  continueLabel?: string;
  title?: string;
  subtitle?: string;
  requireAck?: boolean;
  compact?: boolean;
}) {
  const [copied, setCopied] = useState(false);
  const [downloaded, setDownloaded] = useState(false);
  const [acked, setAcked] = useState(!requireAck);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(recoveryKey);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      /* clipboard blocked */
    }
  };

  const handleDownload = () => {
    const content = [
      "DevSLM Local Recovery Key",
      "=========================",
      "",
      `Recovery Key: ${recoveryKey}`,
      `Created:      ${new Date().toISOString()}`,
      "",
      "Keep this key offline in a password manager or safe location.",
      "Because DevSLM runs locally with no cloud account, this key is the",
      "only non-destructive way to reset a forgotten local password or PIN.",
      "Using it replaces it with a new recovery key automatically.",
      "",
    ].join("\n");
    const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "devslm-recovery-key.txt";
    a.click();
    URL.revokeObjectURL(url);
    setDownloaded(true);
  };

  return (
    <div className={compact ? "flex flex-col gap-3" : "flex flex-col items-center text-center"}>
      {!compact && (
        <>
          <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-ayellow/25 bg-ayellow/10 text-ayellow shadow-[0_0_24px_rgba(241,240,160,0.16)]">
            <Icon name="key" size={22} />
          </div>
          <h2 className="text-2xl font-semibold tracking-[-0.025em] text-fg">{title}</h2>
          <p className="mt-2 max-w-[380px] text-sm leading-relaxed text-slate-400">{subtitle}</p>
        </>
      )}

      <div
        className={`${compact ? "" : "mt-6"} w-full rounded-2xl border border-white/[0.11] bg-white/[0.03] p-4 backdrop-blur-xl`}
      >
        <div className="rounded-xl border border-ayellow/20 bg-black/60 px-4 py-3.5 text-center font-mono text-[15px] font-medium tracking-[0.14em] text-ayellow select-all sm:text-base">
          {recoveryKey}
        </div>
        <div className="mt-3 flex items-center justify-center gap-2">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            icon={copied ? "check" : "copy"}
            onClick={handleCopy}
          >
            {copied ? "Copied" : "Copy key"}
          </Button>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            icon={downloaded ? "check" : "download"}
            onClick={handleDownload}
          >
            {downloaded ? "Downloaded" : "Download .txt"}
          </Button>
        </div>
      </div>

      <div
        className={`${compact ? "" : "mt-4"} flex w-full items-start gap-2.5 rounded-xl border border-white/[0.08] bg-white/[0.02] px-3.5 py-3 text-left text-xs leading-relaxed text-slate-400`}
      >
        <Icon name="info" size={14} className="mt-0.5 shrink-0 text-slate-400" />
        <span>
          DevSLM has no email or cloud recovery. If you lose both your password/PIN and this key,
          regaining access requires resetting local security and reconnecting GitHub.
        </span>
      </div>

      {requireAck && onContinue && (
        <label className="mt-5 flex w-full cursor-pointer items-center gap-2.5 rounded-xl border border-white/[0.08] bg-white/[0.02] px-3.5 py-2.5 text-left text-xs text-slate-300 transition-colors hover:bg-white/[0.04]">
          <input
            type="checkbox"
            checked={acked}
            onChange={(e) => setAcked(e.target.checked)}
            className="h-4 w-4 rounded border-white/20 bg-black text-alav accent-[#c9d0ec]"
          />
          <span>I saved this recovery key somewhere safe</span>
        </label>
      )}

      {onContinue && (
        <Button
          type="button"
          variant="primary"
          size="md"
          className="mt-4 h-11 w-full rounded-[12px]"
          iconRight="arrow-right"
          disabled={!acked}
          onClick={onContinue}
        >
          {continueLabel}
        </Button>
      )}
    </div>
  );
}

