import { motion } from 'framer-motion'
import { itemVariants } from '../motion'

const TITLES: Record<string, string> = {
  type: 'Тип сайта',
  site_type: 'Тип сайта',
  reason: 'Почему так',
  analysis: 'Краткий анализ',
  summary: 'Краткое резюме',
  conclusions: 'Выводы',
  examples: 'Примеры',
  details: 'Детали',
  key_features: 'Ключевые признаки',
  title: 'Заголовок',
  name: 'Название',
  description: 'Описание',
  text: 'Текст',
  url: 'Ссылка',
  category: 'Категория',
}

/** Ключ про примеры — рендерим отдельными карточками. */
export function isExamplesKey(key: string): boolean {
  return /examples/i.test(key)
}

/** Человекочитаемый заголовок карточки. */
export function formatTitle(key: string): string {
  const normalized = key.trim()
  const known = TITLES[normalized.toLowerCase()]
  if (known) return known
  const spaced = normalized.replace(/[_-]+/g, ' ')
  return spaced.charAt(0).toUpperCase() + spaced.slice(1)
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function renderScalar(value: unknown): string {
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  return JSON.stringify(value)
}

function RecordView({ record }: { record: Record<string, unknown> }) {
  const title =
    typeof record.title === 'string'
      ? record.title
      : typeof record.name === 'string'
        ? record.name
        : null
  const description =
    typeof record.description === 'string' ? record.description : null

  const skip = new Set<string>()
  if (title) skip.add(typeof record.title === 'string' ? 'title' : 'name')
  if (description) skip.add('description')

  const rest = Object.entries(record).filter(([key]) => !skip.has(key))

  return (
    <div className="space-y-1.5">
      {title && <p className="font-semibold text-slate-900">{title}</p>}
      {description && (
        <p className="whitespace-pre-line text-[15px] leading-relaxed text-slate-700">
          {description}
        </p>
      )}
      {rest.length > 0 && (
        <dl className="space-y-2.5 pt-1">
          {rest.map(([key, value]) => (
            <div key={key} className="sm:flex sm:gap-3">
              <dt className="shrink-0 text-sm font-semibold text-slate-500 sm:w-36">
                {formatTitle(key)}
              </dt>
              <dd className="mt-0.5 min-w-0 flex-1 text-slate-700 sm:mt-0">
                <ValueContent value={value} />
              </dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  )
}

/** Универсальный рендер значения произвольной формы. */
export function ValueContent({ value }: { value: unknown }) {
  if (value === null || value === undefined || value === '') {
    return <p className="text-slate-400">Нет данных</p>
  }

  if (!Array.isArray(value) && !isRecord(value)) {
    return (
      <p className="whitespace-pre-line text-[15px] leading-relaxed text-slate-700">
        {renderScalar(value)}
      </p>
    )
  }

  if (Array.isArray(value)) {
    if (value.length === 0) {
      return <p className="text-slate-400">Нет данных</p>
    }

    const allScalars = value.every(
      (item) =>
        typeof item === 'string' ||
        typeof item === 'number' ||
        typeof item === 'boolean',
    )

    if (allScalars) {
      return (
        <ul className="space-y-2">
          {value.map((item, index) => (
            <li key={index} className="flex gap-2.5 text-[15px] leading-relaxed text-slate-700">
              <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-indigo-500" />
              <span className="whitespace-pre-line">{renderScalar(item)}</span>
            </li>
          ))}
        </ul>
      )
    }

    return (
      <div className="space-y-3">
        {value.map((item, index) => (
          <div key={index} className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3.5">
            {isRecord(item) ? <RecordView record={item} /> : <ValueContent value={item} />}
          </div>
        ))}
      </div>
    )
  }

  return <RecordView record={value} />
}

interface ResultCardProps {
  title: string
  value: unknown
  /** Ключ со словом examples — карточка с текстом. */
  example?: boolean
}

/** Карточка одного ключа итогового анализа. */
export function ResultCard({ title, value, example = false }: ResultCardProps) {
  return (
    <motion.section
      variants={itemVariants}
      className={[
        'rounded-2xl border p-5 shadow-card backdrop-blur',
        example
          ? 'border-amber-200/80 bg-gradient-to-br from-amber-50/90 to-white sm:col-span-2'
          : 'border-slate-200/70 bg-white/85',
      ].join(' ')}
    >
      <div className="flex items-center gap-2">
        {example && (
          <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold uppercase tracking-[0.12em] text-amber-700">
            примеры
          </span>
        )}
        <h3 className="font-display text-base font-semibold text-slate-900">{title}</h3>
      </div>
      <div className="mt-3">
        <ValueContent value={value} />
      </div>
    </motion.section>
  )
}
