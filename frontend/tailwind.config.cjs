/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "var(--bg)",
        surface: "var(--surface)",
        "surface-2": "var(--surface-2)",
        border: "var(--border)",
        "border-bright": "var(--border-bright)",
        text: "var(--text)",
        "text-muted": "var(--text-muted)",
        "text-dim": "var(--text-dim)",
        accent: "var(--accent)",
        "accent-dim": "var(--accent-dim)",
        blue: "var(--blue)",
        red: "var(--red)",
        yellow: "var(--yellow)",
        purple: "var(--purple)"
      },
      fontFamily: {
        display: ["Syne", "system-ui", "sans-serif"],
        body: ["Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"]
      },
      borderRadius: {
        tag: "4px",
        btn: "6px",
        card: "8px",
        panel: "10px"
      },
      boxShadow: {
        glow: "0 0 0 1px rgba(0,229,160,0.15), 0 10px 30px rgba(0,229,160,0.08)",
        panel: "0 12px 40px rgba(6,10,18,0.45)"
      },
      keyframes: {
        fadeUp: {
          "0%": { opacity: "0", transform: "translateY(10px)" },
          "100%": { opacity: "1", transform: "translateY(0)" }
        },
        shimmer: {
          "0%": { backgroundPosition: "-200% 0" },
          "100%": { backgroundPosition: "200% 0" }
        },
        pulseGlow: {
          "0%": { boxShadow: "0 0 0 0 rgba(0,229,160,0.0)" },
          "50%": { boxShadow: "0 0 0 6px rgba(0,229,160,0.15)" },
          "100%": { boxShadow: "0 0 0 0 rgba(0,229,160,0.0)" }
        }
      },
      animation: {
        fadeUp: "fadeUp 0.4s ease both",
        shimmer: "shimmer 1.6s ease infinite",
        pulseGlow: "pulseGlow 2s ease infinite"
      }
    }
  },
  plugins: []
};
