// Geometry for box selection.
export function toBox(a, b) {
  return { left: Math.min(a.x, b.x), top: Math.min(a.y, b.y), width: Math.abs(a.x - b.x), height: Math.abs(a.y - b.y) }
}

// Returns base64 PNG (no data: prefix) of the box. The canvas has more pixels than it
// occupies on screen, so CSS coordinates must be multiplied up before cutting.
export function cropCanvas(canvas, box) {
  const sx = canvas.width / canvas.clientWidth
  const sy = canvas.height / canvas.clientHeight
  const out = document.createElement('canvas')
  out.width = Math.round(box.width * sx)
  out.height = Math.round(box.height * sy)
  out.getContext('2d').drawImage(canvas, box.left * sx, box.top * sy, out.width, out.height, 0, 0, out.width, out.height)
  return out.toDataURL('image/png').split(',')[1]
}
