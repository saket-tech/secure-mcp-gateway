import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/auth': 'http://localhost:8000',
      '/events': 'http://localhost:8000',
      '/mcp': 'http://localhost:8000',
      '/mcp-sse': 'http://localhost:8000',
      '/approvals': 'http://localhost:8000',
      '/policies': 'http://localhost:8000',
      '/audit': 'http://localhost:8000',
      '/webhooks': 'http://localhost:8000'
    }
  }
});
