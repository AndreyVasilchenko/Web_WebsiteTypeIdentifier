import axios from 'axios'

export interface IntermediateResult {
  step: string
  result: string
}

export interface AnalyzeResponse {
  url: string
  steps: string[]
  intermediate_results: IntermediateResult[]
  final_analysis: Record<string, unknown>
}

const client = axios.create({ timeout: 600_000 })

/** Отправляет ссылку на анализ и возвращает результат агента. */
export async function analyzeSite(url: string): Promise<AnalyzeResponse> {
  const { data } = await client.post<AnalyzeResponse>('/analyze-site', { url })
  return data
}

/** Человекочитаемое сообщение об ошибке запроса. */
export function getErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = (error.response?.data as { detail?: unknown } | undefined)?.detail

    if (typeof detail === 'string' && detail.trim()) {
      return detail
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: string }
      if (first?.msg) {
        return `Некорректный запрос: ${first.msg}`
      }
    }
    if (error.code === 'ECONNABORTED') {
      return 'Превышено время ожидания ответа. Попробуйте ещё раз.'
    }
    if (!error.response) {
      return 'Не удалось связаться с сервером. Проверьте, что backend запущен.'
    }
    return `Ошибка сервера: HTTP ${error.response.status}`
  }
  return error instanceof Error ? error.message : 'Неизвестная ошибка'
}
