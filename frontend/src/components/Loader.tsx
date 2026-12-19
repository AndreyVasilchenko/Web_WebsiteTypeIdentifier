import { AnimatePresence, motion } from 'framer-motion'

interface LoaderProps {
  visible: boolean
}

/** Глобальный лоадер на время анализа сайта. */
export function Loader({ visible }: LoaderProps) {
  return (
    <AnimatePresence>
      {visible && (
        <motion.div
          className="fixed inset-0 z-50 flex flex-col items-center justify-center gap-5 bg-slate-950/45 px-6 backdrop-blur-sm"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          role="status"
          aria-live="polite"
        >
          <motion.div
            className="h-16 w-16 rounded-full border-4 border-white/25 border-t-white"
            animate={{ rotate: 360 }}
            transition={{ repeat: Infinity, duration: 0.9, ease: 'linear' }}
          />
          <p className="font-display text-xl font-semibold text-white">Анализируем сайт...</p>
          <p className="max-w-sm text-center text-sm leading-relaxed text-white/70">
            Агент скачивает страницу, составляет план и проходит по шагам — обычно это
            занимает 1–3 минуты.
          </p>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
