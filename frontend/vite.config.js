import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';
// https://vitejs.dev/config/
export default defineConfig({
    plugins: [react()],
    resolve: {
        alias: {
            '@': path.resolve(__dirname, './src'),
        },
    },
    server: {
        port: 5173,
        strictPort: true,
    },
    build: {
        target: 'esnext',
        outDir: 'dist',
        sourcemap: true,
    },
    // @ts-expect-error vitest config block
    test: {
        globals: true,
        environment: 'node',
    },
});
