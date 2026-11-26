// Number of dashboard API calls in flight. api() counts them; App shows the global activity bar while any is pending.
export const busy = $state({ n: 0 })
