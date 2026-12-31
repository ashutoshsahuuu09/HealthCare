/**
 * Client-side upload validation — the same four-layer defence the API applies
 * server-side (extension → MIME → size → magic bytes). The backend still
 * re-validates everything; this only gives the user instant feedback.
 */

export const DR_MAX_MB = 5
export const ECG_MAX_MB = 20

export const DR_EXTENSIONS = ['.png', '.jpg', '.jpeg', '.webp', '.tif', '.tiff']
export const DR_CONTENT_TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/tiff']

export const ECG_EXTENSIONS = ['.csv', '.tsv', '.txt', '.npy', '.npz', '.dat']
export const ECG_CONTENT_TYPES = [
  'text/csv',
  'text/plain',
  'text/tab-separated-values',
  'application/csv',
  'application/octet-stream',
  'application/x-npy',
  'application/zip',
]

export type UploadKind = 'dr' | 'ecg'

export interface ValidationIssue {
  ok: false
  error: string
}

export interface ValidationOk {
  ok: true
  extension: string
  bytes: Uint8Array
}

export type ValidationResult = ValidationIssue | ValidationOk

export function extensionOf(filename: string): string {
  const index = filename.lastIndexOf('.')
  return index >= 0 ? filename.slice(index).toLowerCase() : ''
}

/** Read just enough bytes to sniff the real file type. */
async function head(file: File, length = 32): Promise<Uint8Array> {
  const buffer = await file.slice(0, length).arrayBuffer()
  return new Uint8Array(buffer)
}

function startsWith(bytes: Uint8Array, signature: number[]): boolean {
  return signature.every((byte, index) => bytes[index] === byte)
}

const PNG = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]
const JPEG = [0xff, 0xd8, 0xff]
const TIFF_LE = [0x49, 0x2a, 0x00]
const TIFF_BE = [0x4d, 0x00, 0x2a]
const NUMPY = [0x93, 0x4e, 0x55, 0x4d, 0x50, 0x59]
const ZIP = [0x50, 0x4b, 0x03, 0x04]

/** Returns the image format implied by the leading bytes, or null. */
function sniffImage(bytes: Uint8Array): string | null {
  if (startsWith(bytes, PNG)) return 'image/png'
  if (startsWith(bytes, JPEG)) return 'image/jpeg'
  if (startsWith(bytes, TIFF_LE) || startsWith(bytes, TIFF_BE)) return 'image/tiff'
  if (bytes.length >= 12 && startsWith(bytes, [0x52, 0x49, 0x46, 0x46])) {
    // RIFF....WEBP
    const webp = [0x57, 0x45, 0x42, 0x50]
    if (webp.every((byte, index) => bytes[8 + index] === byte)) return 'image/webp'
  }
  return null
}

const DELIMITERS = [',', '\t', ';', ' ']

async function validateImage(file: File): Promise<ValidationResult> {
  const extension = extensionOf(file.name)
  if (!extension) return { ok: false, error: 'The file has no extension.' }
  if (!DR_EXTENSIONS.includes(extension)) {
    return {
      ok: false,
      error: `Unsupported image type "${extension}". Allowed: ${DR_EXTENSIONS.join(', ')}.`,
    }
  }
  if (file.size <= 0) return { ok: false, error: 'The selected file is empty.' }
  if (file.size > DR_MAX_MB * 1024 * 1024) {
    return { ok: false, error: `Image exceeds the ${DR_MAX_MB} MB limit.` }
  }
  const type = (file.type || '').split(';')[0].trim().toLowerCase()
  if (type && type !== 'application/octet-stream' && !DR_CONTENT_TYPES.includes(type)) {
    return { ok: false, error: `Content type "${type}" does not match an image upload.` }
  }

  const bytes = await head(file)
  const detected = sniffImage(bytes)
  if (!detected) {
    return { ok: false, error: 'File content is not a recognised image (bad magic bytes).' }
  }
  const accepted: Record<string, string[]> = {
    '.png': ['image/png'],
    '.jpg': ['image/jpeg'],
    '.jpeg': ['image/jpeg'],
    '.webp': ['image/webp'],
    '.tif': ['image/tiff'],
    '.tiff': ['image/tiff'],
  }
  if (!accepted[extension].includes(detected)) {
    return {
      ok: false,
      error: `File content (${detected}) does not match the extension ${extension}.`,
    }
  }
  return { ok: true, extension, bytes }
}

async function validateEcg(file: File): Promise<ValidationResult> {
  const extension = extensionOf(file.name)
  if (!extension) return { ok: false, error: 'The file has no extension.' }
  if (!ECG_EXTENSIONS.includes(extension)) {
    return {
      ok: false,
      error: `Unsupported ECG file type "${extension}". Allowed: ${ECG_EXTENSIONS.join(', ')}.`,
    }
  }
  if (file.size <= 0) return { ok: false, error: 'The selected file is empty.' }
  if (file.size > ECG_MAX_MB * 1024 * 1024) {
    return { ok: false, error: `ECG file exceeds the ${ECG_MAX_MB} MB limit.` }
  }
  const type = (file.type || '').split(';')[0].trim().toLowerCase()
  if (type && type !== 'application/octet-stream' && !ECG_CONTENT_TYPES.includes(type)) {
    return { ok: false, error: `Content type "${type}" does not match an ECG upload.` }
  }

  const bytes = await head(file, 64)
  if (extension === '.npy' && !startsWith(bytes, NUMPY)) {
    return { ok: false, error: 'File is not a valid .npy array.' }
  }
  if (extension === '.npz' && !startsWith(bytes, ZIP)) {
    return { ok: false, error: 'File is not a valid .npz archive.' }
  }
  if (extension === '.dat' && file.size < 2) {
    return { ok: false, error: 'Binary ECG file is too short.' }
  }
  if (['.csv', '.tsv', '.txt'].includes(extension)) {
    const sample = new TextDecoder('utf-8', { fatal: false }).decode(bytes)
    if (!/\d/.test(sample)) {
      return { ok: false, error: 'ECG file does not appear to contain numeric samples.' }
    }
    if (!DELIMITERS.some((delimiter) => sample.includes(delimiter))) {
      return { ok: false, error: 'ECG file has no column separators.' }
    }
  }
  return { ok: true, extension, bytes }
}

/** Validate an upload for the given screening kind. */
export async function validateUpload(kind: UploadKind, file: File): Promise<ValidationResult> {
  return kind === 'dr' ? validateImage(file) : validateEcg(file)
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}
