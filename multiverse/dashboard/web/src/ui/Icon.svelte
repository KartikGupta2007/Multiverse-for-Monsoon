<script lang="ts">
  // Drawn for this app: one 1.75 px stroke, square caps, 24 px grid.
  let { name }: { name: string } = $props()
  const P: Record<string, string> = {
    houses: 'M3 20V11l5-4 5 4v9M3 20h18M13 20v-6h8v6M8 20v-4M16 14v-3h2v3',
    factory: 'M3 20V10l5 3V10l5 3V10l5 3V4h3v16zM3 20h18',
    road: 'M8 3 4 21M16 3l4 18M12 4v3M12 11v3M12 18v2',
    trees: 'M12 21v-5M7 16h10L12 4zM5 21h14',
    fire: 'M12 21c-4 0-6-3-6-6 0-4 4-6 4-10 3 2 5 4 5 7 1-1 1-2 1-3 2 2 2 4 2 6 0 3-2 6-6 6z',
    lake: 'M3 15c3 0 3-2 6-2s3 2 6 2 3-2 6-2M3 19c3 0 3-2 6-2s3 2 6 2 3-2 6-2M8 9l4-5 4 5',
    drain: 'M4 4v16M20 4v16M9 8h6M9 12h6M9 16h6',
    close: 'M6 6l12 12M18 6 6 18',
  }
</script>

<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="square" stroke-linejoin="miter" aria-hidden="true"><path d={P[name]} /></svg>
