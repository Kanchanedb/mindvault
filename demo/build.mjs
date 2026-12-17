// Create one offline HTML file using the web app's installed packages.
import { createRequire } from 'node:module'
import { readFile, writeFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'

const web = new URL('../next/web/', import.meta.url)
const resolveWeb = createRequire(new URL('package.json', web)).resolve
const { build } = await import(resolveWeb('vite'))

const [{ output }] = await build({
  root: fileURLToPath(web),
  configFile: false,
  publicDir: false,
  envFile: false,
  resolve: { dedupe: ['react', 'react-dom'] },
  define: { 'process.env.NODE_ENV': '"production"' },
  esbuild: { jsx: 'automatic' },
  build: {
    write: false,
    lib: {
      entry: fileURLToPath(new URL('main.jsx', import.meta.url)),
      formats: ['iife'],
      name: 'LibraryMapDemo',
    },
  },
})
const css = output.find(file => file.fileName.endsWith('.css')).source
const js = output.find(file => file.type === 'chunk' && file.isEntry).code
const license = await readFile(new URL('node_modules/react/LICENSE', web), 'utf8')
const html = `<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'">
<title>MindVault · Library map demo</title>
<!-- React, React DOM and Scheduler
${license}-->
<style>${css}</style>
<div id="root"></div>
<script>${js.replaceAll('</script', '<\\/script')}</script>
</html>
`
await writeFile(new URL('library-map.html', import.meta.url), html)
console.log('Open demo/library-map.html in a browser.')
