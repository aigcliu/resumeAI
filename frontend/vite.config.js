import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import fs from 'fs'
import path from 'path'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, path.resolve(__dirname, '..'), 'VITE_')

  const port = parseInt(env.VITE_PORT || '8443')
  const backendUrl = env.VITE_BACKEND_URL || 'https://localhost:8000'
  const certDir = path.resolve(__dirname, env.VITE_CERT_DIR || '../certs')

  // HTTPS 配置：证书文件存在时启用，否则降级为 HTTP
  let httpsConfig = false
  const keyPath = path.join(certDir, 'key.pem')
  const certPath = path.join(certDir, 'cert.pem')
  if (fs.existsSync(keyPath) && fs.existsSync(certPath)) {
    httpsConfig = {
      key: fs.readFileSync(keyPath),
      cert: fs.readFileSync(certPath),
    }
  }

  return {
    plugins: [vue()],
    server: {
      host: '0.0.0.0',
      port,
      https: httpsConfig,
      proxy: {
        '/api': {
          target: backendUrl,
          changeOrigin: true,
          secure: false,
        },
      },
    },
  }
})
