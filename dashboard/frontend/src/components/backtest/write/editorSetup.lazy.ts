// What the page asks of the editor without loading it: a file that got another id keeps its cursor and its steps back.
let move: ((from: string, to: string) => void) | null = null
export const onMoveFile = (act: (from: string, to: string) => void) => { move = act }
export const moveFile = (from: string, to: string) => { if (from !== to) move?.(from, to) }
