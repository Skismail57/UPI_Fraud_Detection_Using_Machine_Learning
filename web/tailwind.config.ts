import type { Config } from "tailwindcss";

/**
 * Bank-grade operations console theme.
 *
 * Colours are driven by CSS custom properties so the same semantic token names
 * resolve to the dark (default) or light palette. See src/app/globals.css for
 * the `:root` (dark) and `[data-theme="light"]` variable definitions.
 */
const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        base: "rgb(var(--c-base) / <alpha-value>)",
        surface: "rgb(var(--c-surface) / <alpha-value>)",
        elevated: "rgb(var(--c-elevated) / <alpha-value>)",
        panel: "rgb(var(--c-panel) / <alpha-value>)",
        // `line` replaces raw white for hairlines/dividers so light theme stays subtle
        line: "rgb(var(--c-line) / <alpha-value>)",
        hairline: "rgb(var(--c-line) / <alpha-value>)",
        ink: "rgb(var(--c-ink) / <alpha-value>)",
        muted: "rgb(var(--c-muted) / <alpha-value>)",
        faint: "rgb(var(--c-faint) / <alpha-value>)",
        // Primary action colour = royal blue (#2563EB)
        brand: {
          DEFAULT: "rgb(var(--c-brand) / <alpha-value>)",
          soft: "rgb(var(--c-brand-soft) / <alpha-value>)",
          glow: "rgb(var(--c-brand-glow) / <alpha-value>)",
          deep: "rgb(var(--c-brand-deep) / <alpha-value>)",
          royal: "rgb(var(--c-brand-deep) / <alpha-value>)",
        },
        // Risk semantics
        success: "rgb(var(--c-success) / <alpha-value>)",
        warning: "rgb(var(--c-warning) / <alpha-value>)",
        danger: "rgb(var(--c-danger) / <alpha-value>)",
      },
      fontFamily: {
        sans: ["var(--font-plex-sans)", "system-ui", "sans-serif"],
        mono: ["var(--font-plex-mono)", "ui-monospace", "monospace"],
      },
      backgroundImage: {
        // Theme-driven so light swaps to indigo→purple (see globals.css vars)
        "brand-grad": "var(--grad-brand)",
        "brand-grad-soft": "var(--grad-brand-soft)",
        "royal-grad":
          "linear-gradient(135deg, #1E3A8A 0%, #2563EB 60%, #3B82F6 100%)",
        "electric-grad":
          "linear-gradient(135deg, #22D3EE 0%, #38BDF8 50%, #2563EB 100%)",
        "aurora-grad":
          "linear-gradient(115deg, #1E3A8A 0%, #2563EB 22%, #38BDF8 48%, #60A5FA 68%, #1D4ED8 100%)",
        "sheen":
          "linear-gradient(100deg, transparent 20%, rgba(255,255,255,0.55) 50%, transparent 80%)",
      },
      boxShadow: {
        glass:
          "0 10px 40px -20px rgba(2, 8, 30, 0.75), inset 0 1px 0 rgba(255,255,255,0.08)",
        glow: "0 0 0 1px rgba(56,189,248,0.4), 0 0 34px -6px rgba(37,99,235,0.65)",
        "glow-sm": "0 0 20px -3px rgba(56,189,248,0.5)",
        "glow-lg":
          "0 0 0 1px rgba(96,165,250,0.45), 0 12px 48px -12px rgba(37,99,235,0.7), 0 0 60px -18px rgba(56,189,248,0.55)",
        "inner-glow": "inset 0 1px 0 rgba(255,255,255,0.18)",
      },
      keyframes: {
        pulseRing: {
          "0%": { transform: "scale(0.7)", opacity: "0.75" },
          "100%": { transform: "scale(2.6)", opacity: "0" },
        },
        sweep: { "0%": { transform: "rotate(0deg)" }, "100%": { transform: "rotate(360deg)" } },
        floaty: {
          "0%,100%": { transform: "translateY(0)" },
          "50%": { transform: "translateY(-4px)" },
        },
        marquee: { "0%": { transform: "translateX(0)" }, "100%": { transform: "translateX(-50%)" } },
        riseIn: {
          "0%": { opacity: "0", transform: "translateY(8px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        popIn: {
          "0%": { opacity: "0", transform: "scale(0.94)" },
          "100%": { opacity: "1", transform: "scale(1)" },
        },
        aurora: {
          "0%,100%": { backgroundPosition: "0% 50%" },
          "50%": { backgroundPosition: "100% 50%" },
        },
        shimmer: {
          "0%": { backgroundPosition: "-200% 0" },
          "100%": { backgroundPosition: "200% 0" },
        },
        sheenSweep: {
          "0%": { transform: "translateX(-120%)" },
          "100%": { transform: "translateX(220%)" },
        },
        glowPulse: {
          "0%,100%": { boxShadow: "0 0 0 0 rgba(56,189,248,0.0)" },
          "50%": { boxShadow: "0 0 28px -4px rgba(56,189,248,0.65)" },
        },
        scanline: {
          "0%": { transform: "translateY(-110%)", opacity: "0" },
          "12%": { opacity: "0.9" },
          "100%": { transform: "translateY(120%)", opacity: "0" },
        },
        drift: {
          "0%,100%": { transform: "translate3d(0,0,0)" },
          "50%": { transform: "translate3d(0,-14px,0)" },
        },
        tiltIn: {
          "0%": { opacity: "0", transform: "perspective(900px) rotateX(8deg) translateY(14px)" },
          "100%": { opacity: "1", transform: "perspective(900px) rotateX(0) translateY(0)" },
        },
      },
      animation: {
        pulseRing: "pulseRing 2.6s cubic-bezier(0.4,0,0.6,1) infinite",
        sweep: "sweep 8s linear infinite",
        floaty: "floaty 4s ease-in-out infinite",
        marquee: "marquee 26s linear infinite",
        riseIn: "riseIn 0.4s ease-out both",
        popIn: "popIn 0.35s cubic-bezier(0.2,0.7,0.3,1) both",
        aurora: "aurora 18s ease-in-out infinite",
        shimmer: "shimmer 2.4s linear infinite",
        sheenSweep: "sheenSweep 3.6s ease-in-out infinite",
        glowPulse: "glowPulse 3s ease-in-out infinite",
        scanline: "scanline 4.5s ease-in-out infinite",
        drift: "drift 9s ease-in-out infinite",
        tiltIn: "tiltIn 0.5s cubic-bezier(0.2,0.7,0.3,1) both",
      },
      transitionTimingFunction: {
        swoop: "cubic-bezier(0.2,0.7,0.3,1)",
      },
      backdropBlur: { xs: "2px" },
    },
  },
  plugins: [],
};

export default config;
