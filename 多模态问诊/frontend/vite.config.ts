import { defineConfig } from 'vite'
export default defineConfig({
  build: {
    rollupOptions: {
      onwarn(warning, warn) {
        if (
          warning.code === 'MODULE_LEVEL_DIRECTIVE' &&
          warning.message.includes('use client') &&
          warning.id?.includes('node_modules')
        )
          return
        warn(warning)
      },
      output: {
        onlyExplicitManualChunks: true,
        manualChunks(id) {
          if (/\/node_modules\/(react|react-dom|scheduler)\//.test(id)) return 'react'
          if (id.includes('/node_modules/antd/')) return 'antd'
          if (/\/node_modules\/(?:@rc-component|rc-[^/]+)\//.test(id)) return 'components'
        },
      },
      input: ['index.html', 'admin.html'],
    },
  },
  server: { proxy: { '/api': { target: 'http://127.0.0.1:8017', changeOrigin: true } } },
})
