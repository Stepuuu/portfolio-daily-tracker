// What stands in a field gives way to what is typed: the whole text is selected when the field gets the focus, by the keyboard, a click or
// the page that opens it. A click into a field that has the focus already puts the caret where it is, a drag selects what it covers, and
// a window that comes back to the front changes nothing.
import { useRef, type FocusEvent, type MouseEvent } from 'react'

export const selectAll = (field: HTMLInputElement | null) => { if (field?.value) field.setSelectionRange(0, field.value.length) }

export function useSelectOnFocus() {
  /** The press that brings the focus: the browser puts the caret under it after the focus has come. */
  const arriving = useRef(false)
  /** The window lost the focus, the field still has it. */
  const away = useRef(false)
  return {
    onMouseDown: (event: MouseEvent<HTMLInputElement>) => { arriving.current = document.activeElement !== event.currentTarget },
    onFocus: (event: FocusEvent<HTMLInputElement>) => {
      if (!away.current) selectAll(event.currentTarget)
      away.current = false
    },
    onClick: (event: MouseEvent<HTMLInputElement>) => {
      const { selectionStart, selectionEnd } = event.currentTarget
      if (arriving.current && selectionStart === selectionEnd) selectAll(event.currentTarget)
      arriving.current = false
    },
    onBlur: (event: FocusEvent<HTMLInputElement>) => { away.current = document.activeElement === event.currentTarget },
  }
}
