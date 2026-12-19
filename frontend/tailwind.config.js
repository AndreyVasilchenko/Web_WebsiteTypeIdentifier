/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'],
        display: ['Poppins', 'Inter', 'system-ui', 'sans-serif'],
      },
      boxShadow: {
        card: '0 18px 45px -25px rgba(15, 23, 42, 0.35)',
        glow: '0 20px 60px -20px rgba(99, 102, 241, 0.55)',
      },
    },
  },
  plugins: [],
}
