import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],

  build: {
    // Output directory (default is dist — keep as-is for S3 upload)
    outDir: 'dist',

    // Generate source maps for debugging (remove in prod if you want)
    sourcemap: false,

    // Chunk splitting: keeps vendor bundle separate for better caching
    rollupOptions: {
      output: {
        manualChunks: {
          vendor: ['react', 'react-dom'],
          livekit: ['livekit-client'],
          motion: ['framer-motion'],
        },
      },
    },
  },

  // Required for S3 + CloudFront: all routes fall back to index.html
  // This is handled on the CloudFront/S3 side (see deployment guide),
  // but setting base: '/' ensures asset paths are absolute, not relative.
  base: '/',
})