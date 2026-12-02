import { lstat } from 'node:fs/promises'
import { basename, dirname, resolve } from 'node:path'

const artifactName = /^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,75}\.(json|srt|vtt|txt)$/
const protectedNames = new Set(['opencode.json', 'package.json'])
const failure = () => new Error('Walkthrough editor permits only regular, unlinked storyboard and companion files at the project root.')

function patchPaths(patch) {
  if (typeof patch !== 'string') throw failure()
  const lines = patch.trim().split(/\r?\n/)
  if (lines.shift() !== '*** Begin Patch' || lines.pop() !== '*** End Patch') throw failure()
  const files = []
  for (const line of lines) {
    if (!line.startsWith('***')) continue
    const header = /^\*\*\* (?:Add|Update) File: (.+)$/.exec(line)
    if (header) {
      files.push(header[1])
      continue
    }
    if (line !== '*** End of File') throw failure()
  }
  if (files.length === 0) throw failure()
  return files
}

async function authorize(root, inputPath) {
  if (typeof inputPath !== 'string') throw failure()
  const target = resolve(root, inputPath)
  const name = basename(target)
  if (dirname(target) !== root || !artifactName.test(name) || protectedNames.has(name)) throw failure()
  try {
    const info = await lstat(target)
    if (!info.isFile() || info.nlink !== 1) throw failure()
  } catch (error) {
    if (error.code !== 'ENOENT') throw error
  }
}

export default async function WalkthroughEditorGuard({ directory }) {
  const root = resolve(directory)
  const activeRole = new Map()
  return {
    'chat.message': async ({ sessionID, agent }) => {
      activeRole.set(sessionID, agent)
    },
    'tool.execute.before': async ({ tool, sessionID }, { args }) => {
      const role = activeRole.get(sessionID)
      if (role && role !== 'Kodi Walkthrough') return
      if (tool === 'apply_patch') {
        for (const file of patchPaths(args.patchText)) await authorize(root, file)
      } else if (tool === 'write' || tool === 'edit') {
        await authorize(root, args.filePath)
      }
    },
  }
}
