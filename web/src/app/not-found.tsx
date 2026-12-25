import Link from "next/link";
import { Compass } from "lucide-react";

export default function NotFound() {
  return (
    <div className="mx-auto flex min-h-[60vh] max-w-lg items-center justify-center">
      <div className="panel panel-pad edge-glow w-full text-center">
        <div className="mx-auto mb-4 grid h-12 w-12 place-items-center rounded-2xl bg-brand/10 text-brand">
          <Compass className="h-6 w-6" />
        </div>
        <p className="eyebrow">404</p>
        <h1 className="gradient-text-animated mt-1 text-xl font-semibold tracking-tight">
          Page not found
        </h1>
        <p className="mt-2 text-sm text-muted">
          The page you&apos;re looking for doesn&apos;t exist or has moved.
        </p>
        <Link href="/" className="btn btn-primary mt-5">
          Back to Command Center
        </Link>
      </div>
    </div>
  );
}
