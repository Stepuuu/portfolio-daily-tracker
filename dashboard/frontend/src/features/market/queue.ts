// A queue for requests that must not crowd out the rest: a browser opens six connections to one address, and six slow
// requests at once leave none for the page the person goes to next. Pure TypeScript so node tests can load it.

const left = () => new DOMException('The request was left before its turn', 'AbortError')

/** Runs at most `most` tasks at a time, in the order they came; one that is given up (`signal`) leaves the queue. */
export function requestQueue(most: number) {
  let running = 0
  const waiting: (() => void)[] = []
  const next = () => {
    if (running < most) waiting.shift()?.()
  }
  const turn = (signal?: AbortSignal) => new Promise<void>((resolve, reject) => {
    if (signal?.aborted) {
      reject(left())
      return
    }
    const leave = () => {
      waiting.splice(waiting.indexOf(start), 1)
      reject(left())
    }
    const start = () => {
      signal?.removeEventListener('abort', leave)
      running += 1
      resolve()
    }
    signal?.addEventListener('abort', leave, { once: true })
    waiting.push(start)
    next()
  })
  return async function run<T>(task: () => Promise<T>, signal?: AbortSignal): Promise<T> {
    await turn(signal)
    try {
      return await task()
    } finally {
      running -= 1
      next()
    }
  }
}
