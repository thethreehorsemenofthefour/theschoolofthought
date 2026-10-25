// Browser-side versions of the audit's hashing rules (backend/mirofish_audit/merkle.py),
// plus just enough secp256k1 to show how fast a small private key falls.

const enc = new TextEncoder()

export const hex = bytes => [...new Uint8Array(bytes)].map(b => b.toString(16).padStart(2, '0')).join('')
const unhex = h => Uint8Array.from(h.match(/../g).map(b => parseInt(b, 16)))

export async function sha256 (bytes) {
  return new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
}

// Records are content-addressed: the id is the hash of the canonical JSON (sorted keys)
export function canonical (value) {
  if (Array.isArray(value)) return `[${value.map(canonical).join(',')}]`
  if (value && typeof value === 'object') {
    return `{${Object.keys(value).sort().map(k => `${JSON.stringify(k)}:${canonical(value[k])}`).join(',')}}`
  }
  return JSON.stringify(value)
}
export async function recordId (record) {
  return hex(await sha256(enc.encode(canonical(record))))
}

// Leaves and inner nodes get different prefixes (RFC 6962 style); an odd last node is promoted
async function leaf (eventId) {
  return sha256(Uint8Array.from([0, ...unhex(eventId)]))
}
async function node (left, right) {
  return sha256(Uint8Array.from([1, ...left, ...right]))
}

export async function merkleLevels (eventIds) {
  let level = await Promise.all(eventIds.map(leaf))
  const tree = [level]
  while (level.length > 1) {
    const next = []
    for (let i = 0; i < level.length; i += 2) {
      next.push(i + 1 < level.length ? await node(level[i], level[i + 1]) : level[i])
    }
    level = next
    tree.push(level)
  }
  return tree.map(l => l.map(hex))
}

export function merkleProof (levels, index) {
  const steps = []
  for (const level of levels.slice(0, -1)) {
    const sibling = index ^ 1
    if (sibling < level.length) steps.push({ side: sibling < index ? 'left' : 'right', hash: level[sibling] })
    index = Math.floor(index / 2)
  }
  return steps
}

// Each step's result, so the page can show the path being recomputed
export async function verifySteps (eventId, steps) {
  let current = await leaf(eventId)
  const trail = [hex(current)]
  for (const step of steps) {
    const sibling = unhex(step.hash)
    current = step.side === 'left' ? await node(sibling, current) : await node(current, sibling)
    trail.push(hex(current))
  }
  return trail
}

export const memo = (root, count, first, last) =>
  `GOT1:${root}:${count.toString(16).padStart(8, '0')}:${first.toString(16).padStart(8, '0')}:${last.toString(16).padStart(8, '0')}`

const B58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
export function base58 (bytes) {
  let n = BigInt('0x' + (hex(bytes) || '0'))
  let out = ''
  while (n > 0n) { out = B58[Number(n % 58n)] + out; n /= 58n }
  return out
}

// secp256k1, affine coordinates; fine for a handful of small multiples
const P = 2n ** 256n - 2n ** 32n - 977n
export const N = BigInt('0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141')
const G = [
  BigInt('0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798'),
  BigInt('0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8')
]
const mod = a => ((a % P) + P) % P
function inv (a) {
  let [r0, r1, s0, s1] = [mod(a), P, 1n, 0n]
  while (r1 !== 0n) {
    const q = r0 / r1;
    [r0, r1] = [r1, r0 - q * r1];
    [s0, s1] = [s1, s0 - q * s1]
  }
  return mod(s0)
}
function add (A, B) {
  if (!A) return B
  if (!B) return A
  const [x1, y1] = A
  const [x2, y2] = B
  if (x1 === x2 && mod(y1 + y2) === 0n) return null
  const m = x1 === x2 && y1 === y2 ? mod(3n * x1 * x1 * inv(2n * y1)) : mod((y2 - y1) * inv(x2 - x1))
  const x3 = mod(m * m - x1 - x2)
  return [x3, mod(m * (x1 - x3) - y1)]
}
export const G_POINT = G
export const nextMultiple = point => add(point, G) // k·G -> (k+1)·G
export function compressed (point) {
  return (point[1] % 2n === 0n ? '02' : '03') + point[0].toString(16).padStart(64, '0')
}
export function publicKeyOf (k) {
  let point = null
  for (let i = 0n; i < BigInt(k); i++) point = add(point, G)
  return compressed(point)
}
