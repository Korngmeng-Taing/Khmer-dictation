/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Inter"', '"Noto Sans Khmer"', '"Khmer OS Siemreap"', "system-ui", "sans-serif"],
        khmer: ['"Noto Sans Khmer"', '"Khmer OS Siemreap"', '"Leelawadee UI"', "sans-serif"],
      },
    },
  },
  plugins: [],
};
