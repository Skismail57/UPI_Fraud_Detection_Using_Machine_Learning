import { Loader2 } from "lucide-react";

export default function Loading() {
  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <div className="panel panel-pad edge-glow flex flex-col items-center gap-3">
        <Loader2 className="h-6 w-6 animate-spin text-brand" />
        <p className="text-sm text-muted">Loading…</p>
      </div>
    </div>
  );
}
