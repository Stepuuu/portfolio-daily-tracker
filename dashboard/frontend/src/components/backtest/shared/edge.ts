/** The white sheet everything stands on, as on the other pages of the program. */
export const CARD = 'min-w-0 rounded-lg border border-line bg-surface'
/** The same with the room its content needs. */
export const SHEET = `${CARD} px-4 pb-4 pt-3`
/** A list or a table at the end of a sheet: its lines run from edge to edge, its text begins where the title of the sheet begins. */
export const EDGE = '-mx-4 -mb-4 overflow-clip rounded-b-lg border-t border-line [&_li]:px-4 [&_:is(td,th):first-child]:pl-4 [&_:is(td,th):last-child]:pr-4'
