/**
 * Puts text on the clipboard; false when the browser refuses. An address without https has no clipboard of its own
 * there, so the old way (select and copy) comes second.
 */
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    const back = document.activeElement
    const area = document.createElement('textarea')
    area.value = text
    area.readOnly = true
    area.style.cssText = 'position:fixed;top:0;left:0;opacity:0'
    document.body.append(area)
    area.select()
    const copied = document.execCommand('copy')
    area.remove()
    if (back instanceof HTMLElement) back.focus({ preventScroll: true })
    return copied
  }
}
