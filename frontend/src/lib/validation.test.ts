import { describe, expect, it } from 'vitest'
import { extensionOf, formatBytes, validateUpload } from './validation'

/** Build a File whose leading bytes we control (magic-byte testing). */
function fileWith(name: string, bytes: number[], type = ''): File {
  return new File([new Uint8Array(bytes)], name, { type })
}

const PNG_MAGIC = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]
const JPEG_MAGIC = [0xff, 0xd8, 0xff, 0xe0]

describe('extensionOf', () => {
  it('lowercases the final extension', () => {
    expect(extensionOf('FUNDUS.PNG')).toBe('.png')
    expect(extensionOf('record.csv')).toBe('.csv')
  })

  it('returns an empty string when there is no extension', () => {
    expect(extensionOf('noextension')).toBe('')
  })
})

describe('DR image validation', () => {
  it('accepts a real PNG', async () => {
    const result = await validateUpload('dr', fileWith('eye.png', PNG_MAGIC, 'image/png'))
    expect(result).toMatchObject({ ok: true, extension: '.png' })
  })

  it('rejects an unsupported extension', async () => {
    const result = await validateUpload('dr', fileWith('eye.bmp', PNG_MAGIC, 'image/bmp'))
    expect(result.ok).toBe(false)
    if (!result.ok) expect(result.error).toContain('Unsupported image type')
  })

  it('rejects an empty file', async () => {
    const result = await validateUpload('dr', new File([], 'eye.png', { type: 'image/png' }))
    expect(result.ok).toBe(false)
    if (!result.ok) expect(result.error).toContain('empty')
  })

  it('rejects a file whose magic bytes are not an image', async () => {
    const result = await validateUpload('dr', fileWith('eye.png', [0x47, 0x49, 0x46, 0x38], 'image/png'))
    expect(result.ok).toBe(false)
    if (!result.ok) expect(result.error).toContain('magic bytes')
  })

  it('rejects an image whose content contradicts its extension', async () => {
    const result = await validateUpload('dr', fileWith('eye.png', JPEG_MAGIC, 'image/png'))
    expect(result.ok).toBe(false)
    if (!result.ok) expect(result.error).toContain('does not match the extension')
  })

  it('enforces the size limit', async () => {
    const oversized = new File([new Uint8Array(1)], 'eye.png', { type: 'image/png' })
    Object.defineProperty(oversized, 'size', { value: 6 * 1024 * 1024 })
    const result = await validateUpload('dr', oversized)
    expect(result.ok).toBe(false)
    if (!result.ok) expect(result.error).toContain('5 MB limit')
  })
})

describe('ECG file validation', () => {
  it('accepts a numeric CSV', async () => {
    const body = new TextEncoder().encode('t,v\n0,0.1\n1,-0.2\n')
    const csv = new File([body], 'strip.csv', { type: 'text/csv' })
    const result = await validateUpload('ecg', csv)
    expect(result).toMatchObject({ ok: true, extension: '.csv' })
  })

  it('rejects a text file with no numbers', async () => {
    const body = new TextEncoder().encode('no numbers here at all')
    const txt = new File([body], 'strip.txt', { type: 'text/plain' })
    const result = await validateUpload('ecg', txt)
    expect(result.ok).toBe(false)
    if (!result.ok) expect(result.error).toContain('numeric samples')
  })

  it('rejects a .npy file without the numpy magic', async () => {
    const result = await validateUpload('ecg', fileWith('strip.npy', [0x01, 0x02, 0x03]))
    expect(result.ok).toBe(false)
    if (!result.ok) expect(result.error).toContain('.npy')
  })

  it('accepts a .npy file with the numpy magic', async () => {
    const magic = [0x93, 0x4e, 0x55, 0x4d, 0x50, 0x59, 0x01, 0x00]
    const result = await validateUpload('ecg', fileWith('strip.npy', magic, 'application/octet-stream'))
    expect(result).toMatchObject({ ok: true, extension: '.npy' })
  })

  it('rejects an unsupported extension', async () => {
    const result = await validateUpload('ecg', fileWith('strip.mp3', [0x49, 0x44, 0x33]))
    expect(result.ok).toBe(false)
    if (!result.ok) expect(result.error).toContain('Unsupported ECG file type')
  })
})

describe('formatBytes', () => {
  it('scales units', () => {
    expect(formatBytes(512)).toBe('512 B')
    expect(formatBytes(2048)).toBe('2.0 KB')
    expect(formatBytes(5 * 1024 * 1024)).toBe('5.00 MB')
  })
})
