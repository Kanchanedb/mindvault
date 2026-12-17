import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { existsSync, readFileSync } from 'node:fs'
import https from 'node:https'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const webDir = dirname(fileURLToPath(import.meta.url))
const projectRoot = resolve(webDir, '..', '..')
const networkEnvPath = resolve(projectRoot, 'next', '.env.local-network')
const networkEnv = existsSync(networkEnvPath) ? readFileSync(networkEnvPath, 'utf8') : ''
const lanIp = networkEnv.match(/^export\s+MINVAULT_LAN_IP=(.+)$/m)?.[1]?.trim()
const localCaPath = resolve(projectRoot, '.mindvault-next', 'certs', 'mindvault-local-ca.pem')
const localCa = existsSync(localCaPath) ? readFileSync(localCaPath) : undefined
const apiTarget = lanIp ? `https://${lanIp}:8443` : 'http://127.0.0.1:8000'
const apiAgent = lanIp && localCa ? new https.Agent({ ca: localCa, keepAlive: true }) : undefined

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': {
        target: apiTarget,
        changeOrigin: true,
        ...(lanIp ? { secure: true, agent: apiAgent } : {}),
      },
    },
  },
})
