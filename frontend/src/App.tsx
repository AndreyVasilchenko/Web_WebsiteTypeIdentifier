import { useMemo, useState, type FormEvent } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { analyzeSite, getErrorMessage, type AnalyzeResponse } from './api'
import { Loader } from './components/Loader'
import { ResultCard, formatTitle, isExamplesKey } from './components/ResultCard'
import { itemVariants, listVariants } from './motion'

const TYPE_KEYS = ['type', 'site_type', 'sitetype', 'тип']
const REASON_KEYS = ['reason', 'why', 'объяснение']

function normalizeUrl(input: string): string {
  const trimmed = input.trim()
  if (!trimmed) return ''
  return /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`
}

function isValidUrl(value: string): boolean {
  try {
    const parsed = new URL(value)
    return (
      (parsed.protocol === 'http:' || parsed.protocol === 'https:') &&
      parsed.hostname.includes('.')
    )
  } catch {
    return false
  }
}

export default function App() {
  const [url, setUrl] = useState('')
  const [result, setResult] = useState<AnalyzeResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (loading) return

    const candidate = normalizeUrl(url)
    if (!isValidUrl(candidate)) {
      setError('Введите корректную ссылку на сайт, например https://example.com')
      return
    }

    setError(null)
    setResult(null)
    setLoading(true)
    try {
      setResult(await analyzeSite(candidate))
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  const finalEntries = useMemo(
    () => Object.entries(result?.final_analysis ?? {}),
    [result],
  )
  const typeEntry = finalEntries.find(([key]) =>
    TYPE_KEYS.includes(key.toLowerCase()),
  )
  const reasonEntry = finalEntries.find(([key]) =>
    REASON_KEYS.includes(key.toLowerCase()),
  )
  const cardEntries = finalEntries.filter(
    ([key]) => key !== typeEntry?.[0] && key !== reasonEntry?.[0],
  )

  return (
    <div className="relative min-h-screen overflow-hidden">
      <div aria-hidden className="pointer-events-none absolute inset-0 -z-10">
        <div className="absolute -top-40 left-1/2 h-[520px] w-[820px] -translate-x-1/2 rounded-full bg-gradient-to-br from-indigo-200/70 via-sky-100 to-transparent blur-3xl" />
        <div className="absolute bottom-0 right-[-10%] h-[380px] w-[380px] rounded-full bg-fuchsia-200/40 blur-3xl" />
      </div>

      <main className="mx-auto w-full max-w-[800px] px-4 pb-20 pt-12 sm:pt-16">
        <header className="text-center">
          <span className="inline-flex items-center gap-2 rounded-full border border-indigo-200/70 bg-white/70 px-3.5 py-1 text-xs font-semibold uppercase tracking-[0.14em] text-indigo-600 shadow-sm backdrop-blur">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
            AI-агент
          </span>
          <h1 className="mt-5 font-display text-4xl font-bold leading-tight tracking-tight text-slate-900 sm:text-5xl">
            Определитель{' '}
            <span className="bg-gradient-to-r from-indigo-600 via-violet-600 to-sky-500 bg-clip-text text-transparent">
              типа сайта
            </span>
          </h1>
          <p className="mx-auto mt-4 max-w-xl text-base leading-relaxed text-slate-600 sm:text-lg">
            Вставьте ссылку — агент скачает страницу, составит план анализа, пройдёт
            по шагам и объяснит, что это за сайт.
          </p>
        </header>

        <form
          onSubmit={handleSubmit}
          className="mt-9 rounded-3xl border border-white/70 bg-white/80 p-3 shadow-card backdrop-blur sm:p-4"
        >
          <div className="flex flex-col gap-3 sm:flex-row">
            <label htmlFor="site-url" className="sr-only">
              Ссылка на сайт
            </label>
            <input
              id="site-url"
              type="text"
              inputMode="url"
              autoComplete="url"
              placeholder="https://example.com"
              value={url}
              onChange={(event) => setUrl(event.target.value)}
              disabled={loading}
              className="w-full flex-1 rounded-2xl border border-slate-200 bg-white px-4 py-3.5 text-base text-slate-900 placeholder:text-slate-400 focus:border-indigo-400 focus:outline-none focus:ring-4 focus:ring-indigo-100 disabled:opacity-60"
            />
            <motion.button
              type="submit"
              disabled={loading}
              whileHover={{ y: -2 }}
              whileTap={{ scale: 0.98 }}
              className="inline-flex items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-indigo-600 to-violet-600 px-6 py-3.5 font-semibold text-white shadow-glow transition disabled:cursor-not-allowed disabled:opacity-60"
            >
              {loading ? 'Анализ...' : 'Отправить'}
            </motion.button>
          </div>
        </form>

        <AnimatePresence>
          {error && (
            <motion.div
              key="error"
              initial={{ opacity: 0, y: -8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              className="mt-4 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3.5 text-sm text-rose-800"
              role="alert"
            >
              <p className="font-semibold">Не получилось проанализировать сайт</p>
              <p className="mt-1 leading-relaxed">{error}</p>
            </motion.div>
          )}
        </AnimatePresence>

        <AnimatePresence mode="wait">
          {result && (
            <motion.div
              key={result.url}
              initial="hidden"
              animate="show"
              exit={{ opacity: 0 }}
              variants={listVariants}
              className="mt-10 space-y-8"
            >
              <motion.section
                variants={itemVariants}
                className="rounded-2xl border border-slate-200/70 bg-white/70 px-4 py-3 backdrop-blur"
              >
                <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-400">
                  Результат анализа
                </p>
                <a
                  href={result.url}
                  target="_blank"
                  rel="noreferrer"
                  className="mt-1 inline-block break-all text-sm font-medium text-indigo-600 hover:underline"
                >
                  {result.url}
                </a>
              </motion.section>

              {(typeEntry || reasonEntry) && (
                <motion.section
                  variants={itemVariants}
                  className="overflow-hidden rounded-3xl border border-indigo-100 bg-gradient-to-br from-white via-white to-indigo-50/80 p-6 shadow-card sm:p-8"
                >
                  {typeEntry && (
                    <>
                      <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-500">
                        {formatTitle(typeEntry[0])}
                      </p>
                      <p className="mt-2 font-display text-3xl font-bold text-slate-900 sm:text-4xl">
                        {String(typeEntry[1])}
                      </p>
                    </>
                  )}
                  {reasonEntry && (
                    <p
                      className={[
                        'whitespace-pre-line text-base leading-relaxed text-slate-600',
                        typeEntry ? 'mt-4' : '',
                      ].join(' ')}
                    >
                      {String(reasonEntry[1])}
                    </p>
                  )}
                </motion.section>
              )}

              {cardEntries.length > 0 && (
                <div className="grid gap-4 sm:grid-cols-2">
                  {cardEntries.map(([key, value]) => (
                    <ResultCard
                      key={key}
                      title={formatTitle(key)}
                      value={value}
                      example={isExamplesKey(key)}
                    />
                  ))}
                </div>
              )}

              {result.steps.length > 0 && (
                <motion.section
                  variants={itemVariants}
                  className="rounded-3xl border border-slate-200/70 bg-white/80 p-5 shadow-card sm:p-6"
                >
                  <h2 className="font-display text-lg font-semibold text-slate-900">
                    План анализа
                  </h2>
                  <ol className="mt-4 space-y-3">
                    {result.steps.map((step, index) => (
                      <li key={step} className="flex gap-3">
                        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-xs font-bold text-indigo-700">
                          {index + 1}
                        </span>
                        <span className="pt-0.5 leading-relaxed text-slate-700">{step}</span>
                      </li>
                    ))}
                  </ol>
                </motion.section>
              )}

              {result.intermediate_results.length > 0 && (
                <motion.section variants={itemVariants} className="space-y-3">
                  <h2 className="px-1 font-display text-lg font-semibold text-slate-900">
                    Промежуточные результаты
                  </h2>
                  {result.intermediate_results.map((item, index) => (
                    <details
                      key={index}
                      className="group rounded-2xl border border-slate-200/70 bg-white/80 p-4 shadow-sm"
                    >
                      <summary className="flex cursor-pointer list-none items-start gap-3 text-sm font-medium text-slate-800 [&::-webkit-details-marker]:hidden">
                        <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-bold text-slate-500">
                          {index + 1}
                        </span>
                        <span className="flex-1 leading-relaxed">{item.step}</span>
                        <span className="text-slate-400 transition group-open:rotate-45">+</span>
                      </summary>
                      <p className="mt-3 whitespace-pre-line border-t border-slate-100 pt-3 text-sm leading-relaxed text-slate-600">
                        {item.result}
                      </p>
                    </details>
                  ))}
                </motion.section>
              )}
            </motion.div>
          )}
        </AnimatePresence>

        <footer className="mt-14 text-center text-xs text-slate-400">
          Website Type Identifier · FastAPI + React · LLM DeepSeek
        </footer>
      </main>

      <Loader visible={loading} />
    </div>
  )
}
