/**
 * 候选人相关的通用工具函数
 */

/** 优先级 → Element Plus tag type */
export const prioTag = p => ({ '超高': 'danger', '高': 'warning', '中': '', '低': 'info' })[p] || 'info'

/** 按中英文分号拆分理由文本 */
export const splitReason = text => text.split(/[；;]/).map(s => s.trim()).filter(Boolean)

/**
 * 解析 LLM 返回的【优势】【不足】结构化理由
 * @param {string} text
 * @returns {{ pros?: string[], cons?: string[], plain?: string[] }}
 */
export function parseReason(text) {
  if (!text) return { plain: [] }
  const hasMarker = /【优势】|【不足】/.test(text)
  if (!hasMarker) return { plain: splitReason(text) }
  const pros = []
  const cons = []
  const proMatch = text.match(/【优势】([\s\S]*?)(?=【不足】|$)/)
  const conMatch = text.match(/【不足】([\s\S]*?)(?=【优势】|$)/)
  if (proMatch) pros.push(...splitReason(proMatch[1]))
  if (conMatch) cons.push(...splitReason(conMatch[1]))
  return { pros, cons }
}
