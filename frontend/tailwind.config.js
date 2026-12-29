/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        jai: {
          red: "#C8102E",
          dark: "#0F172A",
          slate: "#1E293B",
          accent: "#38BDF8",
        },
      },
    },
  },
  plugins: [],
};
